"""The metrics of an agent: runs, speed, model calls, tokens, cost, tools.

Names follow the OpenTelemetry GenAI conventions (status: development) where one exists; `agent.run.*` are ours.
Attributes stay low-cardinality (tool, model, prompt version, error type): never user_id, session_id or trace_id,
because every new combination is a new time series.
https://github.com/open-telemetry/semantic-conventions-genai/tree/main/docs/gen-ai
"""
from opentelemetry import metrics

SECONDS = [0.1, 0.25, 0.5, 1, 2.5, 5, 10, 15, 30, 60, 120, 300]
meter = metrics.get_meter("research_assistant")

run_duration = meter.create_histogram(
    "gen_ai.invoke_agent.duration", unit="s", explicit_bucket_boundaries_advisory=SECONDS,
    description="One run, from the request to the last event. error.type is set when the run did not complete.")
first_token = meter.create_histogram(
    "agent.run.time_to_first_token", unit="s", explicit_bucket_boundaries_advisory=SECONDS,
    description="How long the user looks at an empty answer.")
model_calls = meter.create_histogram(
    "gen_ai.invoke_agent.inference_calls", unit="{call}", explicit_bucket_boundaries_advisory=[1, 2, 3, 4, 5, 8, 12, 20],
    description="Model calls in one run: grows when the agent loops.")
tool_duration = meter.create_histogram(
    "gen_ai.execute_tool.duration", unit="s", explicit_bucket_boundaries_advisory=SECONDS,
    description="One tool call. error.type is set when the tool failed, even if the run went on.")
input_tokens = meter.create_counter("gen_ai.client.inference.usage.input_tokens", unit="{token}")
output_tokens = meter.create_counter("gen_ai.client.inference.usage.output_tokens", unit="{token}")
cost = meter.create_counter("agent.run.cost", unit="{USD}", description="Tokens x price of the model, in USD.")


def record_run(seconds: float, prompt: str, error_type: str | None = None) -> None:
    attributes = {"gen_ai.operation.name": "invoke_agent", "gen_ai.agent.name": "research-assistant",
                  "prompt.version": prompt}
    run_duration.record(seconds, attributes | ({"error.type": error_type} if error_type else {}))


def record_usage(usage: dict, model: str, price_input: float, price_output: float) -> float:
    provider, name = model.split(":", 1)
    attributes = {"gen_ai.operation.name": "chat", "gen_ai.provider.name": provider, "gen_ai.request.model": name,
                  "gen_ai.token.modality": "text"}
    usd = (usage["input_tokens"] * price_input + usage["output_tokens"] * price_output) / 1e6
    model_calls.record(usage["model_calls"], {"gen_ai.agent.name": "research-assistant"})
    input_tokens.add(usage["input_tokens"], attributes)
    output_tokens.add(usage["output_tokens"], attributes)
    cost.add(usd, {"gen_ai.request.model": name})
    return usd
