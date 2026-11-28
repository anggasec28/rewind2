# REWIND² — Timeline Racing

**A personal agent supervisor that doesn't trust a single timeline.**

Give REWIND² one coding task. It runs the task in **3 parallel timelines** —
each on its own Fly.io Sprite, cloned from the same checkpoint, each using a
different model/strategy. Every timeline runs the **real test suite**. The
timeline with the highest real test score wins and is kept; the losers are
**rewound to their baseline checkpoint and destroyed**. A winner report is
written out as the receipt.

Underneath the race sits the core **REWIND loop**, which also works on a
single timeline:

```
checkpoint -> propose fix -> run tests -> FAIL? restore checkpoint, retry
with a different strategy -> PASS? keep the workspace
```

Agents are unreliable. Checkpoints make their failures cheap and reversible —
and Sprites are the only place where a whole computer can be snapshotted in
about a second, raced in parallel, and thrown away for free when it loses.

## Hacksgiving 2026 checklist

- [x] **Runs on a Sprite** — the orchestrator's `SpritesBackend` drives real
  Sprites through the `sprite` CLI (create / exec / checkpoint create /
  checkpoint restore / destroy). Locally, `LocalBackend` simulates a Sprite
  with a directory + tar snapshots so the whole thing is testable offline.
- [x] **Uses at least one Sprites connector** — all LLM calls go through the
  Sprites connector gateway: the agent discovers its connectors from
  `GET https://api.sprites.dev/v1/gateway/list` and calls an
  OpenAI-compatible `/v1/chat/completions` through the gateway URL. **The
  agent holds no API key** — the gateway authenticates by Sprite identity
  and injects the stored credential (OpenRouter / Ollama) on the way out.
- [x] Built during Hacksgiving week (23–29 Nov 2026), 1 entry, stdlib-only
  Python — nothing to install.

## Demo task

`sample_repo/` is a tiny repo with a buggy `calc.py` (`add`, `multiply`,
`clamp` are all wrong) and a 6-test `unittest` suite. The three strategies
(via the deterministic offline `FakeLLM`) are:

| Timeline | Strategy | What it writes | Real test score |
|---|---|---|---|
| timeline-a | `fast-guess` | off-by-one / wrong operator guesses | 0/6 → rewound + destroyed |
| timeline-b | `careful-core` | core ops right, `clamp` upper bound forgotten | 5/6 → rewound + destroyed |
| timeline-c | `full-spec` | full correct implementation | **6/6 → winner** |

Scores are never hardcoded: the runner executes the suite in each workspace
and counts real passes/failures.

## Run it locally (no Fly account needed)

```bash
./run_demo.sh
```

That runs the full 3-timeline race, then the single-timeline REWIND loop
(fail → rewind → pass), and copies `race_state.json` into `dashboard/`.

Or directly:

```bash
python3 -m rewind2.cli                 # the race
python3 -m rewind2.cli --rewind-only   # core REWIND loop only
python3 -m unittest discover -s tests -v   # orchestrator's own tests (14 tests)
```

### Dashboard

```bash
cd dashboard && python3 -m http.server 8000
# open http://localhost:8000
```

A single static page (no build step) that polls `race_state.json` and shows
the 3 timelines as racing lanes: status (running / failed / rewound / passed
/ winner), test counts, model, attempts, and elapsed time.

## Deploy to Sprites (real run) — DONE LIVE, 28 Nov 2026

The race has been run for real on Fly.io Sprites (org
`angga-tugas-ambo-saka-wijaya`). Exact commands used:

