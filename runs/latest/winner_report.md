# REWIND2 - Winner Report

Task: Fix calc.py so the entire test suite in tests/ passes. Do not change the tests.

| Timeline | Strategy | Model | Status | Tests | Elapsed (s) | Destroyed |
|---|---|---|---|---|---|---|
| timeline-a | fast-guess | fake/llama-fast | rewound | 0/6 | 0.129 | True |
| timeline-b | careful-core | fake/qwen-careful | rewound | 5/6 | 0.13 | True |
| timeline-c | full-spec | fake/gpt-full-spec | winner | 6/6 | 0.122 | False |

Winner: **timeline-c** (highest real test score; losers were rewound to their baseline checkpoint and destroyed).
