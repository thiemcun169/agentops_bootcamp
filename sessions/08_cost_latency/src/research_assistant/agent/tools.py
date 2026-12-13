"""The agent's two tools: web search (Tavily) and a calculator.

Session 08: every Tavily call is also recorded in Langfuse as a `tavily-search` observation with its usage
(search credits). Langfuse prices it with the model definition `tavily-search` (Project settings → Models), so the
trace cost = model calls + searches, and the price lives in Langfuse, not in the code.
"""
import ast
import logging
import operator

from langchain.tools import tool
from langfuse import get_client
from tavily import TavilyClient

from research_assistant.core.config import get_settings

logger = logging.getLogger(__name__)

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow, ast.USub: operator.neg}


def _eval(node: ast.AST) -> float:
    """Arithmetic only: numbers and + - * / ** (the prototype used eval(), which runs any Python)."""
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.left), _eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand))
    raise ValueError("only numbers and + - * / ** are allowed")


@tool
def calculate(expression: str) -> str:
    """Evaluate an arithmetic expression such as "12000 / 2.8"."""
    try:
        result = _eval(ast.parse(expression, mode="eval").body)
    except (ValueError, SyntaxError, ZeroDivisionError) as exc:
        result = f"error: {exc}"  # returned to the model so it can fix the expression
    logger.info("calculate(%s) -> %s", expression, result)
    return str(result)


@tool
def web_search(query: str) -> list[dict]:
    """Search the web; return title, url and a short snippet of the best results."""
    settings = get_settings()
    # Langfuse keeps a cost only on generation/embedding observations: a paid API call is recorded as one.
    with get_client().start_as_current_observation(as_type="generation", name="tavily-search",
                                                   model="tavily-search", input={"query": query}) as obs:
        try:
            client = TavilyClient(api_key=settings.tavily_api_key.get_secret_value())
            response = client.search(query, max_results=settings.max_search_results, include_usage=True)
        except Exception as exc:  # quota, network, bad key: tell the model instead of crashing the run
            logger.warning("web_search -> error %s", type(exc).__name__)
            obs.update(level="ERROR", status_message=type(exc).__name__)
            return [{"error": f"search failed: {exc}"}]
        credits = response.get("usage", {}).get("credits", 1)
        obs.update(output={"results": len(response["results"])}, usage_details={"search_credits": credits})
    logger.info("web_search -> %d results, %s credit(s)", len(response["results"]), credits)  # query not logged
    n = settings.search_content_chars  # Session 08 lever: how much of each result the model reads
    return [{"title": r["title"], "url": r["url"], "content": r["content"][:n]} for r in response["results"]]