```bash
export ORG=angga-tugas-ambo-saka-wijaya
sprite login
sprite create -o $ORG rewind2-timeline-a
sprite create -o $ORG rewind2-timeline-b
sprite create -o $ORG rewind2-timeline-c

# Connectors (dashboard, org -> Connectors): GitHub (OAuth, repo+read:org)
# and OpenRouter (own key), each with access policy: name prefix "rewind2-".

# Push the task onto each Sprite:
for s in a b c; do
  sprite file push -o $ORG -s rewind2-timeline-$s -p -r sample_repo /home/sprite/task
done

# Run the race (orchestrator on this host drives the Sprites via the CLI;
# timeline-c's proposal came from a LIVE gateway model call, see below):
python3 -m rewind2.cli --backend sprites   # same flow as the live run script
```

**Measured live timings (28 Nov 2026):**

| Operation | Time |
|---|---|
| `sprite checkpoint create` | ~0.54 s |
| `sprite restore v<N>` | ~2.5 s |
| Full 3-timeline race (wall clock, incl. CLI round-trips) | 12.4 s |
| Per-timeline elapsed (exec + tests on the Sprite) | 2.8–4.7 s |

**Live race result** (`runs/live/race_state.json`, `runs/live/winner_report.md`):

| Timeline | Strategy | Tests | Outcome |
|---|---|---|---|
| timeline-a | fast-guess (deterministic) | 0/6 | rewound → destroyed |
| timeline-b | careful-core (deterministic) | 5/6 | rewound → destroyed |
| timeline-c | **live model via connector gateway** | **6/6** | **winner — kept alive** |

After the race, `sprite list` shows only `rewind2-timeline-c`.

**Connector gateway, verified from inside a Sprite** (no Authorization
header — the gateway authenticates by Sprite identity):
`GET https://api.sprites.dev/v1/gateway/list` returned 2 connections —
GitHub (OAuth) and OpenRouter, whose `gateway_base_url` is
`https://api.sprites.dev/v1/gateway/openrouter/<connection-id>`.
A chat completion through that base with the `:free` model
`nvidia/nemotron-3-ultra-550b-a55b:free` returned a correct fix for the demo
task — that exact proposal raced as timeline-c and won 6/6. (Several other
`:free` slugs returned 404 "unavailable for free" and
`google/gemma-4-31b-it:free` returned 429 rate-limited; the deterministic
FakeLLM strategies raced the other two lanes.)

**Dashboard, live on the winner Sprite:**

```bash
sprite file push -o $ORG -s rewind2-timeline-c -p dashboard/index.html /home/sprite/dashboard/index.html
sprite file push -o $ORG -s rewind2-timeline-c -p runs/live/race_state.json /home/sprite/dashboard/race_state.json
sprite exec -o $ORG -s rewind2-timeline-c --no-stdin -- \
  sprite-env services create dashboard --cmd python3 \
  --args "-m,http.server,8080" --dir /home/sprite/dashboard --http-port 8080
sprite config update --url-auth public -o $ORG -s rewind2-timeline-c
# -> https://rewind2-timeline-c-b63dx.sprites.app (verified HTTP 200)
```

### Remaining follow-ups

- `GatewayClient.propose` expects the model to answer with a JSON object of
  path → content; a production version should add schema validation/retries.
- Winner archiving to Box (via its connector) is represented locally by
  `winner_report.md`; wiring the Box connector upload is a small follow-up.

## Layout

```
rewind2/
  rewind2/backend.py   SpriteBackend protocol, LocalBackend, SpritesBackend
  rewind2/llm.py       GatewayClient (connector discovery, no local key), FakeLLM
  rewind2/runner.py    run_tests scoring, run_rewind_loop, run_race, winner report
  rewind2/cli.py       python3 -m rewind2.cli [--rewind-only] [--backend sprites]
  sample_repo/         demo task: buggy calc.py + TASK.md + tests/ (6 tests)
  dashboard/index.html static racing-lane dashboard reading race_state.json
  tests/               orchestrator's own unittest suite (14 tests)
  runs/latest/         generated: local race_state.json, winner_report.md, winner/
  runs/live/           generated: LIVE Sprite race state, report, winner code
  run_demo.sh          full local end-to-end demo
```
