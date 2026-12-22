"""Native stdio MCP and CLI through a synthetic TLS appliance; no lab credentials."""

import asyncio
import json
import os
import shutil
import sqlite3
import ssl
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from tests.test_contract import CASES


def test_native_tls_mcp_cli_policy_audit_and_cleanup(tmp_path, monkeypatch):
    if shutil.which("openssl") is None:
        pytest.skip("synthetic TLS fixture requires the openssl executable")
    key = tmp_path / "key.pem"
    cert = tmp_path / "cert.pem"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-keyout",
            str(key),
            "-out",
            str(cert),
            "-days",
            "1",
            "-subj",
            "/CN=127.0.0.1",
            "-addext",
            "subjectAltName=IP:127.0.0.1",
        ],
        capture_output=True,
        check=True,
    )
    key.chmod(0o600)
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self.reply()

        def do_POST(self):
            self.reply()

        def reply(self):
            assert self.headers["Authorization"] == "NetworkInsight fixture-only-token"
            path = urlsplit(self.path).path
            seen.append((self.command, path))
            if self.command == "POST":
                self.rfile.read(int(self.headers.get("content-length", 0)))
            payload = next(
                (data for m, p, data, args in CASES.values() if m == self.command and p == path),
                None,
            )
            assert payload is not None
            body = json.dumps(payload).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    cfg = tmp_path / "native.yaml"
    cfg.write_text(
        f"default_target: lab\ntargets:\n  lab:\n    origin: https://127.0.0.1:{server.server_port}\n    environment: lab\n",
        encoding="utf-8",
    )
    home = tmp_path / "native-home"
    home.mkdir()
    env = {
        **os.environ,
        "HOME": str(home),
        "OPS_HOME": str(home / "ops"),
        "SSL_CERT_FILE": str(cert),
        "NO_PROXY": "127.0.0.1",
        "VMWARE_NETWORK_INSIGHT_CONFIG": str(cfg),
        "VMWARE_NETWORK_INSIGHT_LAB_TOKEN": "fixture-only-token",
    }
    env.pop("PYTHONPATH", None)
    env.pop("VMWARE_POLICY_DISABLED", None)
    repo = Path(__file__).resolve().parents[3]

    async def native():
        async with stdio_client(
            StdioServerParameters(
                command=sys.executable,
                args=["-m", "vmware_network_insight.mcp_server.server"],
                cwd=str(repo),
                env=env,
            )
        ) as (r, w):
            async with ClientSession(r, w) as client:
                info = await client.initialize()
                assert info.serverInfo.version == "0.1.0"
                assert len((await client.list_tools()).tools) == 9
                for tool, (method, path, data, args) in CASES.items():
                    result = await client.call_tool(
                        tool,
                        dict(
                            args,
                            target="lab",
                            **(
                                {"start_time": 100, "end_time": 200}
                                if tool
                                in (
                                    "search_network_entities",
                                    "list_network_flows",
                                    "list_network_problems",
                                    "get_network_application_flow_summary",
                                )
                                else {}
                            ),
                        ),
                    )
                    assert not result.isError, (tool, result)
                    assert "fixture-only-token" not in str(result)
                assert (
                    await client.call_tool(
                        "get_network_flow", {"entity_id": "../x", "target": "lab"}
                    )
                ).isError

    try:
        asyncio.run(native())
        assert len(seen) == 9
        args = [
            sys.executable,
            "-c",
            "from vmware_network_insight.cli import app; app()",
            "api-version",
            "-t",
            "lab",
        ]
        p = subprocess.run(
            args, cwd=repo, env=env, capture_output=True, text=True, timeout=30, encoding="utf-8"
        )
        assert p.returncode == 0, p.stderr
        assert json.loads(p.stdout)["api_version"] == "6.9" and len(seen) == 10
        (home / "ops/rules.yaml").write_text(
            "deny:\n  - name: deny-network-read\n    operations: [get_network_insight_api_version]\n",
            encoding="utf-8",
        )
        p = subprocess.run(
            args, cwd=repo, env=env, capture_output=True, text=True, timeout=30, encoding="utf-8"
        )
        assert p.returncode != 0 and len(seen) == 10
        db = home / "ops/audit.db"
        assert db.is_file()
        with sqlite3.connect(db) as con:
            rows = con.execute("select skill,tool,status,params,result from audit_log").fetchall()
        assert all(row[0] == "network_insight" for row in rows)
        assert any(row[2] == "denied" for row in rows)
        assert "fixture-only-token" not in str(rows)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
