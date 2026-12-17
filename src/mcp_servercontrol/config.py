"""Configuration models and inventory loader for MCP-ServerControl."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class ServerConfig(BaseModel):
    """Configuration for a single managed server."""

    os: Literal["linux", "windows"]
    shell: Literal["bash", "sh", "powershell", "cmd"] | None = None
    host: str
    port: int = Field(default=22, ge=1, le=65535)
    username: str
    key_path: str | None = None
    passphrase_env: str | None = None
    known_hosts: str | None = "~/.ssh/known_hosts"
    read_only: bool = False
    timeout_seconds: int = Field(default=30, ge=1, le=300)
    tags: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _set_default_shell_and_expand_paths(self) -> "ServerConfig":
        if self.shell is None:
            self.shell = "powershell" if self.os == "windows" else "bash"
        if self.key_path is not None:
            self.key_path = str(Path(self.key_path).expanduser())
        if self.known_hosts is not None:
            self.known_hosts = str(Path(self.known_hosts).expanduser())
        return self


class InventoryConfig(BaseModel):
    """Root inventory containing named servers."""

    servers: dict[str, ServerConfig] = Field(default_factory=dict)


def resolve_inventory_path(path: str | Path | None = None) -> Path:
    """Resolve the path to servers.json from argument, env var, or CWD."""
    if path is not None:
        return Path(path).expanduser()
    env_path = os.environ.get("MCP_SERVERS_FILE")
    if env_path:
        return Path(env_path).expanduser()
    return Path.cwd() / "servers.json"


def load_inventory(path: str | Path | None = None) -> InventoryConfig:
    """Load and validate the server inventory JSON file."""
    resolved = resolve_inventory_path(path)
    if not resolved.exists():
        raise FileNotFoundError(
            f"Inventory file not found at '{resolved}'. "
            "Copy 'servers.example.json' to 'servers.json' or set MCP_SERVERS_FILE."
        )
    raw = json.loads(resolved.read_text(encoding="utf-8"))
    return InventoryConfig.model_validate(raw)
