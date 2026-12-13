"""Move a Langfuse prompt label: the release step of the prompt, run by the `prompt-release` workflow after the gate.

The prompt lives only in Langfuse. You write a new version in the UI (Prompts → research-assistant → New version,
no label), the workflow gates that exact version, a reviewer approves, and this script moves `production` to it.
Versions are immutable, so the version that passed the gate is the version that goes live.

    uv run python evals/prompt_release.py promote --version 4   # production -> v4
    uv run python evals/prompt_release.py show                  # which version each label points to

The running service reads the version under `production` (cached 60 s): no redeploy. Roll back = move the label back
(this script with the old version, or Langfuse UI → Prompts → research-assistant → label).
https://langfuse.com/docs/prompt-management/features/prompt-version-control
"""
import argparse

from langfuse import get_client
from langfuse.api import NotFoundError

from research_assistant.core.config import get_settings
from research_assistant.core.langfuse import init_langfuse


def current(name: str, label: str) -> str:
    try:
        return f"v{get_client().get_prompt(name, label=label, cache_ttl_seconds=0).version}"
    except NotFoundError:  # first release: no version carries the label yet
        return "none"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["promote", "show"])
    parser.add_argument("--version", type=int, help="the prompt version to put under the label")
    parser.add_argument("--label", default="production")
    args = parser.parse_args()

    settings = get_settings()
    init_langfuse(settings)
    name = settings.prompt_name
    if args.action == "show":
        print(f"{name}: production {current(name, 'production')}, latest {current(name, 'latest')}")
        return
    if not args.version:
        parser.error("promote needs --version N (the version the gate tested)")
    get_client().get_prompt(name, version=args.version, cache_ttl_seconds=0)  # fails fast if it does not exist
    before = current(name, args.label)
    get_client().update_prompt(name=name, version=args.version, new_labels=[args.label])
    print(f"{name}: label {args.label} {before} -> v{args.version}")
    get_client().flush()


if __name__ == "__main__":
    main()
