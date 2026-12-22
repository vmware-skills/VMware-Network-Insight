import os

import pytest

from vmware_network_insight.config import ConfigError, load_config


@pytest.mark.parametrize(
    "origin",
    [
        "http://ni.example.com",
        "https://u:p@ni.example.com",
        "https://ni.example.com/api/ni",
        "https://ni.example.com?q=token",
        "https://ni.example.com/#fragment",
        "https://ni.example.com:0",
    ],
)
def test_refuses_untrusted_origin(origin, tmp_path):
    import yaml

    p = tmp_path / "bad.yaml"
    p.write_text(yaml.safe_dump({"targets": {"lab": {"origin": origin}}}), encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(p)


def test_no_implicit_first_target(tmp_path):
    p = tmp_path / "no-default.yaml"
    p.write_text("targets:\n  lab:\n    origin: https://ni.example.com\n", encoding="utf-8")
    cfg = load_config(p)
    with pytest.raises(ConfigError):
        cfg.resolve(None)
    with pytest.raises(ConfigError):
        cfg.resolve("missing")
    assert cfg.resolve("lab") == "lab"


def test_secrets_cannot_live_in_yaml(tmp_path):
    p = tmp_path / "bad.yaml"
    p.write_text(
        "targets:\n  lab:\n    origin: https://ni.example.com\n    token: not-allowed\n",
        encoding="utf-8",
    )
    with pytest.raises(ConfigError):
        load_config(p)


def test_dotenv_permission_and_precedence(tmp_path, monkeypatch):
    cfg = load_config()
    env = cfg.env_file
    env.write_text("VMWARE_NETWORK_INSIGHT_LAB_TOKEN=file-token\n", encoding="utf-8")
    env.chmod(0o600)
    assert cfg.token("lab") == "fixture-only-token"
    monkeypatch.delenv("VMWARE_NETWORK_INSIGHT_LAB_TOKEN")
    assert cfg.token("lab") == "file-token"
    if os.name != "nt":
        env.chmod(0o644)
        with pytest.raises(ConfigError):
            cfg.token("lab")


def test_dotenv_symlink_is_refused(tmp_path, monkeypatch):
    monkeypatch.delenv("VMWARE_NETWORK_INSIGHT_LAB_TOKEN")
    cfg = load_config()
    env = cfg.env_file
    env.unlink(missing_ok=True)
    real = tmp_path / "real"
    real.write_text("x", encoding="utf-8")
    try:
        env.symlink_to(real)
    except OSError as exc:
        if getattr(exc, "winerror", None) == 1314:
            pytest.skip("Windows account lacks symbolic-link privilege (1314)")
        raise
    with pytest.raises(ConfigError):
        cfg.token("lab")
