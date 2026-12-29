"""Agent behaviour, offline: the real agent loop, tools and prompt, with a scripted fake model.

The fake model returns the messages of its script in order, so each test knows which tool the model asks for.
What is checked is the harness around the model: the tool runs, its result goes back to the model, errors do not
crash the run. Whether the real model picks the right tool is checked by tests/test_live.py and, later, by evals.
https://docs.langchain.com/oss/python/langchain/test/unit-testing
"""
from conftest import SETTINGS
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, ToolMessage

from research_assistant.agent import tools
from research_assistant.agent.agent import RunContext, build_agent


class FakeModel(GenericFakeChatModel):
    """GenericFakeChatModel has no bind_tools; create_agent calls it, so return the model unchanged."""

    def bind_tools(self, tools, **kwargs):
        return self


def run(script: list[AIMessage], question: str) -> list:
    agent = build_agent(SETTINGS, model=FakeModel(messages=iter(script)))
    return agent.invoke({"messages": [{"role": "user", "content": question}]},
                        context=RunContext("You are a research assistant."))["messages"]


def call(name: str, args: dict, call_id: str = "call_1") -> AIMessage:
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": call_id}])


def test_calculator_result_goes_back_to_the_model():
    messages = run([call("calculate", {"expression": "12000 / 2.5"}), AIMessage("It needs 4,800 kWh.")],
                   "A heat pump delivers 12,000 kWh of heat at a COP of 2.5. How much electricity does it use?")
    tool_msgs = [m for m in messages if isinstance(m, ToolMessage)]
    assert [(m.name, m.content) for m in tool_msgs] == [("calculate", "4800.0")]
    assert messages[-1].text == "It needs 4,800 kWh."
    assert [type(m).__name__ for m in messages] == ["HumanMessage", "AIMessage", "ToolMessage", "AIMessage"]


def test_search_results_reach_the_model(monkeypatch):
    class FakeTavily:  # no network: the real web_search code runs, only the HTTP client is replaced
        def __init__(self, api_key):
            pass

        def search(self, query, max_results):
            return {"results": [{"title": "Heat pump COP", "url": "https://example.org/cop", "content": "COP 3-4"}]}

    monkeypatch.setattr(tools, "TavilyClient", FakeTavily)
    messages = run([call("web_search", {"query": "heat pump COP"}),
                    AIMessage("A typical COP is 3 to 4 (https://example.org/cop).")],
                   "What is a typical heat pump COP?")
    result = next(m for m in messages if isinstance(m, ToolMessage))
    assert result.name == "web_search" and "https://example.org/cop" in result.content
    assert "https://example.org/cop" in messages[-1].text


def test_search_failure_is_returned_to_the_model(monkeypatch):
    class BrokenTavily:
        def __init__(self, api_key):
            raise ConnectionError("network down")

    monkeypatch.setattr(tools, "TavilyClient", BrokenTavily)
    messages = run([call("web_search", {"query": "EV battery"}), AIMessage("Search is unavailable right now.")],
                   "Latest EV battery news?")
    result = next(m for m in messages if isinstance(m, ToolMessage))
    assert "search failed" in result.content  # the run goes on; the model can tell the user
    assert result.status == "error"           # Session 06: the trace, the log and the metric see the failure
    assert messages[-1].text == "Search is unavailable right now."


def test_two_tool_calls_in_one_turn_both_run():
    both = AIMessage("", tool_calls=[{"name": "calculate", "args": {"expression": "2 * 3"}, "id": "a"},
                                     {"name": "calculate", "args": {"expression": "10 / 4"}, "id": "b"}])
    messages = run([both, AIMessage("6 and 2.5.")], "2*3 and 10/4?")
    results = {m.tool_call_id: m.content for m in messages if isinstance(m, ToolMessage)}
    assert results == {"a": "6", "b": "2.5"}
