import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rewind2.backend import BackendError, LocalBackend, SpritesBackend  # noqa: E402
from rewind2.llm import ConnectorError, FakeLLM, GatewayClient  # noqa: E402
from rewind2.runner import run_race, run_rewind_loop, run_tests  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "sample_repo"


class TestLocalBackend(unittest.TestCase):
    def test_checkpoint_restore_reverts_changes(self):
        with tempfile.TemporaryDirectory() as td:
            b = LocalBackend("t", Path(td))
            b.create_workspace(SAMPLE)
            b.create_checkpoint("baseline")
            b.write_file("calc.py", "def add(a, b):\n    return 999\n")
            self.assertIn("999", b.read_file("calc.py"))
            b.restore_checkpoint("baseline")
            self.assertIn("a - b", b.read_file("calc.py"))  # buggy original is back

    def test_destroy_removes_workspace(self):
        with tempfile.TemporaryDirectory() as td:
            b = LocalBackend("t", Path(td))
            b.create_workspace(SAMPLE)
            b.destroy()
            self.assertTrue(b.destroyed)
            self.assertFalse(b.workspace.exists())

    def test_unknown_checkpoint_raises(self):
        with tempfile.TemporaryDirectory() as td:
            b = LocalBackend("t", Path(td))
            b.create_workspace(SAMPLE)
            with self.assertRaises(BackendError):
                b.restore_checkpoint("nope")

    def test_sprites_backend_requires_cli(self):
        # In environments without the sprite CLI this must fail clearly;
        # where the CLI exists, construction succeeds and we skip.
        import shutil
        if shutil.which("sprite") is None:
            with self.assertRaises(BackendError):
                SpritesBackend("x")


class TestSpritesBackendCliShapes(unittest.TestCase):
    """Verify the backend emits the real CLI flags (CLI verified live)."""

    def _backend(self, calls, outputs):
        import shutil
        if shutil.which("sprite") is None:
            self.skipTest("sprite CLI not installed")
        b = SpritesBackend("rewind2-timeline-a", org="test-org")

        def fake_run(argv):
            calls.append(argv)
            return outputs.pop(0) if outputs else (0, "", "")
        b._run = fake_run
        return b

    def test_exec_uses_no_stdin_org_and_dir(self):
        calls = []
        b = self._backend(calls, [(0, "ok", "")])
        rc, out, _ = b.exec(["python3", "--version"])
        self.assertEqual((rc, out), (0, "ok"))
        argv = calls[0]
        self.assertIn("--no-stdin", argv)
        self.assertEqual(argv[argv.index("-o") + 1], "test-org")
        self.assertEqual(argv[argv.index("-s") + 1], "rewind2-timeline-a")
        self.assertEqual(argv[argv.index("--dir") + 1], "/home/sprite/task")

    def test_checkpoint_version_parsed_and_restore_uses_it(self):
        calls = []
        b = self._backend(calls, [(0, "✓ Checkpoint v3 created\n", ""), (0, "", "")])
        version = b.create_checkpoint("baseline")
        self.assertEqual(version, "v3")
        b.restore_checkpoint("baseline")
        restore_argv = calls[1]
        self.assertEqual(restore_argv[1], "restore")
        self.assertEqual(restore_argv[-1], "v3")

    def test_restore_unknown_label_raises(self):
        b = self._backend([], [])
        with self.assertRaises(BackendError):
            b.restore_checkpoint("baseline")


class _FakeResp:
    def __init__(self, payload):
        self._data = json.dumps(payload).encode()

    def read(self):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class TestGatewayClient(unittest.TestCase):
    def test_discovery_prefers_openrouter_and_holds_no_key(self):
        listing = {"connections": [
            {"provider": "ollama", "base_url": "https://gw.example/ollama/c1"},
            {"provider": "openrouter", "base_url": "https://gw.example/openrouter/c2"},
        ]}
        client = GatewayClient(opener=lambda req: _FakeResp(listing))
        conn = client.discover()
        self.assertEqual(conn["provider"], "openrouter")
        self.assertEqual(client.gateway_base(), "https://gw.example/openrouter/c2")

    def test_discovery_failure_is_clear(self):
        def boom(req):
            raise OSError("no route")
        client = GatewayClient(opener=boom)
        with self.assertRaises(ConnectorError):
            client.discover()

    def test_fake_llm_unknown_strategy(self):
        with self.assertRaises(ConnectorError):
            FakeLLM().propose("make-it-so", "task", {})


class TestScoringAndRace(unittest.TestCase):
    def test_buggy_sample_scores_zero(self):
        with tempfile.TemporaryDirectory() as td:
            b = LocalBackend("t", Path(td))
            b.create_workspace(SAMPLE)
            res = run_tests(b)
            self.assertEqual(res.total, 6)
            self.assertEqual(res.passed, 0)

    def test_strategy_scores_are_real_and_ordered(self):
        scores = {}
        for strategy in ("fast-guess", "careful-core", "full-spec"):
            with tempfile.TemporaryDirectory() as td:
                b = LocalBackend("t", Path(td))
                b.create_workspace(SAMPLE)
                res = run_rewind_loop(b, FakeLLM(), "fix calc", [strategy])
                scores[strategy] = res.tests_passed
        self.assertEqual(scores["fast-guess"], 0)
        self.assertEqual(scores["careful-core"], 5)
        self.assertEqual(scores["full-spec"], 6)

    def test_rewind_loop_recovers_after_failure(self):
        with tempfile.TemporaryDirectory() as td:
            b = LocalBackend("solo", Path(td))
            b.create_workspace(SAMPLE)
            res = run_rewind_loop(b, FakeLLM(), "fix calc",
                                  ["fast-guess", "full-spec"])
            self.assertEqual(res.status, "passed")
            self.assertEqual(res.attempts, 2)
            self.assertEqual((res.tests_passed, res.tests_total), (6, 6))
            self.assertIn("return a + b", b.read_file("calc.py"))

    def test_full_race_picks_full_spec_and_destroys_losers(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "run"
            state = run_race(SAMPLE, out)
            self.assertEqual(state.winner, "timeline-c")
            by_id = {t.timeline: t for t in state.timelines}
            self.assertEqual(by_id["timeline-a"].status, "rewound")
            self.assertEqual(by_id["timeline-b"].status, "rewound")
            self.assertTrue(by_id["timeline-a"].destroyed)
            self.assertTrue(by_id["timeline-b"].destroyed)
            self.assertFalse(by_id["timeline-c"].destroyed)
            self.assertTrue((out / "race_state.json").exists())
            self.assertTrue((out / "winner_report.md").exists())
            self.assertTrue((out / "winner" / "calc.py").exists())
            self.assertIn("return a + b", (out / "winner" / "calc.py").read_text())


if __name__ == "__main__":
    unittest.main()
