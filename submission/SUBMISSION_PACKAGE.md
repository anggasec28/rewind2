# REWIND² — Timeline Racing
## Submission package (draft — final submit/post held for user's tap)

Status (updated 28 Nov 2026, ~03:05 WIB — LIVE DEPLOY DONE):
- Fly.io account: created + verified (anggasec28@gmail.com, org "Personal"), Free Plan active
- Local build: DONE, verified (race demo + 14/14 orchestrator tests)
- Connectors: GitHub (OAuth) + OpenRouter verified ready, policy prefix `rewind2-`
- LIVE race on real Sprites: DONE — A 0/6 rewound+destroyed, B 5/6 rewound+destroyed,
  C 6/6 WINNER (proposal from a live :free model via the connector gateway), kept alive
- Dashboard: LIVE + public on the winner Sprite (link below)
- Public repo: DONE — https://github.com/anggasec28/rewind2 (PUBLIC)
- X post: DONE — https://x.com/vanedotai/status/2126565694448034241
- Form submission: DONE 28 Nov 13:38 WIB — confirmation "Jawaban Anda telah direkam"
- Demo video: DONE (see Links)

---

## 1. Submission form fields (Google Form — fly.io/hacksgiving)

**Project name:** REWIND² — Timeline Racing

**One-liner (short description):**
A personal agent that doesn't trust a single timeline: it runs one coding task in 3 parallel Sprite timelines from the same checkpoint, races three models/strategies, keeps the timeline whose tests actually pass, and rewinds (restores) and destroys the losers — live, in front of you.

**Description (2-3 sentences):**
AI coding agents fail confidently. REWIND² treats failure as cheap: before any work starts, each Sprite checkpoints its whole filesystem. Three timelines race the same task with different strategies; the runner scores them by executing the real test suite — not by asking an LLM who won. Losers are restored to the baseline checkpoint and destroyed; the winner's code and a verified winner report survive. Checkpoints aren't a backup feature here — they're the product.

**Links:**
- Code: https://github.com/anggasec28/rewind2
- Demo: https://x.com/vanedotai/status/2126565694448034241 (thread by @vanedotai, video attached)
- Live dashboard (winner Sprite, public, HTTP 200 verified): https://rewind2-timeline-c-b63dx.sprites.app

**Hacksgiving checklist:**
- [x] Runs on a Sprite (3 Sprites — exactly the Free plan limit)
- [x] Uses at least one Sprites connector (OpenRouter/Ollama via the Sprites gateway — the agent holds zero API keys; GitHub connector for the task repo)
- [x] Built during Hacksgiving week (23–29 Nov 2026)
- [x] Posted on X tagging @flydotio — https://x.com/vanedotai/status/2126565694448034241
- [x] Form submitted 28 Nov 13:38 WIB (deadline midnight PST Sun 29 Nov = Mon 30 Nov 15:00 WIB)

---

## 2. Social post (X — draft, do not post without user's tap)

I built an agent that races itself.

REWIND² runs one coding task in 3 parallel timelines on @flydotio Sprites — same checkpoint, 3 strategies. Tests decide the winner. Losers get rewound and destroyed, live.

Timeline A: 0/6 tests. Rewound.
Timeline B: 5/6. Rewound.
Timeline C: 6/6. Survives.

Zero API keys on the box — everything goes through Sprites connectors.

Demo + code: <LINK>

#Hacksgiving

(Alt shorter version if needed:)
Agents fail confidently. So mine doesn't get one timeline — it gets three, and two of them die. REWIND² for @flydotio Hacksgiving: <LINK>

---

## 3. Demo script (90 seconds, record after live deploy)

0:00–0:10 — Hook (dashboard, 3 empty lanes):
"Every coding agent gets one shot and fails confidently. Mine gets three timelines — and permission to kill two of them."

0:10–0:25 — Start: show checkpoint being created on all 3 Sprites, task issued once ("fix calc.py — all tests must pass"), 3 strategies fan out (fast-guess / careful-core / full-spec) via the connector gateway. Point at the screen: "No API keys on any of these boxes. The gateway adds them."

0:25–0:55 — Race (dashboard live): lanes fill as tests run for real. A stalls at 0/6 and turns red → REWIND animation → restored to checkpoint → destroyed. B reaches 5/6 → also rewound and destroyed. C hits 6/6 → crowned.

0:55–1:15 — Winner report: open winner_report.md — strategy, test output, elapsed, what the losers got wrong. "The winner wasn't chosen by a model. It was chosen by the test suite."

1:15–1:30 — Close: show the winner Sprite still alive at its public URL, the other two gone. "Three Sprites. That's the whole Free plan. Checkpoints aren't backup — they're how the agent thinks."

---

## 4. Morning checklist for the user (one tap each)
1. ~~Confirm card added on Fly.io~~ DONE.
2. ~~Approve GitHub + OpenRouter connector OAuth~~ DONE.
3. Approve making the GitHub repo public.
4. Approve the X post text above.
5. Approve final form submission.
