"""JSON CLI twins use the same Policy/audit names as MCP."""

from __future__ import annotations

import functools
import json
import sys
from typing import Optional

import typer
from vmware_policy import audited, cli_local

from vmware_network_insight import __version__, runtime
from vmware_network_insight.config import ConfigError, load_config, token_key
from vmware_network_insight.connection import NetworkInsightError

for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(errors="backslashreplace")
    except (AttributeError, ValueError, OSError):
        pass

app = typer.Typer(
    no_args_is_help=True, help="Network Insight read-only traffic/application/problem evidence."
)
flow = typer.Typer(no_args_is_help=True)
application = typer.Typer(no_args_is_help=True)
problem = typer.Typer(no_args_is_help=True)
app.add_typer(flow, name="flow")
app.add_typer(application, name="application")
app.add_typer(problem, name="problem")


def friendly(fn):
    @functools.wraps(fn)
    def wrap(*a, **kw):
        try:
            return fn(*a, **kw)
        except (NetworkInsightError, ConfigError) as e:
            typer.echo(json.dumps({"error": str(e)}), err=True)
            raise typer.Exit(1) from None
        except typer.Exit:
            raise
        except Exception:
            typer.echo(
                '{"error":"Operation failed; run doctor and verify the API contract."}', err=True
            )
            raise typer.Exit(1) from None
        finally:
            runtime.close()

    return wrap


def emit(tool, target, **kw):
    typer.echo(json.dumps(runtime.run(tool, target, **kw), ensure_ascii=False))


@app.command()
@cli_local("Reports installed package version, no remote access.")
def version():
    """Show installed package version."""
    typer.echo(__version__)


@app.command()
@cli_local("Checks only local configuration and credential presence; no API calls or token output.")
@friendly
def doctor():
    """Check local target configuration and credential presence, without logging in."""
    cfg = load_config()
    rows = []
    for name, t in cfg.targets.items():
        try:
            cfg.token(name)
            present = True
        except ConfigError:
            present = False
        rows.append(
            {
                "target": name,
                "token_present": present,
                "token_variable": token_key(name),
                "tls_verified": t.verify_ssl,
            }
        )
    typer.echo(
        json.dumps(
            {
                "version": __version__,
                "targets": rows,
                "default_target": cfg.default_target,
                "remote_tested": False,
            }
        )
    )
    if not rows or not all(r["token_present"] for r in rows):
        raise typer.Exit(1)


@app.command()
@cli_local("Starts a server; its tool invocations are independently guarded and audited.")
def mcp(
    expose: Optional[str] = None,
    allow_write: Optional[str] = None,
    transport: Optional[str] = None,
    host: Optional[str] = None,
    port: Optional[int] = None,
    cert: Optional[str] = None,
    key: Optional[str] = None,
    public_name: Optional[str] = None,
    token_file: Optional[str] = None,
):
    """Serve stdio, or existing authenticated family HTTPS transport."""
    from vmware_network_insight.mcp_server.server import main

    main(
        expose=expose,
        allow_write=allow_write,
        transport=transport,
        host=host,
        port=port,
        cert=cert,
        key=key,
        public_name=public_name,
        token_file=token_file,
    )


@app.command("api-version")
@audited("get_network_insight_api_version")
@friendly
def api_version(target: Optional[str] = typer.Option(None, "--target", "-t")):
    """Read advertised API version; does not prove appliance version compatibility."""
    emit("get_network_insight_api_version", target)


@app.command()
@audited("search_network_entities")
@friendly
def search(
    query: str,
    target: Optional[str] = typer.Option(None, "--target", "-t"),
    limit: int = 50,
    cursor: Optional[str] = None,
    start_time: Optional[int] = None,
    end_time: Optional[int] = None,
):
    """Search entity references (not aggregation/group queries)."""
    emit(
        "search_network_entities",
        target,
        query=query,
        limit=limit,
        cursor=cursor,
        start_time=start_time,
        end_time=end_time,
    )


@flow.command("list")
@audited("list_network_flows")
@friendly
def flow_list(
    target: Optional[str] = typer.Option(None, "--target", "-t"),
    limit: int = 50,
    cursor: Optional[str] = None,
    start_time: Optional[int] = None,
    end_time: Optional[int] = None,
):
    """List observed flow references; default window is the last hour."""
    emit(
        "list_network_flows",
        target,
        limit=limit,
        cursor=cursor,
        start_time=start_time,
        end_time=end_time,
    )


@flow.command("get")
@audited("get_network_flow")
@friendly
def flow_get(entity_id: str, target: Optional[str] = typer.Option(None, "--target", "-t")):
    """Read one exact flow's details."""
    emit("get_network_flow", target, entity_id=entity_id)


@application.command("list")
@audited("list_network_applications")
@friendly
def application_list(
    target: Optional[str] = typer.Option(None, "--target", "-t"),
    limit: int = 50,
    cursor: Optional[str] = None,
):
    """List application references with source cursor pagination."""
    emit("list_network_applications", target, limit=limit, cursor=cursor)


@application.command("get")
@audited("get_network_application")
@friendly
def application_get(entity_id: str, target: Optional[str] = typer.Option(None, "--target", "-t")):
    """Read one application's summary."""
    emit("get_network_application", target, entity_id=entity_id)


@application.command("flows")
@audited("get_network_application_flow_summary")
@friendly
def application_flows(
    entity_id: str,
    target: Optional[str] = typer.Option(None, "--target", "-t"),
    limit: int = 50,
    offset: int = 0,
    start_time: Optional[int] = None,
    end_time: Optional[int] = None,
):
    """Read application group traffic; local group pages refetch the source."""
    emit(
        "get_network_application_flow_summary",
        target,
        entity_id=entity_id,
        limit=limit,
        offset=offset,
        start_time=start_time,
        end_time=end_time,
    )


@problem.command("list")
@audited("list_network_problems")
@friendly
def problem_list(
    target: Optional[str] = typer.Option(None, "--target", "-t"),
    limit: int = 50,
    cursor: Optional[str] = None,
    start_time: Optional[int] = None,
    end_time: Optional[int] = None,
    event_status: str = "open",
):
    """List problem references; missing evidence is not healthy."""
    emit(
        "list_network_problems",
        target,
        limit=limit,
        cursor=cursor,
        start_time=start_time,
        end_time=end_time,
        event_status=event_status,
    )


@problem.command("get")
@audited("get_network_problem")
@friendly
def problem_get(entity_id: str, target: Optional[str] = typer.Option(None, "--target", "-t")):
    """Read one source-reported problem."""
    emit("get_network_problem", target, entity_id=entity_id)
