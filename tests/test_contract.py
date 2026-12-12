import json

import httpx
import pytest

from vmware_network_insight import ops
from vmware_network_insight.config import TargetConfig
from vmware_network_insight.connection import NetworkInsightClient, NetworkInsightError

PAGE = {
    "results": [{"entity_id": "1:2:3", "entity_type": "Flow", "entity_name": "sample"}],
    "total_count": 2,
    "cursor": "next==",
    "start_time": 100,
    "end_time": 200,
}
CASES = {
    "get_network_insight_api_version": ("GET", "/api/ni/info/version", {"api_version": "6.9"}, {}),
    "search_network_entities": (
        "POST",
        "/api/ni/search/ql",
        {"entity_list_response": PAGE},
        {"query": "VM"},
    ),
    "list_network_flows": ("GET", "/api/ni/entities/flows", PAGE, {}),
    "get_network_flow": (
        "GET",
        "/api/ni/entities/flows/1:2:3",
        {"entity_id": "1:2:3", "protocol": "TCP", "source_vm": {"entity_id": "vm-A"}},
        {"entity_id": "1:2:3"},
    ),
    "list_network_applications": ("GET", "/api/ni/groups/applications", PAGE, {}),
    "get_network_application": (
        "GET",
        "/api/ni/groups/applications/1:2:3",
        {"entity_id": "1:2:3", "name": "app"},
        {"entity_id": "1:2:3"},
    ),
    "get_network_application_flow_summary": (
        "GET",
        "/api/ni/groups/applications/1:2:3/flow-summary",
        {
            "groups": [{"group_id": "g", "flow_summary": {"ingress_bytes": 1}}],
            "start_time": 100,
            "end_time": 200,
        },
        {"entity_id": "1:2:3"},
    ),
    "list_network_problems": ("GET", "/api/ni/entities/problems", PAGE, {}),
    "get_network_problem": (
        "GET",
        "/api/ni/entities/problems/1:2:3",
        {"entity_id": "1:2:3", "message": "Observed event"},
        {"entity_id": "1:2:3"},
    ),
}


@pytest.mark.parametrize("tool", ops.TOOLS)
def test_reviewed_routes_params_and_provenance(tool):
    method, path, payload, args = CASES[tool]
    requests = []

    def handler(req):
        requests.append(req)
        assert req.method == method and req.url.path == path
        assert req.headers["Authorization"] == "NetworkInsight fixture-only-token"
        if tool == "search_network_entities":
            assert json.loads(req.content) == {
                "query": "VM",
                "size": 50,
                "time_range": {"start_time": 100, "end_time": 200},
            }
        return httpx.Response(200, json=payload)

    c = NetworkInsightClient(
        TargetConfig("https://ni.example.com"),
        "fixture-only-token",
        transport=httpx.MockTransport(handler),
    )
    result = ops.execute(c, tool, target="lab", start_time=100, end_time=200, **args)
    assert (
        len(requests) == 1
        and result["source"]["tool"] == tool
        and result["source"]["target"] == "lab"
    )
    assert result["source"]["fetched_at"]
    if tool.startswith("list_") or tool == "search_network_entities":
        assert result["next_cursor"] == "next==" and result["truncated"] is True
    if tool == "get_network_insight_api_version":
        assert result["product_version"] is None
    c.close()


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"results": None},
        {"results": [None]},
        {"results": [{}]},
        {"results": [], "cursor": 123},
        {"results": [], "total_count": False},
    ],
)
def test_malformed_page_is_not_empty_success(payload):
    with pytest.raises(NetworkInsightError):
        ops.page(payload, 50)


def test_oversize_page_cannot_skip_rows_under_advanced_cursor():
    with pytest.raises(NetworkInsightError):
        ops.page({"results": [{"entity_id": str(i)} for i in range(3)], "cursor": "skip"}, 2)


@pytest.mark.parametrize("bad", ["../secret", "https://other/x", "a/b", "a?x=1", "a#frag", ""])
def test_bad_id_never_dispatches(bad):
    class NoCall:
        def request(self, *a, **k):
            raise AssertionError("must not dispatch")

    with pytest.raises(NetworkInsightError):
        ops.execute(NoCall(), "get_network_flow", target="lab", entity_id=bad)


@pytest.mark.parametrize(
    "start,end",
    [(None, 100), (100, None), (100000, 10), (1, 32 * 86400), (True, 100), (1, 1000000000000)],
)
def test_invalid_window_never_dispatches(start, end):
    class NoCall:
        def request(self, *a, **k):
            raise AssertionError("must not dispatch")

    with pytest.raises(NetworkInsightError):
        ops.execute(NoCall(), "list_network_flows", target="lab", start_time=start, end_time=end)


