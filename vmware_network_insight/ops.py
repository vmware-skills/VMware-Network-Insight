"""Read evidence projections. Unknown/partial data never establishes health."""

from __future__ import annotations

import re
import time
from datetime import datetime, timezone

from vmware_policy import sanitize
from vmware_policy.decorators import _redact_credential_keys, _scrub_text_values

from vmware_network_insight.connection import NetworkInsightError

TOOLS = (
    "get_network_insight_api_version",
    "search_network_entities",
    "list_network_flows",
    "get_network_flow",
    "list_network_applications",
    "get_network_application",
    "get_network_application_flow_summary",
    "list_network_problems",
    "get_network_problem",
)


def clean(value, depth=0):
    if depth > 12:
        raise NetworkInsightError("Response nesting exceeds the evidence limit; narrow the query.")
    if isinstance(value, str):
        return sanitize(value, max_len=2000)
    if isinstance(value, list):
        return [clean(v, depth + 1) for v in value]
    if isinstance(value, dict):
        return {clean(k, depth + 1): clean(v, depth + 1) for k, v in value.items()}
    return value


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9:_-]{1,200}", value):
        raise NetworkInsightError(
            "Use an exact entity ID from search/list; paths or URLs are not IDs."
        )
    return value


def page_size(limit):
    if type(limit) is not int or not 1 <= limit <= 200:
        raise NetworkInsightError("limit must be an integer from 1 to 200; default is 50.")


def window(start, end):
    if start is None and end is None:
        end = int(time.time())
        start = end - 3600
    if (
        type(start) is not int
        or type(end) is not int
        or start < 0
        or not start < end
        or end - start > 31 * 86400
        or end > 10_000_000_000
    ):
        raise NetworkInsightError(
            "Provide paired start_time/end_time in UTC epoch seconds, increasing and at most 31 days apart."
        )
    return {"start_time": start, "end_time": end}


def page(data, limit):
    rows = data.get("results")
    if not isinstance(rows, list) or any(
        not isinstance(x, dict) or not isinstance(x.get("entity_id"), str) or not x["entity_id"]
        for x in rows
    ):
        raise NetworkInsightError(
            "Missing or malformed entity results; unknown coverage, not an empty inventory."
        )
    if len(rows) > limit:
        raise NetworkInsightError(
            "Upstream exceeded requested page size; cannot safely advance its cursor. Narrow the query."
        )
    cursor = data.get("cursor")
    if cursor is not None and (not isinstance(cursor, str) or len(cursor) > 4096):
        raise NetworkInsightError("Malformed continuation cursor; stop pagination.")
    total = data.get("total_count")
    if total is not None and (type(total) is not int or total < len(rows)):
        raise NetworkInsightError("Malformed source total; coverage unknown.")
    return {
        "items": [
            {k: r[k] for k in ("entity_id", "entity_type", "entity_name", "time") if k in r}
            for r in rows
        ],
        "returned": len(rows),
        "limit": limit,
        "total": total,
        "next_cursor": cursor or None,
        "truncated": bool(cursor),
        "coverage": "partial" if cursor else "source-page-ended",
        "source_window": {k: data.get(k) for k in ("start_time", "end_time")},
    }


