# REWIND2 - Winner Report

Task: Fix calc.py so the entire test suite in tests/ passes. Do not change the tests.

| Timeline | Strategy | Model | Status | Tests | Elapsed (s) | Destroyed |
|---|---|---|---|---|---|---|
| timeline-a | fast-guess | fake/llama-fast | rewound | 0/6 | 4.678 | True |
| timeline-b | careful-core | fake/qwen-careful | rewound | 5/6 | 4.631 | True |
| timeline-c | full-spec | openrouter/nvidia-nemotron-3-ultra-550b-a55b:free (live via gateway) | winner | 6/6 | 2.792 | False |

Winner: **timeline-c** (highest real test score; losers were rewound to their baseline checkpoint and destroyed).
