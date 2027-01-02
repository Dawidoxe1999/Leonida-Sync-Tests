"""Offline test harness. Register Luau source in Python and run one VM per case."""
from pathlib import Path
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
CASES = {}


def tool(name):
    exe = name + (".exe" if os.name == "nt" else "")
    folder = Path(os.environ.get("LUAU_BIN", ROOT.parent / "bin"))
    candidate = folder / exe
    if candidate.is_file():
        return str(candidate.resolve())
    if found := shutil.which(name):
        return found
    raise FileNotFoundError(f"Set LUAU_BIN to the directory containing {exe}")


def resource_path(name):
    name = Path(name)
    if name.anchor or not name.parts or ".." in name.parts:
        raise ValueError(f"Expected a relative resource path: {name}")
    external = os.environ.get("LEONIDA_TEST_RESOURCES")
    if external and (Path(external) / name.parts[0]).is_dir():
        return Path(external) / name
    return ROOT / "work" / name


def resource(name):
    return resource_path(name).read_text(encoding="utf-8")


def luau(name):
    return resource(name + ".luau")


def collect(path):
    events = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        # These fields will be inserted into a Luau string. Reject quoting and escapes.
        match = re.fullmatch(r"(-?\d{1,6}) ([12]) (ev=[a-z0-9_ .=-]{1,400})", line)
        if not match:
            raise ValueError(f"{path}, row {len(events)+1}: invalid event")
        events.append((int(match[1]), match[2], match[3]))
    return events


def verify(name, code):
    if not name or name in CASES:
        raise ValueError(f"Empty or duplicate test name: {name}")
    CASES[name] = code


def load():
    scope = dict(Path=Path, luau=luau, resource=resource, verify=verify, collect=collect, re=re)
    for name in ("regression", "tests", "cases", "cases6", "cases7", "cases8", "replay"):
        file = ROOT / (name + ".py")
        exec(compile(file.read_text(encoding="utf-8"), str(file), "exec"), scope)
    for file in sorted((ROOT / "extensions").glob("test_*.py")):
        # Keep each extension's globals separate while reusing the original builders.
        exec(compile(file.read_text(encoding="utf-8"), str(file), "exec"), scope.copy())
    for file in sorted((ROOT / "extensions").glob("test_*.luau")):
        verify(file.stem, file.read_text(encoding="utf-8"))


def run(name, code, exe):
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "case.luau"
        path.write_text(code, encoding="utf-8")
        try:
            result = subprocess.run([exe, path.name], cwd=temp, text=True, capture_output=True, timeout=30)
        except subprocess.TimeoutExpired:
            print("TIMEOUT", name)
            return False
    if result.returncode:
        print("FAIL", name, result.stdout, result.stderr)
        lines = code.splitlines()
        for number in re.findall(r"case\.luau:(\d+)", result.stderr):
            i = int(number)
            if 1 <= i <= len(lines):
                print(f"{i}: {lines[i-1]}")
        return False
    print("PASS", name, result.stdout.strip())
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--filter", default="")
    parser.add_argument("--dump", type=Path, help="Save a single assembled case as a new file")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Use Python without -O")
    os.chdir(ROOT)
    load()
    names = [name for name in CASES if args.filter.casefold() in name.casefold()]
    if not names:
        parser.error("No matching Luau tests")
    if args.list:
        print(*names, sep="\n")
        return 0
    if args.dump:
        if len(names) != 1:
            parser.error("--dump requires exactly one match")
        with args.dump.open("x", encoding="utf-8") as file:
            file.write(CASES[names[0]])
        return 0
    sources = sorted(p.relative_to(ROOT) for p in ROOT.rglob("*") if p.suffix in (".lua", ".luau"))
    subprocess.run([tool("luau-compile"), "--null", *map(str, sources)], check=True)
    exe = tool("luau")
    failed = [name for name in names if not run(name, CASES[name], exe)]
    print(f"Luau: {len(names)-len(failed)}/{len(names)} passed")
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())

