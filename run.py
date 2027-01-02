"""Run local Leonida tests from any working directory."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
PY = [sys.executable, "-B", "-X", "utf8"]
RUST = {
    "core": {"sync_regression": 9, "sync_recovery": 9, "diagnostics::delivery": 6, "sync214_": 7},
    "lab": {"sync_lab_": 7},
    "audit": {"audit11": 7},
    "red": {"sync_recovery": 8},
    "legacy": {"sync_regression": 9},
    "compat": {"sync_regression": 9},
}


def rust(args, env, fixture):
    filters = RUST[args.profile]
    cmd = ["cargo", "test", "--locked"]
    if args.offline:
        cmd.append("--offline")
    cmd.extend(["-p", "sixm", "--lib", "--", *filters, "--test-threads=1"])
    if args.profile == "audit":
        cmd.append("--nocapture")
    result = subprocess.run(cmd, cwd=args.tree, env=env, stdout=subprocess.PIPE,
                            encoding="utf-8", errors="replace")
    print(result.stdout)
    if result.returncode:
        return result.returncode
    passed = re.findall(r"^test (\S+) \.\.\. ok$", result.stdout, re.M)
    for name, minimum in filters.items():
        if sum(name in test for test in passed) < minimum:
            sys.exit(f"Missing Rust cases for {name}. Check the selected profile and tree.")
    if args.profile == "core" and not fixture.is_file():
        sys.exit("Missing diagnostics payload from Rust.")
    if args.profile == "core":
        wire = cmd[:cmd.index("-p")] + ["-p", "larp-net", "--test", "npc_wire"]
        result = subprocess.run(wire, cwd=args.tree, env=env, stdout=subprocess.PIPE,
                                encoding="utf-8", errors="replace")
        print(result.stdout)
        if result.returncode or len(re.findall(r"^test \S+ \.\.\. ok$", result.stdout, re.M)) < 5:
            sys.exit("NPC tests failed or incomplete.")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", nargs="?", default="offline",
                        choices=["offline", "check", "watch", "luau", "flow", "monitor", "preview", "live", "rust", "promql"])
    parser.add_argument("--project", type=Path, help="Project to check alongside the suite (check/watch)")
    parser.add_argument("--json", action="store_true", help="Write one JSON result per check to stdout")
    parser.add_argument("--list", action="store_true", help="List Luau tests")
    parser.add_argument("--filter", default="", help="Select Luau tests by name")
    parser.add_argument("--dump", type=Path, help="Export one matching Luau case")
    parser.add_argument("--tree", type=Path, help="FasterMP directory created by rust/prepare.py")
    parser.add_argument("--profile", default="core", choices=RUST)
    parser.add_argument("--offline", action="store_true", help="Use cached Cargo dependencies only")
    args = parser.parse_args()
    if not __debug__ or os.getenv("PYTHONOPTIMIZE"):
        parser.error("Tests require Python assertions. Remove -O and PYTHONOPTIMIZE.")
    if args.suite == "rust" and not args.tree:
        parser.error("rust requires --tree")
    if args.suite in ("check", "watch"):
        if args.filter or args.list or args.dump:
            parser.error("check and watch always run the full offline suite")
        if args.profile != "core" and not args.tree:
            parser.error("--profile requires --tree")
        for folder in (args.tree, args.project):
            if folder and not folder.is_dir():
                parser.error(f"Directory does not exist: {folder}")
        from automation import execute
        return execute(args)
    if args.project or args.json:
        parser.error("--project and --json require check or watch")
    extra = []
    if args.filter:
        extra += ["--filter", args.filter]
    if args.list:
        extra += ["--list"]
    if args.dump:
        extra += ["--dump", str(args.dump.resolve())]
    if extra and args.suite not in ("luau", "offline"):
        parser.error("Use --list, --filter and --dump with luau")
    if extra:
        args.suite = "luau"
    jobs = {
        "luau": [*PY, "luau/harness.py", *extra],
        "flow": [*PY, "luau/flow.py"],
        "preview": [*PY, "monitor/preview/test_preview.py"],
        "monitor": [*PY, "-m", "unittest", "discover", "-s", "monitor", "-v"],
        "live": [*PY, "-m", "unittest", "discover", "-s", "monitor", "-k", "RunningMonitor", "-v"],
        "promql": [os.getenv("PROMTOOL", "promtool"), "test", "rules", "monitor/dashboard-tests.yml"],
    }
    selected = ["luau", "flow", "monitor", "preview"] if args.suite == "offline" else [args.suite]
    with tempfile.TemporaryDirectory() as temp:
        fixture = Path(temp).resolve() / "rust.json"
        env = dict(os.environ, LEONIDA_TEST_SYNC_FIXTURE=str(ROOT / "monitor/fixture-220.json"),
                   LEONIDA_SYNC220_FILE=str(Path(temp).resolve() / "unused.json"),
                   RUN_LOCAL_MONITOR=str(int(args.suite == "live")), FMP_SYNC_FIXTURE=str(fixture))
        if args.suite == "rust":
            status = rust(args, env, fixture)
            if status or args.profile != "core":
                return status
            env["LEONIDA_TEST_SYNC_FIXTURE"] = str(fixture)
            selected = ["monitor"]
        failures = []
        for name in selected:
            print(f"\n--- {name} ---", flush=True)
            if subprocess.run(jobs[name], cwd=ROOT, env=env).returncode:
                failures.append(name)
        if failures:
            print("FAILED", ", ".join(failures))
        return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())

