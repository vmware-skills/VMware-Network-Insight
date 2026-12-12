import os
import tempfile
from pathlib import Path

import pytest

SANDBOX = tempfile.TemporaryDirectory(prefix="network-insight-tests-")
os.environ["HOME"] = SANDBOX.name
os.environ["USERPROFILE"] = SANDBOX.name
os.environ["OPS_HOME"] = str(Path(SANDBOX.name) / "ops")


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    from vmware_network_insight import runtime

    runtime.close()
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("OPS_HOME", str(tmp_path / "ops"))
    from vmware_policy.audit import reset_engine
    from vmware_policy.policy import reset_policy_engine

    reset_engine()
    reset_policy_engine()
    cfg = tmp_path / "config.yaml"
    cfg.write_text(
        "default_target: lab\ntargets:\n  lab:\n    origin: https://ni.example.com\n    environment: lab\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("VMWARE_NETWORK_INSIGHT_CONFIG", str(cfg))
    monkeypatch.setenv("VMWARE_NETWORK_INSIGHT_LAB_TOKEN", "fixture-only-token")
    yield
    runtime.close()
