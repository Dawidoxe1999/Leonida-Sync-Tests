"""Run the offline suite on a settled project revision and report stale results."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from luau.harness import tool

ROOT = Path(__file__).resolve().parent
SKIP_DIRS = {".git", ".hg", ".svn", ".venv", "venv", "__pycache__", "node_modules",
             "target", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
SKIP_FILES = {"results.txt", "case.luau", ".DS_Store", "Thumbs.db"}
SKIP_SUFFIXES = {".pyc", ".pyo", ".log", ".tmp", ".swp", ".key", ".pem", ".cert"}
INTERVAL = 0.5


def snapshot(roots):
    """Include new and untracked files. Avoid following linked directory trees."""
    def on_error(error):
        if not isinstance(error, FileNotFoundError):
            raise error

    files = {}
    for root in roots:
        if not root.is_dir():
            raise FileNotFoundError(f"Missing project directory: {root}")
        for folder, dirs, names in os.walk(root, onerror=on_error):
            base = Path(folder)
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS
                       and not (base / d).is_symlink() and (base / d).resolve() == (base / d)]
            for name in names:
                path = base / name
                if (name in SKIP_FILES or name.startswith(".env") or name.endswith("~")
                        or path.suffix.lower() in SKIP_SUFFIXES or path.is_symlink()):
                    continue
                try:
                    stat = path.stat()
                except FileNotFoundError:
                    continue  # Editors can rename a temporary file during the scan.
                files[path] = stat.st_mtime_ns, stat.st_size, stat.st_ino
    return files


def compile_scripts(files, root, stream):
    scripts = sorted(p for p in files if p.suffix.lower() in (".lua", ".luau")
                     and p.is_relative_to(root) and not p.is_relative_to(ROOT / "luau"))
    if not scripts:
        return 0, True
    compiler = tool("luau-compile")
    ok = True
    # Use relative names and bounded batches for the Windows CLI.
    for index in range(0, len(scripts), 32):
        names = [os.path.join(".", p.relative_to(root)) for p in scripts[index:index + 32]]
        result = subprocess.run([compiler, "--null", *names], cwd=root,
                                stdout=stream, stderr=stream)
        if result.returncode:
            ok = False
    return len(scripts), ok


def check(args, files):
    stream = sys.stderr if args.json else sys.stdout
    env = os.environ.copy()
    env.pop("LEONIDA_TEST_RESOURCES", None)
    overrides = []
    if args.project:
        resources = args.project / "resources"
        if not resources.is_dir():
            resources = args.project
        env["LEONIDA_TEST_RESOURCES"] = str(resources)
        overrides = sorted(p.name for p in (ROOT / "luau/work").iterdir()
                           if p.is_dir() and (resources / p.name).is_dir())
        print("Project resources used in scenarios:", ", ".join(overrides) or
              "none (bundled fixtures only)", file=stream, flush=True)

    results = {}
    count = 0
    script_roots = [ROOT]
    if args.project and not args.project.is_relative_to(ROOT):
        script_roots = [args.project] if ROOT.is_relative_to(args.project) else [ROOT, args.project]
    for root in script_roots:
        n, passed = compile_scripts(files, root, stream)
        count += n
        if n:
            results["scripts"] = results.get("scripts", True) and passed
    print(f"Additional scripts checked for syntax: {count}", file=stream, flush=True)
    jobs = {"offline": ["run.py"], "automation": ["-m", "unittest", "discover", "-s", "tests"]}
    if args.tree:
        jobs["rust"] = ["run.py", "rust", "--tree", str(args.tree), "--profile", args.profile]
        if args.offline:
            jobs["rust"].append("--offline")
    for name, command in jobs.items():
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", *command],
                                cwd=ROOT, env=env, stdout=stream, stderr=stream)
        results[name] = result.returncode == 0
    return {"suites": results, "additional_scripts": count, "resource_overrides": overrides}


def cycles(scan, run, watch, sleep=time.sleep):
    """Never mark a result current if a save arrived during execution."""
    before = scan()
    previous = None
    while True:
        if previous is not None:
            dirty = previous != before
            while True:
                sleep(INTERVAL)
                current = scan()
                if dirty and current == before:
                    break
                dirty = dirty or current != previous
                before = current
        changed = [] if previous is None else sorted(str(p) for p in before.keys() | previous.keys()
                                                     if before.get(p) != previous.get(p))
        report = run(before)
        after = scan()
        status = "passed" if all(report["suites"].values()) else "failed"
        yield dict(report, status=status if before == after else "stale", changed=changed)
        if not watch:
            return
        previous, before = before, after


def execute(args):
    roots = [ROOT]
    if args.project:
        args.project = args.project.resolve()
        roots.append(args.project)
    if args.tree:
        args.tree = args.tree.resolve()
        roots.append(args.tree)
    stream = sys.stderr if args.json else sys.stdout
    watch = args.suite == "watch"
    if watch:
        print("Watching", *roots, "- press Ctrl+C to stop.", file=stream, flush=True)
    try:
        for report in cycles(lambda: snapshot(roots), lambda files: check(args, files), watch):
            if args.json:
                print(json.dumps(report), flush=True)
            else:
                if report["changed"]:
                    print("Changed:", *report["changed"], flush=True)
                print("Checks:", report["status"], report["suites"], flush=True)
            if not watch:
                return int(report["status"] != "passed")
    except KeyboardInterrupt:
        return 130
    except OSError as exc:
        if args.json:
            print(json.dumps({"status": "error", "error": str(exc)}), flush=True)
        else:
            print(f"Check failed: {exc}", file=sys.stderr)
        return 1
