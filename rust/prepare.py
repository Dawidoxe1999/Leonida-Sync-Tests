"""Materialize a fresh test tree. Never patch the supplied checkout."""
import argparse
import io
import shutil
from pathlib import Path
import subprocess
import zipfile

HERE = Path(__file__).resolve().parent
MAIN = "f79d0d65812ca735cf321d5f7470335db66039d4"
PROFILES = {
    "core": (MAIN, ["regression", "recovery"]),
    "lab": (MAIN, ["lab"]),
    "audit": (MAIN, ["audit"]),
    "red": (MAIN, ["recovery-red"]),
    "base": (MAIN, []),
    "compat": ("f68abb7f85d2c980017f181cb4c57250d47077ad", ["regression"]),
    "legacy": ("076096871d090a027c77000482f54009fb8b9a86", ["legacy/sync9"]),
}


def prepare(repo, output, profile):
    commit, patches = PROFILES[profile]
    raw = subprocess.check_output(["git", "-C", str(repo), "archive", "--format=zip", commit])
    output.mkdir(parents=True, exist_ok=False)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        archive.extractall(output)
    # Keep git apply isolated even when the new folder sits in a parent Git checkout.
    subprocess.run(["git", "init", "--quiet", "--template="], cwd=output, check=True)
    for name in patches:
        args = ["git", "-c", "core.autocrlf=false", "apply", "--whitespace=nowarn"]
        patch = HERE / (name + ".patch")
        subprocess.run([*args, "--check", str(patch)], cwd=output, check=True)
        subprocess.run([*args, str(patch)], cwd=output, check=True)
    if profile == "core":
        shutil.copyfile(HERE / "npc_wire.rs", output / "crates/larp-net/tests/npc_wire.rs")
    print(profile, commit, "->", output.resolve())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path, help="Local FasterMP Git repository")
    parser.add_argument("output", type=Path, help="New directory for the tests")
    parser.add_argument("profile", choices=PROFILES, nargs="?", default="core")
    args = parser.parse_args()
    prepare(args.repo, args.output, args.profile)

