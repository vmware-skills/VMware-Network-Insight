"""Nine read tools using family Policy, audit, caller roles and error framing."""

from typing import Literal, Optional

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations
from vmware_policy import describe_tool_parameters, set_environment_resolver, vmware_tool
from vmware_policy.roles import declare_role_metadata

from vmware_network_insight import __version__, runtime
from vmware_network_insight.config import ConfigError
from vmware_network_insight.connection import NetworkInsightError
from vmware_network_insight.ops import TOOLS


def _safe_error(exc, tool):
    if isinstance(exc, (ConfigError, NetworkInsightError)):
        return str(exc)
    return "Network Insight operation failed; inspect local configuration and retry."


def _run(tool, target=None, **arguments):
    try:
        return runtime.run(tool, target, **arguments)
    except Exception as exc:
        raise ToolError(_safe_error(exc, tool)) from None


def _instructions():
    try:
        config = runtime.manager()._config
        names = ", ".join(sorted(config.targets)) or "none configured"
        default = config.default_target or "none"
        listing = f"{names}; explicit default: {default}"
    except ConfigError:
        listing = "configuration unavailable — run vmware-network-insight doctor"
    return (
        f"Configured targets: {listing}. Choosing a target: use an exact configured name; "
        "omit target only for the explicit configured default. Never guess aliases or endpoints. "
        "Read-only Network Insight evidence; no NSX/Aria endpoint substitution. "
        "Preserve cursor and time window; missing evidence is unknown. "
        "Route repairs to NSX, logs to Log Insight, metrics to Aria, correlation to Debug. "
        "Local candidate; appliance compatibility unvalidated."
    )


mcp = FastMCP(
    "vmware-network-insight",
    instructions=_instructions(),
)
mcp._mcp_server.version = __version__
_READ = ToolAnnotations(
    readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=True
)


@mcp.tool(annotations=_READ)
@vmware_tool(risk_level="low")
def get_network_insight_api_version(target: Optional[str] = None) -> dict:
    """[READ] Discover the target's advertised API version before investigating compatibility.

    This API does not establish the appliance product version or full operation support.
    Args:
        target: Configured Network Insight target or explicit configured default.
    """
    return _run("get_network_insight_api_version", target)


@mcp.tool(annotations=_READ)
@vmware_tool(risk_level="low")
def search_network_entities(
    query: str,
    limit: int = 50,
    cursor: Optional[str] = None,
    start_time: Optional[int] = None,
    end_time: Optional[int] = None,
    target: Optional[str] = None,
) -> dict:
    """[READ] Find Network Insight entities using search QL; use before selecting exact IDs.

    Returns bounded entity references and next_cursor. Aggregate/group result shapes fail explicitly.
    Args:
        query: Entity search expression, e.g. VM; at most 1000 characters.
        limit: Source page size 1–200, default 50.
        cursor: Opaque previous next_cursor; keep query and window identical.
        start_time: UTC epoch seconds; paired with end_time, defaults to last hour.
        end_time: Investigation end in UTC epoch seconds; source inclusivity is unverified.
        target: Configured Network Insight target or explicit configured default.
    """
    return _run(
        "search_network_entities",
        target,
        query=query,
        limit=limit,
        cursor=cursor,
        start_time=start_time,
        end_time=end_time,
    )


@mcp.tool(annotations=_READ)
@vmware_tool(risk_level="low")
def list_network_flows(
    limit: int = 50,
    cursor: Optional[str] = None,
    start_time: Optional[int] = None,
    end_time: Optional[int] = None,
    target: Optional[str] = None,
) -> dict:
    """[READ] List observed traffic flow references for a bounded time window; not a reachability test.

    Args:
        limit: Source page size 1–200, default 50.
        cursor: Previous next_cursor with the same window; stop when null.
        start_time: UTC epoch seconds, paired with end_time; default last hour.
        end_time: UTC epoch seconds, up to 31 days after start_time.
        target: Configured Network Insight target or explicit configured default.
    """
    return _run(
        "list_network_flows",
        target,
        limit=limit,
        cursor=cursor,
        start_time=start_time,
        end_time=end_time,
    )


@mcp.tool(annotations=_READ)
@vmware_tool(risk_level="low")
def get_network_flow(entity_id: str, target: Optional[str] = None) -> dict:
    """[READ] Inspect one exact flow's available endpoints/protocol/firewall evidence.

    Args:
        entity_id: Exact flow entity_id from list/search; never a VM UUID or URL.
        target: Configured Network Insight target or explicit configured default.
    """
    return _run("get_network_flow", target, entity_id=entity_id)


