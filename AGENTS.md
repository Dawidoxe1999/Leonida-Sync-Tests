# Instructions for AI coding agents

## Test every change

Run `python -B run.py check --json` from this repository after **every change**, whether you made it or the user made it. Include newly created, modified, moved and deleted files, untracked scripts, configuration, documentation and tests. Run it immediately for user changes already present when you start. Run it again after every fix and any subsequent edit, including regenerated files. Do not wait for a commit or a request to test.

1. For a separate project, include `--project <project-root>` so the checks see its scripts. If this suite lives inside that project, pass the host project root explicitly. Use the same options on each run.
2. Run the full checks even when targeted tests passed. A watcher can automate checks during a session. Verify that its latest result covers the final edit or run a fresh one-shot check. If the user wants continuous monitoring, use `python -B run.py watch --json` with the same project arguments.
3. For each new or changed behavior, add or update a regression case. Cover normal behavior, a failure or denial and relevant side effects. For a bug fix, reproduce the failure first when feasible. Follow [EXTENDING.md](EXTENDING.md). Use `resource("name/client.luau")` to test the actual source with stubs. A passing syntax check alone cannot establish behavior.
4. Check the process exit code and JSON status. Only `passed` with exit code 0 counts for a one-shot check. If the result is `stale`, rerun against the latest files. Investigate `failed` or `error`, correct issues within scope and rerun. Keep failures visible. Never remove tests or weaken assertions to get a pass.
5. Before reporting completion, confirm the current revision passed. Report the commands, affected coverage, any failed or skipped checks and constraints. If blocked by missing tools, a missing source tree or an unrelated failure, say exactly what remains unverified. Do not claim a clean result.

## Additional coverage

- Run the host project's own tests after changes to that project. The offline checks do not replace them.
- For engine changes use `--tree <prepared-tree> --profile <profile>` with the relevant prepared FasterMP tree. Rebuild the test tree from edited patches in a fresh directory first. The red profile is an intentional negative control. Report it separately.
- For dashboard query changes regenerate fixtures and run `python run.py promql`. Keep live service checks, in-game checks and deployment separate. Never run them automatically against production.
- Write repository documentation, test names and messages in English. Keep the release checksums current when preparing a release. Do not commit generated logs, credentials or private player data.
