"""CLI: run the Timeline Race locally (LocalBackend + FakeLLM by default).

Usage:
    python3 -m rewind2.cli [--sample sample_repo] [--out runs/latest]
                           [--backend local|sprites] [--rewind-only]

--rewind-only runs the core single-timeline REWIND loop instead of the race:
strategies fast-guess -> full-spec on one timeline (fail, rewind, pass).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .backend import LocalBackend, SpritesBackend
from .llm import FakeLLM
from .runner import run_race, run_rewind_loop

ROOT = Path(__file__).resolve().parent.parent


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="rewind2")
    ap.add_argument("--sample", default=str(ROOT / "sample_repo"))
    ap.add_argument("--out", default=str(ROOT / "runs" / "latest"))
    ap.add_argument("--backend", choices=["local", "sprites"], default="local")
    ap.add_argument("--rewind-only", action="store_true")
    args = ap.parse_args(argv)

    sample, out = Path(args.sample), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    task = (sample / "TASK.md").read_text().strip()

    if args.rewind_only:
        if args.backend == "sprites":
            backend = SpritesBackend("rewind2-solo")
        else:
            backend = LocalBackend("timeline-solo", out / "solo")
        backend.create_workspace(sample)
        res = run_rewind_loop(backend, FakeLLM(), task, ["fast-guess", "full-spec"])
        print(f"REWIND loop: status={res.status} attempts={res.attempts} "
              f"tests={res.tests_passed}/{res.tests_total} elapsed={res.elapsed_seconds}s")
        print(f"detail: {res.detail}")
        return 0 if res.status == "passed" else 1

    def factory(timeline_id: str):
        if args.backend == "sprites":
            return SpritesBackend(f"rewind2-{timeline_id}")
        return LocalBackend(timeline_id, out / "timelines" / timeline_id)

    state = run_race(sample, out, backend_factory=factory if args.backend == "sprites" else None)
    for t in sorted(state.timelines, key=lambda x: x.timeline):
        print(f"{t.timeline}: strategy={t.strategy} model={t.model} status={t.status} "
              f"tests={t.tests_passed}/{t.tests_total} elapsed={t.elapsed_seconds}s destroyed={t.destroyed}")
    print(f"WINNER: {state.winner}")
    print(f"state: {out / 'race_state.json'}")
    print(f"report: {out / 'winner_report.md'}")
    print(f"winner code: {out / 'winner'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
