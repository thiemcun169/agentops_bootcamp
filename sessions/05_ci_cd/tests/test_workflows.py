"""The GitHub Actions workflows, checked offline: what they may do, with which actions, and what they must not hold."""
import re
from pathlib import Path

import yaml

WORKFLOWS = Path(__file__).parent.parent / ".github" / "workflows"


def load(name: str) -> dict:
    return yaml.safe_load((WORKFLOWS / name).read_text())


def test_every_action_is_pinned_to_a_commit():
    # A tag such as @v3 can be moved to other code; a 40-character commit SHA cannot (tj-actions, March 2025).
    for path in WORKFLOWS.glob("*.yml"):
        for ref in re.findall(r"uses:\s*([^\s#]+)", path.read_text()):
            if ref.startswith("./"):
                continue  # a workflow of this repository
            assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", ref), f"{path.name}: {ref} is not pinned"


def test_ci_needs_no_secret_and_only_reads():
    ci = load("ci.yml")
    assert "secrets." not in (WORKFLOWS / "ci.yml").read_text()  # pull requests from forks get no secrets
    assert ci["permissions"] == {"contents": "read"}
    assert "pull_request" in ci[True] and "workflow_call" in ci[True]  # PyYAML reads the key `on` as True


def test_only_cloud_jobs_can_ask_for_an_oidc_token():
    for name in ("ci.yml", "live-smoke.yml"):
        assert "id-token" not in (WORKFLOWS / name).read_text()
    deploy = load("deploy.yml")
    assert "id-token" not in deploy["permissions"]  # granted per job, not to the whole workflow
    assert deploy["jobs"]["build"]["permissions"]["id-token"] == "write"


def test_deploy_tests_first_then_deploys_without_traffic():
    jobs = load("deploy.yml")["jobs"]
    assert jobs["test"]["uses"] == "./.github/workflows/ci.yml"
    assert [jobs[j]["needs"] for j in ("build", "staging", "production")] == ["test", "build", "staging"]
    deploy_step = next(s for s in jobs["staging"]["steps"] if "deploy-cloudrun" in s.get("uses", ""))
    assert deploy_step["with"]["no_traffic"] is True and deploy_step["with"]["tag"] == "candidate"
    assert jobs["production"]["environment"]["name"] == "production"  # waits for the required reviewer


def test_deploys_and_rollbacks_never_overlap():
    for name in ("deploy.yml", "rollback.yml"):
        concurrency = load(name)["concurrency"]
        assert concurrency == {"group": "deploy-production", "cancel-in-progress": False}


def test_rollback_reads_its_input_from_env():
    text = (WORKFLOWS / "rollback.yml").read_text()
    run_lines = [line for line in text.splitlines() if "run:" in line or line.strip().startswith(("gcloud", "["))]
    assert not any("inputs.revision" in line for line in run_lines)  # no ${{ }} pasted into a shell script
