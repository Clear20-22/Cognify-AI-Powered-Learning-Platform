from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[4]


def test_render_blueprint_keeps_secrets_out_of_source_and_uses_one_worker():
    blueprint = yaml.safe_load((ROOT / "render.yaml").read_text(encoding="utf-8"))
    service = blueprint["services"][0]
    variables = {entry["key"]: entry for entry in service["envVars"]}

    assert service["runtime"] == "docker"
    assert service["dockerfilePath"] == "./backend/Dockerfile"
    assert service["healthCheckPath"] == "/health"
    assert service["numInstances"] == 1
    assert variables["SECRET_KEY"]["generateValue"] is True
    assert all(variables[name]["sync"] is False for name in (
        "MONGODB_URI", "GROQ_API_KEY", "GEMINI_API_KEY", "CORS_ORIGINS"
    ))


def test_production_container_binds_provider_port_without_reload_or_extra_workers():
    dockerfile = (ROOT / "backend" / "Dockerfile").read_text(encoding="utf-8")

    assert "--port ${PORT:-8000} --workers 1" in dockerfile
    assert "--reload" not in dockerfile
    assert "localhost:${PORT:-8000}/health" in dockerfile


def test_compose_does_not_supply_a_default_production_secret():
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    backend = compose["services"]["backend"]

    assert backend["env_file"][0]["path"] == "backend/.env"
    assert backend["env_file"][0]["required"] is False
    assert "SECRET_KEY" not in backend.get("environment", {})
