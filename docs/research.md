# What is missing between a reply and completion?

Research snapshot · 30 December 2026

A reviewer can answer the right question, see it disappear, reload, and be asked again. A different failure can look almost the same if the reply never reached its intended step. An assertion over the final result alone cannot distinguish these cases.

We looked for a way to ask four questions after **each** partial submission, including the first one after a restart.

| Observation | Evidence needed |
| --- | --- |
| What can a caller display now? | The current pending list exposed by the adapter |
| What would a fresh read show? | An independent lookup of the latest saved state |
| Which receiver saw which value? | Observations at the receiving step, scoped to this submission |
| What did the workflow return? | The complete answer map, when a terminal result exists |

## Evidence from existing projects

- [LangGraph.js #3068](https://github.com/langchain-ai/langgraphjs/issues/3068) documents a difference between the result of a partial resume and the subsequent state read. Both [#3113](https://github.com/langchain-ai/langgraphjs/pull/3113) and [#3135](https://github.com/langchain-ai/langgraphjs/pull/3135) address the runtime case. An independent gate should be able to run against either version.
- [AG-UI #2854](https://github.com/ag-ui-protocol/ag-ui/issues/2854) illustrates how task history can affect the pending list passed on to clients. A middleware layer may have its own view of the same interaction.
- [Mastra #34739](https://github.com/mastra-ai/mastra/issues/34739) describes a different observation after a targeted replay. [Mastra #32201](https://github.com/mastra-ai/mastra/pull/32201) addresses the separate question of whether an unanswered sibling keeps its resume label.
- A client can also have the right **list** and select a different **question**. The [SDK change in LangGraph.js #3683](https://github.com/langchain-ai/langgraphjs/pull/3683) concerns this narrower client-side case. It does not change checkpoint behavior.

These are distinct interfaces and versioned reports. Their existence does not establish a common cause.

## Related work

[LangGraph's interrupt guide](https://docs.langchain.com/oss/javascript/langgraph/interrupts) describes how to route replies by ID. The [testing guide](https://docs.langchain.com/oss/python/langgraph/test) covers tests with a fresh graph and checkpointer. [AG-UI interrupts](https://docs.ag-ui.com/concepts/interrupts) give clients a protocol for exposing questions and returning answers. [Mastra suspend and resume](https://mastra.ai/docs/workflows/suspend-and-resume) and [time travel](https://mastra.ai/reference/workflows/run-methods/timeTravel) are separate operations.

[Interaction Contracts](https://github.com/WayneUSC/interaction-contracts) checks routing against an interaction snapshot, including ambiguous replies and changed context. That is useful at the application boundary. WaitProbe also executes schedules against an instrumented receiver and reads back the pending state after each submission.

[Resume Means Resume](https://arxiv.org/abs/2608.03836) studies durable execution properties. Its parallel probe 141 explicitly covers two concurrent gates, a reply map and effect counts. WaitProbe focuses on the intermediate observations of a single independent wave, including **different ways of getting to the same submitted set**. It does not assess crash consistency, fork determinism or the exactly-once execution of arbitrary external effects.

## The gap we chose

The practical gap in the reviewed tools and reports was a small, reusable release check that combines schedule generation, independent observations and a reduction to a short failing case across runtimes. This is a bounded engineering claim. The study did not establish that no other test harness can perform those checks.

We chose a deterministic workload because no model judgment is needed to decide whether the right key received `reply-ink`. A three-question example is enough to compare a batch with two orders of individual replies while one more question remains open. See the [run matrix](../results/README.md) for what was actually observed.
