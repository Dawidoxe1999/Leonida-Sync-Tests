"""Regression checks for save detection, script discovery and project overrides."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import automation
from luau import harness


class AutomationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()

    def test_create_modify_rename_delete_and_ignore_outputs(self):
        scan = lambda: automation.snapshot([self.root])
        script = self.root / "scripts" / "new.luau"
        script.parent.mkdir()
        self.assertFalse(scan())
        script.write_text("return true")
        first = scan()
        self.assertIn(script, first)
        script.write_text("return false")
        self.assertNotEqual(first, scan())
        renamed = script.rename(script.with_suffix(".lua"))
        self.assertEqual(list(scan()), [renamed])
        renamed.unlink()
        for name in ("target/output", ".git/index", "__pycache__/cached", "results.txt", "a.log"):
            file = self.root / name
            file.parent.mkdir(exist_ok=True)
            file.touch()
        self.assertFalse(scan())

    def test_save_while_running_is_queued_and_recent_saves_are_coalesced(self):
        states = iter([1, 2, 3, 4, 4, 4, 4, 5, 5, 5])
        outcomes = iter([True, False, True])
        runs = []
        def check(files):
            runs.append(files["script"])
            return {"suites": {"offline": next(outcomes)}}
        loop = automation.cycles(lambda: {"script": next(states)}, check, True, lambda _: None)
        self.assertEqual(next(loop)["status"], "stale")
        failed = next(loop)
        self.assertEqual(failed["status"], "failed")
        self.assertEqual(failed["changed"], ["script"])
        self.assertEqual(next(loop)["status"], "passed")
        self.assertEqual(runs, [1, 4, 5])

    def test_one_shot_cannot_pass_after_a_concurrent_change(self):
        states = iter([{}, {"added": 1}])
        reports = list(automation.cycles(lambda: next(states),
                                         lambda _: {"suites": {"offline": True}}, False))
        self.assertEqual([report["status"] for report in reports], ["stale"])

    def test_external_scripts_are_compiled_without_execution(self):
        script = self.root / "a new file.luau"
        with tempfile.TemporaryFile() as output:
            script.write_text('error("must never run")')
            self.assertEqual(automation.compile_scripts([script], self.root, output), (1, True))
            script.write_text("local invalid =")
            self.assertEqual(automation.compile_scripts([script], self.root, output), (1, False))

    def test_override_applies_to_the_whole_resource(self):
        with patch.dict(os.environ, LEONIDA_TEST_RESOURCES=str(self.root)):
            asset = "lrp_sync_pose/client.lua"
            self.assertTrue(harness.resource(asset))
            (self.root / "lrp_sync_pose").mkdir()
            with self.assertRaises(FileNotFoundError):
                harness.resource(asset)
            (self.root / asset).write_text("return 42")
            self.assertEqual(harness.resource(asset), "return 42")
            self.assertTrue(harness.luau("lrp_sync_diag/client"))

    def test_luau_extension_discovery(self):
        folder = self.root / "extensions"
        folder.mkdir()
        (folder / "test_new.luau").write_text("assert(true)")
        (folder / "helper.luau").write_text("error()")
        with patch.object(harness, "ROOT", self.root), patch.object(harness, "CASES", {}):
            for name in ("regression", "tests", "cases", "cases6", "cases7", "cases8", "replay"):
                (self.root / (name + ".py")).touch()
            harness.load()
            self.assertEqual(harness.CASES, {"test_new": "assert(true)"})
