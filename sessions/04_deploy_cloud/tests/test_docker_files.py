"""Offline checks of the container files: no Docker daemon needed."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_cmd_is_exec_form_and_runs_as_non_root():
    lines = (ROOT / "Dockerfile").read_text(encoding="utf-8").splitlines()
    assert 'CMD ["fastapi", "run"]' in lines  # exec form: fastapi is PID 1 and gets SIGTERM
    assert "USER app" in lines


def test_secrets_stay_out_of_the_build_context():
    ignored = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
    assert ".env" in ignored and ".env.*" in ignored and "venvAO*" in ignored
    assert "README.md" not in ignored  # uv_build needs README


def test_compose_reaches_postgres_by_service_name():
    compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    assert "DB_HOST: postgres" in compose and "condition: service_healthy" in compose


def test_postgres_gets_only_its_password():
    compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    postgres = compose.split("  postgres:\n", 1)[1]
    assert "env_file" not in postgres  # the model keys stay out of the database container
    assert "POSTGRES_PASSWORD: ${POSTGRES_PASSWORD" in postgres


def test_healthcheck_follows_the_port_variable():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "os.environ.get('PORT', '8000')" in dockerfile  # Cloud Run sets PORT=8080; the local check must follow it
    assert "127.0.0.1:8000" not in dockerfile


def test_deploy_files_hold_no_secret_and_stay_out_of_git():
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "deploy/cloudrun.env" in ignored and "secrets/" in ignored
    example = (ROOT / "deploy" / "cloudrun.env.example").read_text(encoding="utf-8")
    assert "API_KEY" not in example and "PASSWORD" not in example


def test_vm_startup_script_opens_postgres_to_the_subnet_only():
    script = (ROOT / "deploy" / "postgres-vm-startup.sh").read_text(encoding="utf-8")
    assert "hostssl agent agent 10.128.0.0/20 scram-sha-256" in script  # one database, user, subnet; TLS + password
    assert "0.0.0.0/0" not in script and "trust" not in script
    assert "CREATE ROLE" not in script and "PASSWORD '" not in script.upper()  # the password is set over SSH, not here
