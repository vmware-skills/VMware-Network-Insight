"""Local targets and externally provisioned tokens; no secret in YAML."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import yaml
from dotenv import dotenv_values
from vmware_policy.fsperms import check_secret_file

CONFIG_DIR = Path.home() / ".vmware-network-insight"
CONFIG_FILE = CONFIG_DIR / "config.yaml"


class ConfigError(ValueError):
    """Authored configuration error; never includes raw file contents."""


def resolve_config_path(config_path: Path | None = None) -> Path:
    return Path(
        config_path or os.environ.get("VMWARE_NETWORK_INSIGHT_CONFIG") or CONFIG_FILE
    ).expanduser()


def token_key(name: str) -> str:
    return "VMWARE_NETWORK_INSIGHT_" + name.upper().replace("-", "_") + "_TOKEN"


@dataclass(frozen=True)
class TargetConfig:
    origin: str
    verify_ssl: bool = True
    environment: str = ""


@dataclass(frozen=True)
class AppConfig:
    targets: dict[str, TargetConfig]
    default_target: str | None = None
    env_file: Path = CONFIG_DIR / ".env"

    def resolve(self, target: str | None) -> str:
        name = target if target is not None else self.default_target
        if not name or name not in self.targets:
            raise ConfigError(
                "Select an exact configured target or set default_target; run doctor."
            )
        return name

    def environment_for(self, target: str | None) -> str:
        return self.targets[self.resolve(target)].environment

    def token(self, name: str) -> str:
        key = token_key(name)
        value = os.environ.get(key)
        if not value and self.env_file.exists():
            if self.env_file.is_symlink() or check_secret_file(self.env_file).verdict == "too_open":
                raise ConfigError("Credential .env must be a regular owner-only file (chmod 600).")
            value = dotenv_values(self.env_file).get(key)
        if not isinstance(value, str) or not value or any(c.isspace() for c in value):
            raise ConfigError(
                "Set the selected target's Network Insight token in environment or owner-only .env; see setup-guide."
            )
        return value


def load_config(config_path: Path | None = None) -> AppConfig:
    path = resolve_config_path(config_path)
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError, UnicodeError):
        raise ConfigError(
            "Cannot read target configuration; create config.yaml as in setup-guide."
        ) from None
    if not isinstance(raw, dict) or not isinstance(raw.get("targets"), dict):
        raise ConfigError("Configuration requires a targets mapping.")
    targets = {}
    for name, item in raw["targets"].items():
        if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,63}", name):
            raise ConfigError(
                "Target names must be lowercase letters/digits/hyphens, starting with a letter."
            )
        if not isinstance(item, dict) or set(item) - {"origin", "verify_ssl", "environment"}:
            raise ConfigError(
                "Target accepts only origin, verify_ssl and environment; credentials belong in .env."
            )
        origin = item.get("origin")
        if not isinstance(origin, str):
            raise ConfigError("Set an HTTPS origin such as https://ni.example.com.")
        try:
            url = urlsplit(origin)
            port = url.port
        except ValueError:
            raise ConfigError("Invalid HTTPS origin or port.") from None
        if (
            url.scheme != "https"
            or not url.hostname
            or url.username
            or url.password
            or url.path not in ("", "/")
            or url.query
            or url.fragment
            or any(c.isspace() for c in origin)
            or (port is not None and port < 1)
        ):
            raise ConfigError(
                "Origin must be HTTPS host[:port], without credentials, API path or query."
            )
        verify = item.get("verify_ssl", True)
        if type(verify) is not bool or not isinstance(item.get("environment", ""), str):
            raise ConfigError("verify_ssl must be boolean; environment must be text.")
        targets[name] = TargetConfig(origin.rstrip("/"), verify, item.get("environment", ""))
    default = raw.get("default_target")
    if default is not None and (not isinstance(default, str) or default not in targets):
        raise ConfigError("default_target must name a configured target.")
    return AppConfig(targets, default, path.parent / ".env")
