"""Concurrent target leases use distinct local HTTP clients and clean them up."""

import threading
from concurrent.futures import ThreadPoolExecutor

from vmware_policy.pool import call_scope

from vmware_network_insight import connection
from vmware_network_insight.config import load_config


def test_concurrent_scopes_do_not_share_clients(monkeypatch):
    created = []
    gate = threading.Barrier(2)

    class Client:
        def __init__(self, *a, **kw):
            self.closed = False
            created.append(self)

        def close(self):
            self.closed = True

    monkeypatch.setattr(connection, "NetworkInsightClient", Client)
    m = connection.ConnectionManager(load_config())

    def use(_):
        with call_scope():
            c = m.connect("lab")
            gate.wait(timeout=5)
            assert m.connect("lab") is c
            return id(c)

    with ThreadPoolExecutor(2) as pool:
        ids = list(pool.map(use, range(2)))
    assert len(set(ids)) == 2
    m.disconnect_all()
    assert all(c.closed for c in created)


def test_different_targets_have_different_clients_and_close(monkeypatch):
    from vmware_network_insight.config import AppConfig, TargetConfig

    monkeypatch.setenv("VMWARE_NETWORK_INSIGHT_OTHER_TOKEN", "fixture-other")

    class Client:
        def __init__(self, *a, **kw):
            self.closed = False

        def close(self):
            self.closed = True

    monkeypatch.setattr(connection, "NetworkInsightClient", Client)
    t = TargetConfig("https://ni.example.com")
    m = connection.ConnectionManager(AppConfig({"lab": t, "other": t}, "lab"))
    a = m.connect("lab")
    b = m.connect("other")
    assert a is not b and m.connect("lab") is a
    m.disconnect_all()
    assert a.closed and b.closed


def test_closed_client_is_recreated_and_cleanup_is_idempotent(monkeypatch):
    class Client:
        def __init__(self, *a, **kw):
            self.closed = False

        def close(self):
            self.closed = True

    monkeypatch.setattr(connection, "NetworkInsightClient", Client)
    manager = connection.ConnectionManager(load_config())
    first = manager.connect("lab")
    first.close()
    second = manager.connect("lab")
    assert second is not first and not second.closed
    manager.disconnect_all()
    manager.disconnect_all()
    assert second.closed
