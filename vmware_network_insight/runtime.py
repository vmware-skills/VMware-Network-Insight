"""One pinned config/manager for role resolution and dispatch; explicit cleanup."""

import atexit
import threading

from vmware_policy import set_environment_resolver

from vmware_network_insight import ops
from vmware_network_insight.config import load_config
from vmware_network_insight.connection import ConnectionManager

_lock = threading.Lock()
_manager = None


def manager():
    global _manager
    with _lock:
        if _manager is None:
            _manager = ConnectionManager(load_config())
        return _manager


def resolve_target(target):
    return manager()._config.resolve(target)


def environment(target):
    return manager()._config.environment_for(target)


def run(tool, target=None, **arguments):
    m = manager()
    name = m._config.resolve(target)
    return ops.execute(m.connect(name), tool, target=name, **arguments)


def close():
    global _manager
    with _lock:
        if _manager is not None:
            _manager.disconnect_all()
            _manager = None


atexit.register(close)


set_environment_resolver(environment, skill="network_insight")