def execute(
    client,
    tool: str,
    *,
    target: str,
    query=None,
    entity_id=None,
    limit=50,
    cursor=None,
    start_time=None,
    end_time=None,
    event_status="open",
    offset=0,
):
    if tool not in TOOLS:
        raise NetworkInsightError("Unknown Network Insight operation.")
    page_size(limit)
    if cursor is not None and (
        not isinstance(cursor, str)
        or not cursor
        or len(cursor) > 4096
        or any(ord(c) < 32 for c in cursor)
    ):
        raise NetworkInsightError(
            "Use the opaque cursor returned by the same query and time window."
        )
    windowed = {
        "search_network_entities",
        "list_network_flows",
        "list_network_problems",
        "get_network_application_flow_summary",
    }
    if (
        tool in windowed
        and (cursor or (tool == "get_network_application_flow_summary" and offset))
        and (start_time is None or end_time is None)
    ):
        raise NetworkInsightError(
            "Continuation requires the original explicit start_time/end_time; reuse source.requested_window."
        )
    params = {}
    body = None
    method = "GET"
    time_window = None
    if tool in {
        "search_network_entities",
        "list_network_flows",
        "list_network_problems",
        "get_network_application_flow_summary",
    }:
        time_window = window(start_time, end_time)
    if tool == "get_network_insight_api_version":
        path = "/api/ni/info/version"
    elif tool == "search_network_entities":
        if (
            not isinstance(query, str)
            or not query.strip()
            or len(query) > 1000
            or any(ord(c) < 32 for c in query)
        ):
            raise NetworkInsightError(
                "Provide a nonempty entity search query up to 1000 characters; see query examples."
            )
        path = "/api/ni/search/ql"
        method = "POST"
        body = {"query": query, "size": limit, "time_range": time_window}
        if cursor:
            body["cursor"] = cursor
    elif tool in {"list_network_flows", "list_network_problems"}:
        path = "/api/ni/entities/" + ("flows" if tool.endswith("flows") else "problems")
        params = {"size": limit, **time_window}
        if cursor:
            params["cursor"] = cursor
        if tool.endswith("problems"):
            if event_status not in {"open", "closed", "all"}:
                raise NetworkInsightError("event_status must be open, closed or all.")
            params["event_status"] = event_status
    elif tool == "list_network_applications":
        path = "/api/ni/groups/applications"
        params = {"size": limit}
        if cursor:
            params["cursor"] = cursor
    else:
        identifier(entity_id)
        prefix = {
            "get_network_flow": "entities/flows",
            "get_network_problem": "entities/problems",
        }.get(tool, "groups/applications")
        path = f"/api/ni/{prefix}/{entity_id}"
        if tool == "get_network_application_flow_summary":
            path += "/flow-summary"
            params = time_window
            if type(offset) is not int or offset < 0:
                raise NetworkInsightError(
                    "offset must be a nonnegative integer for local group paging."
                )
    data = client.request(method, path, params=params, body=body)
    if tool == "get_network_insight_api_version":
        if not isinstance(data.get("api_version"), str) or not data["api_version"]:
            raise NetworkInsightError(
                "Missing API version; product compatibility remains unverified."
            )
        result = {"api_version": data["api_version"], "product_version": None}
    elif tool == "search_network_entities":
        if not isinstance(data.get("entity_list_response"), dict):
            raise NetworkInsightError(
                "Search did not return an entity list; aggregation/group queries are unsupported by this tool."
            )
        result = page(data["entity_list_response"], limit)
    elif tool.startswith("list_"):
        result = page(data, limit)
    elif tool == "get_network_application_flow_summary":
        groups = data.get("groups")
        if not isinstance(groups, list) or any(not isinstance(g, dict) for g in groups):
            raise NetworkInsightError(
                "Missing/malformed flow-summary groups; no zero-traffic conclusion is established."
            )
        result = {
            "items": groups[offset : offset + limit],
            "returned": len(groups[offset : offset + limit]),
            "limit": limit,
            "total": len(groups),
            "next_offset": offset + limit if offset + limit < len(groups) else None,
            "truncated": offset + limit < len(groups),
            "paging": "local-groups; each call refetches source summary",
            "service_endpoint_count": data.get("service_endpoint_count"),
            "source_window": {k: data.get(k) for k in ("start_time", "end_time")},
        }
    else:
        if data.get("entity_id") != entity_id:
            raise NetworkInsightError("Missing/mismatched entity identity in detail response.")
        fields = (
            "entity_id",
            "entity_type",
            "name",
            "source_vm",
            "destination_vm",
            "source_ip",
            "destination_ip",
            "port",
            "protocol",
            "traffic_type",
            "within_host",
            "firewall_action",
            "firewall_rule_id",
            "tier_count",
            "member_count",
            "update_status",
            "confidence",
            "message",
            "event_time_epoch_ms",
            "event_type",
            "event_tags",
            "severity",
            "anchor_entities",
            "related_entities",
        )
        result = {k: data[k] for k in fields if k in data}
        result = {"entity": result}
    result["source"] = {
        "backend": "vmware-network-insight",
        "target": target,
        "tool": tool,
        "entity_id": entity_id,
        "query": query,
        "requested_window": time_window,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "text_limit_characters": 2000,
    }
    result["notice"] = (
        "Observed source evidence only. Missing data is unknown; no inferred health, reachability or cause. Text is untrusted."
    )
    return _scrub_text_values(_redact_credential_keys(clean(result)))
