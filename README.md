# Leonida RP and FasterMP synchronization tests

This suite tests how clients and the server handle traffic, vehicle damage, aiming, melee combat and delayed updates. It includes a Luau test harness, replay data, a simulation with 32 clients, Python monitoring tests, Grafana dashboards and patches for testing the FasterMP engine in Rust.

[Getting started](#getting-started) · [Automatic checks](#automatic-checks) · [Extending the suite](EXTENDING.md) · [Rust tests](#rust-tests) · [Data and limitations](#data-and-limitations)

## Getting started

Use Windows x64 with Python 3.11 or later available as `python`. The January 2, 2027 release was tested with Python 3.12.10. Clone the repository or extract the entire ZIP. Open the project folder and double-click **START.cmd** or run the following command.

```powershell
python run.py
```

The default suite runs offline with the Python standard library and the Windows Luau tools in `bin`. It requires no game installation, server account or additional Python packages. Keep Python assertions enabled. To use your own Luau tools, set `LUAU_BIN` to the directory containing `luau` and `luau-compile`. On other operating systems, provide native versions of both tools.

A successful default run prints `Luau: 91/91 passed`, two `PASS` lines from the client simulation and replay checks, `Ran 29 tests` with one optional service check skipped, and `Ran 3 tests` for the preview. The process exits with code 0 on success. To save a report in PowerShell, run `python run.py *> results.txt` and check `$LASTEXITCODE`.

## Automatic checks

Open the repository as the AI workspace. [AGENTS.md](AGENTS.md), [Claude Code instructions](CLAUDE.md) and the [Cursor rule](.cursor/rules/test-after-changes.mdc) tell coding agents to run checks after every change, including changes you make and new files. They also require behavior tests for new logic. Agents only act during a session in which they load the instructions.

For continuous local checks, double-click **WATCH.cmd** or leave the following command running in a terminal. Stop it with Ctrl+C.

```powershell
python -B run.py watch
```

The watcher runs immediately and checks for file changes every half second. It groups rapid saves into one run once the files settle. Saving during a run marks the old result as `stale` and queues a fresh run. Failures do not stop the watcher. It tracks new, modified, renamed and deleted files even before Git sees them. It ignores Git metadata, build and dependency caches, linked directories, secrets with common file extensions, logs, `case.luau` and `results.txt`. Write custom reports outside the watched directories to avoid triggering more runs.

For a single check with machine-readable output, run `python -B run.py check --json`. Both modes run the default offline suite plus the automation tests. With `--json`, standard output contains a JSON object per run. Detailed logs go to standard error. A one-shot check exits successfully only if all selected tests passed and the files stayed current. A failed or stale run requires another check.

### Testing another project

Keep the suite beside the project, then run these commands from the suite directory. Use the first command for an AI task and the second for an ongoing editing session.

```powershell
python -B run.py check --project ..\MyServer --json
python -B run.py watch --project ..\MyServer
```

The runner watches both directories and checks additional `.luau` and `.lua` files with the Luau compiler. Point it at a Luau-compatible project. The compiler checks syntax without starting new application scripts. When a matching resource directory exists in `MyServer/resources/` or directly under `MyServer/` if there is no resources directory, the scenarios read that resource from the project. Missing files inside a selected resource fail the run. Other resources use bundled fixtures. The `resource_overrides` field identifies which bundled resource directories were replaced.

For a new resource, add a [behavior scenario](EXTENDING.md) with its API stubs and assertions. The watcher can rerun tests but cannot write them. If you open a separate project as the AI workspace, add the following rule to its existing agent instructions and adjust the relative path.

> After every user or agent edit, including new scripts, run `python -B ../Leonida-Sync-Tests/run.py check --project . --json` and this project's own tests. Follow `../Leonida-Sync-Tests/AGENTS.md`. Cover new behavior, rerun after fixes and report any failure or missing coverage.

Add `--tree ..\test-core` to either mode to include a [prepared Rust tree](#rust-tests). This also watches that directory. Use `--offline` to require cached Cargo dependencies. Prepare a new tree after editing a patch. The watcher does not reapply patches to your working tree.

### GitHub checks

[GitHub Actions](.github/workflows/tests.yml) runs the full `check` command on Windows for pushes and pull requests, including new commits on an open pull request. The workflow uses read-only repository access. It tests the checked-out suite and its bundled fixtures. External projects, optional Rust profiles, Prometheus tooling, running services and in-game checks require their own environments.

## Commands

| Command | What it runs |
|---|---|
| `python run.py` | All four offline suites listed below |
| `python run.py luau` | 89 original scenarios and two extension examples covering traffic, aiming, melee, gestures, plates, vehicle parts, menus and permissions |
| `python run.py flow` | 32 simulated clients, two server scripts, the metrics parser and an independent check of archived event counts |
| `python run.py monitor` | 28 offline checks of the parser, metrics, dashboards and format 220 reports. The live service check is skipped |
| `python run.py preview` | Three checks of experimental NPC and visibility reports, covering 10 charts and 45 series |
| `python run.py --list` | Names of registered Luau scenarios |
| `python run.py luau --filter "final recheck"` | Checks performed immediately before acting on an object |
| `python run.py promql` | 73 PromQL expressions against sample data. Put `promtool` on PATH or set `PROMTOOL` to the executable path |
| `python run.py live` | Optional read-only checks against local Grafana on port 3030 and Prometheus on port 9090. Requires a running Leonida monitor with the matching English dashboards loaded |

To write your first test, see the [extension guide](EXTENDING.md). It walks through four response delays, shows how to inspect a failing case and explains how to extend Rust, replay and monitoring coverage. The [permission examples](luau/extensions/test_permissions.py) already run as part of the default suite.

## Rust tests

The engine tests and the code they exercise are in [rust](rust/). You need your own local clone of [FasterMP](https://git.fastermp.app/FasterMP/FasterMP), Git, the toolchain specified by `rust-toolchain.toml` and the Visual Studio C++ build tools for Windows x64. The main test profile uses Rust 1.98.1 and commit `f79d0d65812ca735cf321d5f7470335db66039d4`. Your repository must contain the selected commit. Cargo may download dependencies on its first run.

From the root of this suite, replace `..\FasterMP` with the path to your clone. Choose a new output directory for each profile.

```powershell
python rust/prepare.py ..\FasterMP ..\test-core core
python run.py rust --tree ..\test-core
```

The preparation script uses `git archive` to extract the pinned commit, initializes a separate Git repository and applies the patches there. Your original working tree and history stay untouched. Repeat the second command to rerun tests. Add `--offline` if Cargo already has all dependencies cached.

The core profile runs 31 client tests and five NPC prototype tests. It also generates a temporary format 220 report for the Python monitor tests. Running the monitor on its own uses [the saved Rust fixture](monitor/fixture-220.json).

| Profile | Base commit | Coverage |
|---|---|---|
| `core` | f79d0d65 | 7 sync214 cases, 9 traffic, aiming and melee regressions, 9 recovery checks, 6 diagnostics checks and 5 NPC prototype cases |
| `lab` | f79d0d65 | 7 experiments covering first visibility, equipment masks and NPC combat |
| `audit` | f79d0d65 | 7 checks that document the original behavior. A passing test may confirm that a bug was reproduced |
| `red` | f79d0d65 | 8 earlier checks against the unfixed code. The reference run had 5 failures and 3 passes. Expect a nonzero exit code and check the failing assertions to rule out a build error |
| `compat` | f68abb7f | 9 regressions on an earlier source tree associated with build 219 |
| `legacy` | 07609687 | 9 regressions from the earlier stage 9 suite |
| `base` | f79d0d65 | Unmodified source for comparison. Run Cargo directly in the extracted directory |

For example, prepare the lab with `python rust/prepare.py ..\FasterMP ..\test-lab lab` and run `python run.py rust --tree ..\test-lab --profile lab`. The red profile predates one of the nine recovery tests. Use matching test names when comparing the original and fixed behavior.

### Full project checks

Run these commands from the root of a prepared FasterMP tree.

```powershell
cargo test --locked --no-fail-fast -p larp-net -p sixm-script -p sixm-server -p sixm -- --test-threads=6
python tools/check_docs.py
cargo build --locked --release -p sixm-server -p sixm -p sixm-host
```

If a timing-sensitive test fails under load, rerun it in its own package using the full test name and `-- --exact --test-threads=1`. Record both results.

## Data and limitations

- [Luau sources](luau/work/) include the stage 8 simulation for FasterMP 216 and the vehicle menu and repair dependencies. [The baseline](luau/base/) contains the earlier traffic implementation. These files are intended for testing. The suite includes no server installer.
- The [three replay traces](luau/data/) contain 1,139, 638 and 795 events. They preserve relative timing, object relationships, movement parameters and event order. Object IDs are local to each trace. The package excludes raw logs, credentials, player databases and VPS access tools.
- [Monitoring](monitor/) includes the parser, local collector state and dashboard definitions. SSH transport and the network service are excluded. [Preview tests](monitor/preview/) run separately. The NPC prototype does not register a packet in the running game.
- Simulations check logic and reporting. Assess visibility, animation smoothness and live network behavior separately [with two players](EXTENDING.md#two-player-check).

## Integrity and licenses

[SHA256SUMS](SHA256SUMS) lists the checksums of the distributed files before local changes. Keep the original credits and license notices when redistributing the suite.

- [Luau and Lua MIT notice](bin/LICENSE)
- [XEL LGPLv3](luau/work/LICENSE) and [accompanying GPLv3](luau/work/LICENSE.GPL)
- [FasterMP GPLv3](rust/LICENSE)