@pytest.mark.parametrize("status", [301, 400, 401, 403, 404, 429, 500])
def test_denied_and_invalid_http_never_become_observations(status):
    seen = []

    def handler(r):
        seen.append(r)
        return httpx.Response(
            status, text="password=private token fixture-only-token https://private.example"
        )

    c = NetworkInsightClient(
        TargetConfig("https://ni.example.com"),
        "fixture-only-token",
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(NetworkInsightError) as e:
        c.request("GET", "/api/ni/entities/flows")
    assert (
        len(seen) == 1
        and "private" not in str(e.value)
        and "fixture-only-token" not in str(e.value)
    )
    c.close()


def test_retry_is_bounded_then_circuit_opens(monkeypatch):
    monkeypatch.setattr("vmware_network_insight.connection.time.sleep", lambda _: None)
    seen = []

    def handler(r):
        seen.append(r)
        return httpx.Response(503)

    c = NetworkInsightClient(
        TargetConfig("https://ni.example.com"),
        "fixture-only-token",
        transport=httpx.MockTransport(handler),
    )
    for _ in range(3):
        with pytest.raises(NetworkInsightError):
            c.request("POST", "/api/ni/search/ql", body={"query": "VM"})
    assert len(seen) == 6
    with pytest.raises(NetworkInsightError, match="circuit"):
        c.request("GET", "/api/ni/entities/flows")
    assert len(seen) == 6
    c.close()


def test_read_only_allowlist_and_limit_before_connection():
    c = NetworkInsightClient(
        TargetConfig("https://ni.example.com"),
        "fixture-only-token",
        transport=httpx.MockTransport(lambda r: pytest.fail("unexpected request")),
    )
    for method, path in [
        ("DELETE", "/api/ni/auth/token"),
        ("POST", "/api/ni/groups/applications"),
        ("GET", "https://outside.example"),
        ("GET", "/api/ni/entities/flows/../problems"),
    ]:
        with pytest.raises(NetworkInsightError):
            c.request(method, path)
    for n in (0, 201, True):
        with pytest.raises(NetworkInsightError):
            ops.execute(c, "list_network_flows", target="lab", limit=n)
    c.close()


def test_redacts_echoed_token_controls_and_credential_keys():
    c = NetworkInsightClient(
        TargetConfig("https://ni.example.com"),
        "fixture-only-token",
        transport=httpx.MockTransport(
            lambda r: httpx.Response(
                200,
                json={
                    "entity_id": "1:2:3",
                    "message": "fixture-only-token pass\u202eword=synthetic-secret\x00",
                },
            )
        ),
    )
    result = ops.execute(c, "get_network_problem", target="lab", entity_id="1:2:3")
    text = json.dumps(result)
    assert (
        "fixture-only-token" not in text
        and "synthetic-secret" not in text
        and "\\u0000" not in text
    )
    c.close()


def test_summary_missing_groups_and_identity_mismatch_fail():
    class Response:
        def request(self, *a, **k):
            return {}

    for tool in ("get_network_application_flow_summary", "get_network_problem"):
        with pytest.raises(NetworkInsightError):
            ops.execute(Response(), tool, target="lab", entity_id="1:2:3")


@pytest.mark.parametrize(
    "tool,args",
    [
        ("list_network_flows", {"cursor": "next=="}),
        ("search_network_entities", {"query": "VM", "cursor": "next=="}),
        ("get_network_application_flow_summary", {"entity_id": "1:2:3", "offset": 50}),
    ],
)
def test_continuation_cannot_silently_move_default_window(tool, args):
    class NoCall:
        def request(self, *a, **k):
            raise AssertionError("must not dispatch")

    with pytest.raises(NetworkInsightError, match="original explicit"):
        ops.execute(NoCall(), tool, target="lab", **args)


def test_response_size_limit_and_invalid_json_are_not_observations():
    from vmware_network_insight.connection import MAX_BYTES

    for content in (b"x" * (MAX_BYTES + 1), b"not-json", b"[]"):
        c = NetworkInsightClient(
            TargetConfig("https://ni.example.com"),
            "fixture-only-token",
            transport=httpx.MockTransport(lambda r: httpx.Response(200, content=content)),
        )
        with pytest.raises(NetworkInsightError):
            c.request("GET", "/api/ni/entities/flows")
        c.close()
