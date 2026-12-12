import asyncio
import json

from mcp.shared.memory import create_connected_server_and_client_session
from typer.testing import CliRunner
from vmware_policy.serve import ServeOptions, configure

from tests.test_contract import CASES
from vmware_network_insight import ops, runtime
from vmware_network_insight.cli import app
from vmware_network_insight.mcp_server.server import mcp


class FixtureClient:
    def request(self, method, path, **kw):
        for _, (m, p, data, _) in CASES.items():
            if method == m and path == p:
                return data
        raise AssertionError("Unexpected fixture request")


def test_real_mcp_registration_dispatch_error_frames_and_read_annotation(monkeypatch):
    monkeypatch.setattr(runtime.ConnectionManager, "connect", lambda self, target: FixtureClient())
    configure(mcp, ServeOptions(skill="network_insight"))

    async def run():
        async with create_connected_server_and_client_session(mcp._mcp_server) as client:
            tools = (await client.list_tools()).tools
            assert {t.name for t in tools} == set(ops.TOOLS)
            for t in tools:
                assert t.annotations.readOnlyHint and not t.annotations.destructiveHint
                assert "target" in t.inputSchema["properties"]
                assert not {"token", "password", "host", "url"} & set(t.inputSchema["properties"])
                args = dict(CASES[t.name][3], target="lab")
                result = await client.call_tool(t.name, args)
                assert not result.isError, (t.name, result)
            assert (
                await client.call_tool(
                    "get_network_flow", {"entity_id": "../escape", "target": "lab"}
                )
            ).isError
            assert (await client.call_tool("list_network_flows", {"target": "missing"})).isError

    asyncio.run(run())


def test_cli_help_and_doctor_are_local_and_secret_free():
    r = CliRunner()
    for args in (
        ["--help"],
        ["flow", "--help"],
        ["application", "--help"],
        ["problem", "--help"],
        ["version"],
        ["doctor"],
    ):
        result = r.invoke(app, args)
        assert result.exit_code == 0, result.output
        assert "fixture-only-token" not in result.output


def test_cli_and_mcp_environment_resolution_pinned_to_manager(monkeypatch, tmp_path):
    monkeypatch.setattr(runtime.ConnectionManager, "connect", lambda self, target: FixtureClient())
    runner = CliRunner()
    result = runner.invoke(app, ["api-version", "-t", "lab"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["product_version"] is None
    cfg = runtime.manager()._config
    path = cfg.env_file.parent / "config.yaml"
    path.write_text("targets: {}", encoding="utf-8")
    assert runtime.resolve_target("lab") == "lab" and runtime.environment("lab") == "lab"
    assert runner.invoke(app, ["flow", "get", "../escape", "-t", "lab"]).exit_code != 0


def test_mcp_unexpected_error_is_masked_and_target_instructions(monkeypatch):
    from vmware_network_insight.mcp_server.server import _instructions

    assert "lab" in _instructions()
    assert "Choosing a target:" in _instructions()

    def broken(*args, **kwargs):
        raise ValueError("unexpected-secret-host-password")

    monkeypatch.setattr(runtime, "run", broken)

    async def run():
        async with create_connected_server_and_client_session(mcp._mcp_server) as client:
            result = await client.call_tool("get_network_insight_api_version", {"target": "lab"})
            assert result.isError
            assert "unexpected-secret" not in str(result)
            assert "operation failed" in str(result)

    asyncio.run(run())
