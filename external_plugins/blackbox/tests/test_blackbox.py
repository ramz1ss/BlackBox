import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

APP = Path(__file__).resolve().parents[1] / "skills/blackbox/scripts/blackbox.py"


class BlackBox(unittest.TestCase):
    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root)

    def call(self, *args, code=0):
        p = subprocess.run([sys.executable, str(APP), "--json", *args],
                           cwd=self.root, text=True, capture_output=True)
        self.assertEqual(p.returncode, code, p.stderr + p.stdout)
        if code != 2:
            return json.loads(p.stdout)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "local@example.invalid")
        self.file = self.root / "cart.py"
        self.file.write_text("price=1")
        self.git("add", ".")
        self.git("commit", "-qm", "initial")
        self.start = ["start", "Fix checkout", "--scope", "cart.py", "--check", "tax"]
        self.call(*self.start)

    def test_receipt(self):
        self.assertEqual(self.call("receipt", code=1)["passed"], 0)
        self.call("proof", "tax", "pass", "pytest 1 passed")
        self.assertEqual(self.call("receipt")["passed"], 1)

    def test_recovery(self):
        self.call("proof", "tax", "pass", "test ok")
        self.call("checkpoint", "working")
        self.assertTrue(self.call("recover")["matching_checkpoint"])
        self.file.write_text("price=2")
        r = self.call("recover")
        self.assertIsNone(r["matching_checkpoint"])
        self.assertEqual(r["last_passing_checkpoint"]["note"], "working")
        self.assertEqual(r["checks"][0]["status"], "stale")
        self.assertEqual(self.file.read_text(), "price=2")

    def test_untracked_and_commit(self):
        (self.root / "extra file").write_text("x")
        for i in range(2):
            self.assertEqual(self.call("drift")["drift"], ["extra file"])
            if not i:
                self.git("add", ".")
                self.git("commit", "-qm", "scope drift")
        self.call("proof", "tax", "pass", "test ok")
        self.call("receipt", code=1)

    def test_deadends(self):
        self.call("proof", "tax", "fail", "rounding error")
        self.call("proof", "tax", "blocked", "missing fixture")
        self.assertEqual(self.call("deadends")["failures"][0]["note"], "rounding error")
        self.call("receipt", code=1)

    def test_invalid(self):
        self.call(*self.start, code=2)
        self.call("proof", "wrong", "pass", "ok", code=2)
        self.call("checkpoint", "password=example", code=2)
        self.call("--task", "../evil", "status", code=2)

    def test_isolation(self):
        self.call("proof", "tax", "pass", "test ok")
        self.call("--task", "new", *self.start)
        self.assertEqual(self.call("--task", "new", "handoff")["passed"], 0)
        self.assertEqual(self.call("status")["passed"], 1)
        self.assertEqual(self.git("status", "--porcelain"), b"")

    def test_dirty_baseline(self):
        other = self.root / "note"
        other.write_text("existing")
        self.call("--task", "dirty", *self.start)
        self.assertFalse(self.call("--task", "dirty", "drift")["drift"])
        other.write_text("different")
        self.assertEqual(self.call("--task", "dirty", "drift")["drift"], ["note"])

    def test_tasks(self):
        self.assertEqual(self.call("tasks"), {"main": "Fix checkout"})

    def test_exclusions(self):
        for n in (".env", "sub/.ENV.local", ".ssh/config", "keys/server.pem", "credentials.json"):
            p = self.root / n
            p.parent.mkdir(exist_ok=True)
            p.write_text("dummy")
        self.assertEqual(self.call("status")["changed"], [])
        self.git("add", ".")
        self.git("commit", "-qm", "dummy files")
        (self.root / ".env").write_text("different dummy")
        self.assertEqual(self.call("status")["changed"], [])
        self.assertFalse(self.call("drift")["drift"])

    def test_excluded_file_not_opened(self):
        import importlib.util
        from unittest.mock import patch
        spec = importlib.util.spec_from_file_location("bb", APP)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with patch.object(module, "git", side_effect=[b"abc", b"main", b".env", b".ssh/config"]), patch.object(Path, "open", side_effect=AssertionError):
            self.assertEqual(module.snapshot()["files"], {})

    def test_deletion(self):
        self.file.unlink()
        self.assertEqual(self.call("status")["changed"], ["cart.py"])
        self.assertFalse(self.call("drift")["drift"])


if __name__ == "__main__":
    unittest.main()
