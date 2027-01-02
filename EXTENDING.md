# Extending the test suite

[Back to the README](README.md)

## Your first scenario

Can a late reply from the second player remove an NPC driver from traffic? The following test keeps the initial state identical across four cases and changes only the delay before the final reply.

1. Create `luau/extensions/test_latency.py`. The harness discovers files matching `test_*.py`.
2. Paste the code below. From the project root, run `python run.py luau --filter "latency demo"`. All four cases should pass.
3. To verify that the test can detect a failure, temporarily change `(310, 0)` to `(310, 1)`. Only the 310 ms case should fail and the process should return a nonzero exit code. Restore the original expectation and run the entire suite with `python run.py`.

```python
for ms, expected in [(90, 1), (270, 1), (290, 0), (310, 0)]:
    verify(f"latency demo / {ms} ms", replica8 + f"""
local car = trigger(51, "driver")
assert(keys[1] and keys[1] == keys[2])
ack(2, keys[2], true)
assert(#removed == 0)
T += {ms} / 1000
ack(1, keys[1], true)
assert(#removed == {expected})
if #removed == 1 then assert(removed[1] == 51) end
""")
```

The confirmation window in this version lasts 280 ms. Both early replies should allow exactly one removal. Both late replies should leave the driver in place. The nearest cases sit 10 ms on either side of the threshold to avoid floating-point rounding at the boundary. Before adding an exact boundary case, check how the code represents time and whether it accepts equality.

## How the harness works

For a self-contained Luau test, save a file such as `luau/extensions/test_inventory.luau` with its assertions. Its file stem becomes the test name. The harness runs it in a separate VM on the next check. Use a Python extension to build scenarios around actual application code. For example, with `--project ../MyServer`, call `resource("inventory/client.luau")` to read the new resource. Provide its dependencies as stubs and register the combined program with `verify`. Add tests only from sources you trust.

[The Luau harness](luau/harness.py) loads `regression.py`, `tests.py`, `cases.py`, `cases6.py`, `cases7.py`, `cases8.py` and `replay.py` in that order. Later files build on fixtures defined earlier. Each extension then receives its own shallow copy of the available names. Keep extensions independent of variables created by other extensions.

`verify(name, code)` registers a complete Luau program under a unique name. The harness selects cases by name, checks source syntax and runs each selected program in a separate Luau process with a 30-second timeout. If one case fails at runtime, the remaining cases still run. Syntax errors, registration errors and filters that match no cases cause a nonzero exit. Review unfamiliar extensions before running them because they execute Python with your account’s permissions.

### Available fixtures

| Name | What it provides |
|---|---|
| `shared` | Clock `T` in seconds, players in `people`, event handlers in `cb`, commands, millisecond intervals in `timers`, event hooks in `hooks` and captured output in `records`. See [shared.luau](luau/shared.luau). |
| `traffic`, `traffic2` | Traffic density, a write counter called `edits`, time windows via `window()` and events via `burst()`. The second fixture adds object metadata. |
| `server`, `plate`, `menu` | Server, license plate and vehicle menu tests. Each fixture includes its own stubs. |
| `v5`, `observing`, `replica8` | Vehicle movement, second-client observations and operation acknowledgments. Use `trigger()` to start a scenario, `ack()` to supply a response and `removed` to check removals. |
| `client216`, `local8` | Client readings, visibility, aiming, combat and delayed calls. |
| `luau("resource/file")` | Reads `luau/work/resource/file.luau`. To test a new resource, stub its API, load the source inside a `do ... end` block and add assertions. |
| `resource("resource/file.lua")` | Reads the exact relative filename, including its extension. Both resource loaders prefer a matching directory in the project selected with `--project`. |

Advancing `T` alone does not run timers. Call the timer explicitly, for example `timers[250]()`. Check the expected result and verify that unrelated state stays unchanged. The [permission examples](luau/extensions/test_permissions.py) start in the opposite state to the requested one, then verify denial for a regular player and success for an administrator.

To inspect the generated program at a reported line number, run `python run.py --filter "latency demo / 310" --dump case.luau`. The destination file must be new. Use `stdout(...)` for diagnostics inside Luau. The fixture redirects `print` to the test’s records.

## Designing a regression test

