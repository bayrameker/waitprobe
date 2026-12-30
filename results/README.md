# Recorded cases

Captured on 30 December 2026 with Node.js 24.24.0 and CPython 3.12.13 on Linux. All workloads use synthetic questions and replies. The traces were produced by the [integration runner](../tests/adapters.py). No model, account data, remote agent server or production workflow was involved.

**83 schedules, 286 observations.** Seventy-seven schedules terminated with the expected final map. Six were deliberately limited to one reply and had no final map. Do not combine the rows into a failure rate. The workloads and observation channels differ.

| Interface | Schedules | Affected | Correct final maps | Difference |
| --- | ---: | ---: | ---: | --- |
| [LangGraph.js 1.8.2, memory](langgraph-js.json) | 13 | 12 | 13 | 27 stale saved entries |
| [LangGraph Python 1.3.6, memory](langgraph-python.json) | 13 | 0 | 13 | None |
| [Python 1.3.6, SQLite 3.2.0 adapter, fresh process](langgraph-restart.json) | 13 | 0 | 13 | None |
| [LangGraph SDK 1.18.3, local transport](langgraph-sdk.json) | 13 | 13 | 13 | 28 primary selections differ |
| [Mastra 1.91.0, resume, memory](mastra-resume-memory.json) | 6 | 0 | 6 | None |
| [Mastra, resume, LibSQL 1.35.1](mastra-resume-libsql.json) | 6 | 0 | 6 | None |
| [Mastra, labels, memory](mastra-labels-memory.json) | 6 | 6 | 6 | 18 missing label entries |
| [Mastra, labels, LibSQL](mastra-labels-libsql.json) | 6 | 6 | 6 | 18 missing label entries |
| [Mastra, time travel, memory](mastra-travel-memory.json) | 3 | 3 | — | No receipt in the observed round |
| [Mastra, time travel, LibSQL](mastra-travel-libsql.json) | 3 | 3 | — | No receipt in the observed round |
| [Mastra, flat time travel control](mastra-flat.json) | 1 | 0 | 1 | None |

A schedule is affected if at least one frame has a finding. Repeated observations of one question are counted separately. Several findings may describe the same defect. The SDK uses a simulated service. The Python SQLite version is the `langgraph-checkpoint-sqlite` package version.

## What the four observations say

**LangGraph.js.** After a reply to `paper`, the live interrupt list contained `font` and `ink`. The latest `getState` task interrupts also included `paper`. The `paper` node recorded `reply-paper`. All three final values matched. A stale state read alone does not establish a missing delivery.

**Python graph.** The in-memory and restart fixtures produced identical frames in this workload. SQLite was closed and the interpreter replaced at each boundary. The caller retained the question handles. No crash during a write was simulated.

**SDK.** The fixture loads one task per question through the real `StreamOrchestrator` using a local transport. Both the live list and the saved list match the pending set. The optional primary selection can differ from the first listed question. All submitted values reached the local transport and all resulting answer sets matched. This tests the SDK accessor contract. It does not claim that a particular browser application rendered the wrong question.

**Mastra.** Ordinary resume by step ID matched all four observations in memory and LibSQL. In the separate label-enabled runs, the resumed step received its data and the other steps stayed pending, while their label entries were absent on readback. The target was specified by step ID in those cases.

With `timeTravel` on three suspended branches, the returned list still showed all three after one submission. The state reader listed only `paper` when that first branch was targeted, and no suspended steps for either of the other targets. No step recorded the submitted value in the observed round. The six prefixes ended without final answers. The flat one-step control received its value and completed. Arbitrary replay can have different semantics from ordinary resume. The comparison here uses only the declared one-shot contract.

## Independent checks on source revisions

| Local build | What was measured | Result |
| --- | --- | --- |
| [LangGraph.js main at 6789e14](https://github.com/langchain-ai/langgraphjs/commit/6789e14cf33fd94e7206f2fee5408f5373044e77) | Three graph questions with every ordered batch partition | 27 stale saved entries across 12 schedules |
| [PR #3113 at c66ae6d](https://github.com/langchain-ai/langgraphjs/pull/3113/commits/c66ae6d094236c8c2808fde6ee95c9c331b18807) | Same graph probe | 0 findings in 13 schedules |
| [PR #3135 at eeebe8c](https://github.com/langchain-ai/langgraphjs/pull/3135/commits/eeebe8c845cbc1e5c924798a66bb4183ef8acd0a) | Same graph probe | 0 findings in 13 schedules |
| [SDK change at 6c5bca8](https://github.com/langchain-ai/langgraphjs/pull/3683) | Local transport with the same 44 SDK observations as the base build | 28 primary mismatches on the base, 0 with the patch |

Those additional measurements used Node.js 26.7.0. Each candidate was built at its own commit. The two runtime patches have different bases. This probe cannot rank them or predict how they will behave after a rebase. The SDK patch leaves the runtime unchanged. Source-build comparisons are separate from the 11 pinned package fixtures above.

See [adapter commands](../docs/adapters.md) and [coverage definitions](../docs/coverage.md).
