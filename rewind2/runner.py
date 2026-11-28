"""Race runner + the core single-timeline REWIND loop.

Scoring is honest: a timeline's score is the number of tests that actually
pass when the real unittest suite is executed inside that timeline's
workspace. Nothing about the winner is hardcoded.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .backend import LocalBackend, SpriteBackend
from .llm import RACE_STRATEGIES, TIMELINE_MODELS, FakeLLM

TEST_CMD = ["python3", "-m", "unittest", "discover", "-s", "tests", "-v"]


@dataclass
class TestResult:
    total: int = 0
    passed: int = 0
    failed: int = 0
    errors: int = 0
    raw: str = ""


def run_tests(backend: SpriteBackend) -> TestResult:
    _rc, out, err = backend.exec(TEST_CMD)
    raw = out + err  # unittest -v writes results to stderr
    m = re.search(r"Ran (\d+) test", raw)
    total = int(m.group(1)) if m else 0
    failed = len(re.findall(r"^FAIL:", raw, flags=re.M))
    errors = len(re.findall(r"^ERROR:", raw, flags=re.M))
    return TestResult(total=total, passed=max(total - failed - errors, 0),
                      failed=failed, errors=errors, raw=raw)


@dataclass
class TimelineResult:
    timeline: str
    strategy: str
    model: str
    status: str = "running"  # running|failed|rewound|passed|winner
    tests_passed: int = 0
    tests_total: int = 0
    elapsed_seconds: float = 0.0
    attempts: int = 0
    destroyed: bool = False
    detail: str = ""
    test_log: str = ""


@dataclass
class RaceState:
    task: str
    timelines: list[TimelineResult] = field(default_factory=list)
    winner: str | None = None
    started_at: float = 0.0
    finished_at: float | None = None

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2))


def _apply_proposal(backend: SpriteBackend, llm, strategy: str, task: str) -> None:
    current = {}
    try:
        current["calc.py"] = backend.read_file("calc.py")
    except Exception:
        pass
    proposal = llm.propose(strategy, task, current)
    for rel_path, content in proposal.items():
        backend.write_file(rel_path, content)


def run_rewind_loop(backend: SpriteBackend, llm, task: str,
                    strategies: list[str], state_cb=None) -> TimelineResult:
    """Core REWIND loop on ONE timeline.

    checkpoint -> propose -> test -> on failure restore the checkpoint and
    retry with the next strategy -> on full pass, keep the workspace.
    """
    result = TimelineResult(timeline=backend.name, strategy=strategies[0],
                            model=TIMELINE_MODELS.get(strategies[0], "fake/unknown"))
    start = time.monotonic()
    backend.create_checkpoint("baseline")
    for i, strategy in enumerate(strategies):
        result.attempts = i + 1
        result.strategy = strategy
        result.model = TIMELINE_MODELS.get(strategy, result.model)
        _apply_proposal(backend, llm, strategy, task)
        tests = run_tests(backend)
        result.tests_passed, result.tests_total = tests.passed, tests.total
        result.test_log = tests.raw[-3000:]
        if state_cb:
            state_cb(result)
        if tests.total > 0 and tests.passed == tests.total:
            result.status = "passed"
            result.detail = f"strategy {strategy!r} passed all {tests.total} tests on attempt {i + 1}"
            break
        # Failure: rewind to the checkpoint before trying anything else.
        backend.restore_checkpoint("baseline")
        result.status = "rewound"
        result.detail = (f"strategy {strategy!r}: {tests.passed}/{tests.total} tests passed "
                         f"-> restored checkpoint 'baseline'")
        if state_cb:
            state_cb(result)
    else:
        result.detail += " | all strategies exhausted"
    result.elapsed_seconds = round(time.monotonic() - start, 3)
    return result


def run_race(sample_dir: Path, out_dir: Path, llm=None,
             backend_factory=None) -> RaceState:
    """Run one task in 3 parallel timelines and pick the winner by test score."""
    llm = llm or FakeLLM()
    sample_dir, out_dir = Path(sample_dir), Path(out_dir)
    task = (sample_dir / "TASK.md").read_text().strip() if (sample_dir / "TASK.md").exists() \
        else "Fix the failing module so the whole test suite passes."
    state = RaceState(task=task, started_at=time.time())
    state_path = out_dir / "race_state.json"
    results: dict[str, TimelineResult] = {}

    def make_backend(timeline_id: str) -> SpriteBackend:
        if backend_factory:
            return backend_factory(timeline_id)
        return LocalBackend(timeline_id, out_dir / "timelines" / timeline_id)

    def one_timeline(idx_strategy: tuple[int, str]) -> TimelineResult:
        idx, strategy = idx_strategy
        timeline_id = f"timeline-{chr(ord('a') + idx)}"
        backend = make_backend(timeline_id)
        backend.create_workspace(sample_dir)
        res = run_rewind_loop(backend, llm, task, [strategy])
        res.timeline = timeline_id
        # Keep a handle for the winner/loser phase.
        res._backend = backend  # type: ignore[attr-defined]
        return res

    with ThreadPoolExecutor(max_workers=3) as pool:
        for res in pool.map(one_timeline, enumerate(RACE_STRATEGIES)):
            results[res.timeline] = res
            state.timelines = [results[k] for k in sorted(results)]
            state.write(state_path)

    # Winner: most tests passed; tie-break on elapsed time.
    ordered = sorted(results.values(),
                     key=lambda r: (-r.tests_passed, r.elapsed_seconds))
    winner = ordered[0]
    state.winner = winner.timeline
    winner.status = "winner"

    winner_dir = out_dir / "winner"
    if winner_dir.exists():
        shutil.rmtree(winner_dir)
    backend = winner._backend  # type: ignore[attr-defined]
    if isinstance(backend, LocalBackend) and backend.workspace.exists():
        shutil.copytree(backend.workspace, winner_dir,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

    # Losers: rewind to baseline, then destroy.
    for res in ordered[1:]:
        b = res._backend  # type: ignore[attr-defined]
        try:
            b.restore_checkpoint("baseline")
            res.status = "rewound"
        except Exception as exc:
            res.detail += f" | restore before destroy failed: {exc}"
        b.destroy()
        res.destroyed = True

    state.timelines = [results[k] for k in sorted(results)]
    state.finished_at = time.time()
    state.write(state_path)
    _write_report(state, out_dir / "winner_report.md")
    return state


def _write_report(state: RaceState, path: Path) -> None:
    lines = [
        "# REWIND2 - Winner Report",
        "",
        f"Task: {state.task}",
        "",
        "| Timeline | Strategy | Model | Status | Tests | Elapsed (s) | Destroyed |",
        "|---|---|---|---|---|---|---|",
    ]
    for t in sorted(state.timelines, key=lambda x: x.timeline):
        lines.append(f"| {t.timeline} | {t.strategy} | {t.model} | {t.status} | "
                     f"{t.tests_passed}/{t.tests_total} | {t.elapsed_seconds} | {t.destroyed} |")
    lines += ["", f"Winner: **{state.winner}** (highest real test score; "
              "losers were rewound to their baseline checkpoint and destroyed).", ""]
    path.write_text("\n".join(lines))