1. Describe the smallest observable failure. For example, after a single failed read, the client never checks the same window on the same replica again.
2. Fix the clock, owner, model, distance, occupancy and event order. Assert the starting state and include a positive control.
3. Change one condition at a time. For network events, cover duplicates, reversed order, late replies, disconnects, reused IDs, owner changes and unreadable state. See the `final recheck` loop in [cases8.py](luau/cases8.py).
4. Check the effect, the retry limit and recovery. Confirm that another object and any manual administrator override remain untouched.
5. Reproduce the problem on the earlier version. Run the same assertions after the fix. Record both versions, results and limitations, then rerun the full suite.

## Replay and data flow

Each line in [luau/data](luau/data/) contains a relative timestamp in whole seconds, observer number 1 or 2 and the event payload.

```text
2 1 ev=traffic_stall src=npc_copy car=101 gap_m=20.0
```

Keep object IDs consistent throughout the sequence. Preserve the order of events within each second. The first build 216 trace includes a sample one second before the start of the window.

Use synthetic events for new traces. Save the trace under a new name and add its path and expected row count to the list in [replay.py](luau/replay.py). Each trace in this list produces five variants. Assert the expected number of changes or the reasons for them. A return to the original traffic density alone cannot establish that the intermediate behavior was correct. The build 212 trace has its own scenario in [regression.py](luau/regression.py).

[flow.py](luau/flow.py) connects 32 simulated clients to two server scripts and the Python metrics parser. To add a metric, emit the signal in the source, parse it in [monitor/probe.py](monitor/probe.py) and add the expected value to the assertion dictionary in `flow.py`. For cumulative counters, compute the difference between readings and handle restarts. For format 220 interval reports, sum disjoint windows and retain the maximum for peak values.

## Monitor and dashboards

- Put new Python tests in `monitor/test_*.py` using `unittest.TestCase`. The runner discovers them automatically. Cover a valid record, an incomplete record, a duplicate, a missing sample and a reset. Keep zero distinct from a missing measurement.
- For experimental reports, edit [preview/events.py](monitor/preview/events.py) and the panel definition in [preview/build.py](monitor/preview/build.py). Run `python -B monitor/preview/build.py` followed by `python run.py preview`. The generator rebuilds the preview’s `probe.py`, `probe.diff` and dashboard JSON.
- Run `python -B monitor/dashboard.py` to regenerate the main dashboards. After changing a query, update the sample data and expected results in [generate_promql.py](monitor/generate_promql.py). Run `python -B monitor/generate_promql.py` followed by `python run.py promql`. The current `case` function handles three ratios and simple series names. Supply independent reference values for new formulas.
- When changing format 220, run the Rust test `real_sync_payload_contract` and the Python test `test_rust_fixture` together using the [core profile](README.md#rust-tests). Keep only the test-generated sample report as a fixture.

## Rust tests

Prepare a working directory as described in the [README](README.md#rust-tests). Good starting points under `mods/sixm/src` include `damage/part_tests.rs`, `plate_tests.rs`, `door_watch_tests.rs`, `road_copies/drive_tests.rs`, `aim_replication_tests.rs` and `fight_contacts.rs`.

Add a function marked `#[test]` whose name starts with `sync_recovery_` or `sync_regression_`. Register a new module with `#[cfg(test)] mod ...;`. The runner selects cases by name, so existing families need no per-function registration.

For timing tests, pass an explicit `Instant` and advance it with `Duration`. To simulate a failed read, prepare the stub response, enable failure for one attempt, inspect the call list, disable the failure and continue with the same replica. Test loss of write authority separately. Avoid waiting on the system clock.

Run the following command in the prepared FasterMP directory.

```powershell
cargo test --locked -p sixm --lib sync_recovery -- --test-threads=1
```

Check that the filter matched the intended tests. For a new test family, add the filter and minimum expected count to the `RUST` dictionary in [run.py](run.py).

### Sharing a patch

Compare only source files against a clean copy of the same profile and revision. The directory created by `prepare.py` starts with an empty Git history. Before editing, you can make a local baseline commit containing only the initial contents of `mods/sixm/src`. Mark new files with `git add -N`, then run `git diff --output=../new-tests.patch -- mods/sixm/src`.

Copy the patch to the suite’s `rust` directory. Add `new-tests` without the file extension to the appropriate profile in [rust/prepare.py](rust/prepare.py) and test the profile on a fresh copy.

## Two-player check

Use your own test server and two clients. Repeat the same route from the same starting positions on the baseline and the modified build. Swap owner and observer roles. Record visibility, timing, packet loss, replica agreement and behavior after an ownership change.

For network changes, include an older client and test both directions. Both players should report what they saw when assessing punches, poses and visible position jumps. Document these observations separately from offline results.
