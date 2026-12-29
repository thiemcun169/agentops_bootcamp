"""Prompt versions from the terminal: the same operations as the Langfuse UI (Prompts → research-assistant).

    uv run python examples/prompt.py create examples/prompt_v1.txt --label production
    uv run python examples/prompt.py show
    uv run python examples/prompt.py promote 2        # production -> v2; roll back: promote 1
A version never changes; a label is a pointer you can move. The running service follows it within a minute.
https://langfuse.com/docs/prompt-management/features/prompt-version-control
"""
import argparse
from pathlib import Path

from langfuse import get_client
from langfuse.api import NotFoundError

from research_assistant.core.config import get_settings
from research_assistant.core.langfuse import init_langfuse


def current(name: str, label: str) -> str:
    try:
        return f"v{get_client().get_prompt(name, label=label, cache_ttl_seconds=0).version}"
    except NotFoundError:  # no version carries the label yet
        return "none"


parser = argparse.ArgumentParser()
commands = parser.add_subparsers(dest="action", required=True)
create = commands.add_parser("create")
create.add_argument("file", type=Path)
create.add_argument("--label", action="append", default=[])
promote = commands.add_parser("promote")
promote.add_argument("version", type=int)
commands.add_parser("show")
args = parser.parse_args()

settings = get_settings()
langfuse, name = init_langfuse(settings), settings.prompt_name
if args.action == "create":
    text = args.file.read_text(encoding="utf-8").strip()
    prompt = langfuse.create_prompt(name=name, type="text", prompt=text, labels=args.label)
    print(f"{name}: created v{prompt.version}, labels {args.label or 'none'}")
elif args.action == "promote":
    before = current(name, "production")
    langfuse.update_prompt(name=name, version=args.version, new_labels=["production"])
    print(f"{name}: production {before} -> v{args.version}")
else:
    print(f"{name}: production {current(name, 'production')}, latest {current(name, 'latest')}")
langfuse.shutdown()
