# Part 2 · Find the bottleneck on the trace

> ⏱ ≈ 18 min · [← back to the README](../README.md)

Do not guess: read the traces of slow runs and compare them with fast runs of the same question. Five steps, all in
Langfuse.

| Step | In Langfuse | What you write down |
|---|---|---|
| 1. Pick runs | Tracing → filter **Tags** `baseline-repeat`, name `experiment-item-task`, sort by **Latency** | the slowest run and a fast run of a similar question |
| 2. Read the timeline | open the trace → **Timeline** | which steps run one after another; tool calls of one turn run in parallel |
| 3. Count and measure | each `ChatOpenAI`: Usage (input, reasoning, output) and latency; each `tavily-search` | rounds, model calls, searches, input tokens per call |
| 4. Compare | the same table for the fast run | what the slow run does more of |
| 5. Conclude | — | model, context, tools or agent loop; one hypothesis with the number it should move |

## 2.1 The slowest runs of `baseline-repeat`

![slowest runs](images/L3_tracing_sorted.png)

The two slowest runs (76.8 s and 64.2 s) are **short questions**: a battery-hours calculation and "What does LFP
stand for?". p95 of this run is 66.8 s; p50 is 14.5 s.

## 2.2 Read the timeline and count

![slow trace timeline](images/L4_slow_timeline.png)

| | slow: "13.5 kWh battery, 600 W" | fast: "What does COP mean?" |
|---|---|---|
| total | 76.8 s | 5.0 s |
| model calls (input tokens) | 3 (170, 767, 807) | 2 (156, 705) |
| latency of each model call | 1.4 s, 1.9 s, **72.6 s** | 1.8 s, 2.0 s |
| output tokens of the slow call | 65 | — |
| searches | 1 | 1 |

The run is not long because of the agent: same number of rounds, small context, one search. **One model call of 65
output tokens took 72.6 s**; the other slow run has the same pattern (61.8 s, 66 tokens). The time is spent waiting
for the provider, not in our code.

**Conclusion (step 5):** cause outside the agent (a stalled provider call). The SDK waits up to 600 s by default.
Hypothesis: give up on a model call after 15 s and retry it (`MODEL_TIMEOUT_S=15`); p95 should drop, p50 should not
move. Part 3 tests it.

## 2.3 Other patterns you will meet

| What you see on the trace | Likely cause | Lever (Part 3) |
|---|---|---|
| many `tavily-search` with similar queries | the model keeps checking a number it already has | lower reasoning effort, cap the searches |
| input tokens grow from call to call | every call resends the whole history and the tool results | shorter tool results, clear old results |
| many reasoning tokens on simple questions | reasoning effort too high | `REASONING_EFFORT=low` |
| one call far slower than the others, few tokens | provider stall | timeout + retry, gateway fallback |
| a run ends in error after 20 steps | the agent loops (recursion limit) | prompt, fewer cuts of the evidence |

## 2.4 Ask a coding agent to do the same

Connect Claude Code (or any MCP client) to your Langfuse project and ask the same question:
[ai_assistant.md](ai_assistant.md). Read the traces yourself first: the agent is a second opinion, not the judge.
