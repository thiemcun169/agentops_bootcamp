"""Release the prompt the way code is released: the text lives in git (prompts/research-assistant.txt), a pull
request changes it, the eval gate tests it, and the merge moves the `production` label to it.

    uv run python evals/prompt_release.py sync              # the version holding the file's text (created if new)
    uv run python evals/prompt_release.py promote           # move `production` to that version (after the merge)
    uv run python evals/prompt_release.py promote --version 1   # roll back: move `production` to an older version

The running service reads the version under `production` (cached 60 s), so promote and roll back need no redeploy.
https://langfuse.com/docs/prompt-management/features/github-integration (Git → Langfuse: "have your CI workflow call
the prompts API") · https://langfuse.com/docs/prompt-management/features/prompt-version-control
"""
import argparse
import os
import subprocess
from pathlib import Path

from langfuse import get_client
from langfuse.api import NotFoundError

from research_assistant.core.config import get_settings
from research_assistant.core.langfuse import init_langfuse

PROMPT_FILE = Path(__file__).parents[1] / "prompts" / "research-assistant.txt"


def sync(name: str) -> int:
    """The version whose text is the file's text. Reuses it if it exists, so the PR and the merge test one version."""
    langfuse = get_client()
    text = PROMPT_FILE.read_text(encoding="utf-8").strip()
    versions = langfuse.api.prompts.list(name=name).data
    for v in sorted(versions[0].versions if versions else [], reverse=True)[:20]:  # the 20 newest are enough
        if langfuse.get_prompt(name, version=v, cache_ttl_seconds=0).prompt == text:
            return v
    commit = os.environ.get("GITHUB_SHA") or subprocess.run(["git", "rev-parse", "--short", "HEAD"],
                                                           capture_output=True, text=True).stdout.strip()
    created = langfuse.create_prompt(name=name, prompt=text, type="text", labels=[],  # no label: not live yet
                                     commit_message=f"{PROMPT_FILE.name} at {commit[:12] or 'local'}")
    return created.version


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["sync", "promote"])
    parser.add_argument("--version", type=int, help="promote this version instead of the file's (roll back)")
    parser.add_argument("--label", default="production")
    args = parser.parse_args()

    settings = get_settings()
    init_langfuse(settings)
    version = args.version or sync(settings.prompt_name)
    if args.action == "promote":
        try:
            before = f"v{get_client().get_prompt(settings.prompt_name, label=args.label, cache_ttl_seconds=0).version}"
        except NotFoundError:  # first release: no version carries the label yet
            before = "none"
        get_client().update_prompt(name=settings.prompt_name, version=version, new_labels=[args.label])
        print(f"{settings.prompt_name}: label {args.label} {before} -> v{version}")
    else:
        print(version)  # the workflow reads this line
    get_client().flush()


if __name__ == "__main__":
    main()