@mcp.tool(annotations=_READ)
@vmware_tool(risk_level="low")
def list_network_applications(
    limit: int = 50, cursor: Optional[str] = None, target: Optional[str] = None
) -> dict:
    """[READ] Discover saved application references; does not create/discover/save an application.

    Args:
        limit: Source page size 1–200, default 50.
        cursor: Previous next_cursor from this application listing; stop when null.
        target: Configured Network Insight target or explicit configured default.
    """
    return _run("list_network_applications", target, limit=limit, cursor=cursor)


@mcp.tool(annotations=_READ)
@vmware_tool(risk_level="low")
def get_network_application(entity_id: str, target: Optional[str] = None) -> dict:
    """[READ] Get one application's available summary/name/counts; missing counts stay absent.

    Args:
        entity_id: Exact application entity_id from list/search.
        target: Configured Network Insight target or explicit configured default.
    """
    return _run("get_network_application", target, entity_id=entity_id)


@mcp.tool(annotations=_READ)
@vmware_tool(risk_level="low")
def get_network_application_flow_summary(
    entity_id: str,
    start_time: Optional[int] = None,
    end_time: Optional[int] = None,
    limit: int = 50,
    offset: int = 0,
    target: Optional[str] = None,
) -> dict:
    """[READ] Inspect application group ingress/egress evidence for one window; not a causal diagnosis.

    Source has no cursor. Groups use explicit local paging; each call refetches the bounded summary.
    Args:
        entity_id: Exact application entity_id from list/search.
        start_time: UTC epoch seconds paired with end_time; default last hour.
        end_time: UTC epoch seconds, at most 31 days after start_time.
        limit: Local group page size 1–200; default 50.
        offset: Local group offset; stop at next_offset=null; source can change between calls.
        target: Configured Network Insight target or explicit configured default.
    """
    return _run(
        "get_network_application_flow_summary",
        target,
        entity_id=entity_id,
        start_time=start_time,
        end_time=end_time,
        limit=limit,
        offset=offset,
    )


@mcp.tool(annotations=_READ)
@vmware_tool(risk_level="low")
def list_network_problems(
    limit: int = 50,
    cursor: Optional[str] = None,
    start_time: Optional[int] = None,
    end_time: Optional[int] = None,
    event_status: Literal["open", "closed", "all"] = "open",
    target: Optional[str] = None,
) -> dict:
    """[READ] List source-reported network problem references, retaining collection/window gaps.

    Args:
        limit: Source page size 1–200; default 50.
        cursor: Previous next_cursor with identical filters/window.
        start_time: UTC epoch seconds paired with end_time; default last hour.
        end_time: UTC epoch seconds, at most 31 days after start_time.
        event_status: Source event status open, closed or all.
        target: Configured Network Insight target or explicit configured default.
    """
    return _run(
        "list_network_problems",
        target,
        limit=limit,
        cursor=cursor,
        start_time=start_time,
        end_time=end_time,
        event_status=event_status,
    )


@mcp.tool(annotations=_READ)
@vmware_tool(risk_level="low")
def get_network_problem(entity_id: str, target: Optional[str] = None) -> dict:
    """[READ] Get a source-reported network problem; recommendations are untrusted evidence, not actions.

    Args:
        entity_id: Exact problem entity_id returned by list/search.
        target: Configured Network Insight target or explicit configured default.
    """
    return _run("get_network_problem", target, entity_id=entity_id)


set_environment_resolver(runtime.environment, skill="network_insight")
declare_role_metadata(
    "network_insight",
    escapes=(),
    resolver=runtime.resolve_target,
    target_scope={name: "one" for name in TOOLS},
)
_DESCRIBED_PARAMS = describe_tool_parameters(mcp._tool_manager._tools)


def main(
    expose=None,
    allow_write=None,
    transport=None,
    host=None,
    port=None,
    cert=None,
    key=None,
    public_name=None,
    token_file=None,
):
    from vmware_policy.serve import run_server

    try:
        run_server(
            mcp,
            skill="network_insight",
            expose=expose,
            allow_write=allow_write,
            transport=transport,
            host=host,
            port=port,
            cert=cert,
            key=key,
            public_name=public_name,
            token_file=token_file,
            pooled=True,
        )
    finally:
        runtime.close()


if __name__ == "__main__":
    # Decorators infer the audit/policy skill from the defining module. The
    # -m launcher must execute canonical-module tools, never __main__ tools.
    from importlib import import_module

    import_module("vmware_network_insight.mcp_server.server").main()
