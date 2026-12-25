# Challenge 2 · Testing the agent

> ⏱ 12 min + 5 min live-code · [← back to the README](../README.md)

The CI cannot call the model: it would be slow, cost tokens, and give a different answer on every run. So the tests
are split by what they need:

| Layer | File | Model | Runs |
|---|---|---|---|
| Unit | `tests/test_tools.py`, `tests/test_config.py`, `tests/test_docker_files.py`, `tests/test_workflows.py` | none | every pull request |
| API | `tests/test_api.py` | `FakeAgent` (stream of the same shape) | every pull request |
| Agent behaviour | `tests/test_agent_behaviour.py` | fake chat model with a script | every pull request |
| Live smoke | `tests_live/test_live.py` | the real model and Tavily | on purpose, and nightly (`live-smoke.yml`) |

---

## 2.1 A fake model, the real agent

`build_agent(settings, model=…)` takes a chat model. The test gives it `GenericFakeChatModel` from LangChain, which
returns the messages of its script one by one. Everything else is the real code: `create_agent`, the system prompt,
`web_search`, `calculate`.

[`tests/test_agent_behaviour.py`](../tests/test_agent_behaviour.py):

```python
class FakeModel(GenericFakeChatModel):
    """GenericFakeChatModel has no bind_tools; create_agent calls it, so return the model unchanged."""

    def bind_tools(self, tools, **kwargs):
        return self


def run(script: list[AIMessage], question: str) -> list:
    agent = build_agent(SETTINGS, model=FakeModel(messages=iter(script)))
    return agent.invoke({"messages": [{"role": "user", "content": question}]})["messages"]
```

| Test | What it proves |
|---|---|
| `test_calculator_result_goes_back_to_the_model` | the tool the model asks for runs, its result comes back as a `ToolMessage`, the run ends with the answer |
| `test_search_results_reach_the_model` | the real `web_search` (only `TavilyClient` replaced) passes title, URL and snippet to the model |
| `test_search_failure_is_returned_to_the_model` | a network error becomes a tool result, not a crash |
| `test_two_tool_calls_in_one_turn_both_run` | two tool calls in one model turn both run, each with its own `tool_call_id` |

```bash
uv run pytest tests/test_agent_behaviour.py -v
```
```text
collected 4 items

tests/test_agent_behaviour.py ....                                       [100%]

============================== 4 passed in 0.04s ===============================
```

No key, no network, 0.04 s. What these tests cannot tell you: whether the **real** model picks the right tool.

---

## 2.2 Live tests, kept apart

[`tests_live/test_live.py`](../tests_live/test_live.py) asks the real agent two fixed questions and checks
**conditions**, not exact text: the calculator was used, the answer has a URL, at most 8 model calls, under 90 s.

Two things keep them out of the CI:

- `pyproject.toml`: `markers = ["live: …"]` and `addopts = "-m 'not live'"`.
- They live in `tests_live/`, outside `tests/`: `tests/conftest.py` puts placeholder keys in the environment, and these
  tests need the real keys from `.env`.

```bash
uv run pytest tests_live -m live -v      # with OPENAI_API_KEY and TAVILY_API_KEY in .env; about $0.004
```

Without the keys both tests are skipped:

```text
SKIPPED [1] tests_live/test_live.py:37: live tests need OPENAI_API_KEY and TAVILY_API_KEY (in .env or the environment)
SKIPPED [1] tests_live/test_live.py:44: live tests need OPENAI_API_KEY and TAVILY_API_KEY (in .env or the environment)
2 skipped in 0.31s
```

> [!NOTE]
> A live test can fail on a good commit (the provider is slow, the model words the answer differently). That is why
> it runs on a schedule and on demand, not as a required check of every pull request. Scoring answer quality on a
> dataset against a baseline is continuous evaluation (Session 07).

---

## 2.3 Your turn

1. Add a test to `tests/test_agent_behaviour.py`: the model asks `calculate` for `"__import__('os').getcwd()"`; check
   that the tool result starts with `error` and the run still ends with the model's answer.
2. Open a pull request: the new test runs in CI, without a key.

---

**Next →** [Challenge 3 · GitHub → Google Cloud](03_github_to_gcloud.md)
