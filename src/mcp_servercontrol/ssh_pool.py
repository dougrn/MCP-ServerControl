"""AsyncSSH connection pool and SFTP operations for MCP-ServerControl."""

from __future__ import annotations

import asyncio
import os
from typing import Any

import asyncssh
from pydantic import BaseModel

from .config import ServerConfig


class CommandResult(BaseModel):
    """Result of a remote SSH command execution."""

    exit_code: int
    stdout: str
    stderr: str


class SSHPoolManager:
    """Manages persistent AsyncSSH connections keyed by server alias."""

    def __init__(self) -> None:
        self._connections: dict[str, asyncssh.SSHClientConnection] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    def _get_lock(self, alias: str) -> asyncio.Lock:
        if alias not in self._locks:
            self._locks[alias] = asyncio.Lock()
        return self._locks[alias]

    async def get_connection(self, alias: str, server: ServerConfig) -> asyncssh.SSHClientConnection:
        """Return an active SSH connection from the pool, or open a new one."""
        lock = self._get_lock(alias)
        async with lock:
            conn = self._connections.get(alias)
            if conn is not None and not conn.is_closed():
                return conn

            connect_kwargs: dict[str, Any] = {
                "host": server.host,
                "port": server.port,
                "username": server.username,
                "known_hosts": server.known_hosts,
                "connect_timeout": server.timeout_seconds,
            }

            if server.key_path:
                connect_kwargs["client_keys"] = [server.key_path]
            if server.passphrase_env:
                passphrase = os.environ.get(server.passphrase_env)
                if passphrase is not None:
                    connect_kwargs["passphrase"] = passphrase

            conn = await asyncssh.connect(**connect_kwargs)
            self._connections[alias] = conn
            return conn

    async def run(
        self,
        alias: str,
        server: ServerConfig,
        command: str,
        timeout: int | None = None,
    ) -> CommandResult:
        """Execute a command on the target server using a pooled connection."""
        conn = await self.get_connection(alias, server)
        effective_timeout = timeout or server.timeout_seconds
        result = await asyncio.wait_for(
            conn.run(command, check=False, encoding=None),
            timeout=effective_timeout,
        )
        stdout = (result.stdout or b"").decode("utf-8", errors="replace")
        stderr = (result.stderr or b"").decode("utf-8", errors="replace")
        return CommandResult(
            exit_code=result.exit_status if result.exit_status is not None else -1,
            stdout=stdout,
            stderr=stderr,
        )

    async def sftp_list(self, alias: str, server: ServerConfig, remote_path: str) -> list[dict[str, Any]]:
        """List directory entries via SFTP."""
        conn = await self.get_connection(alias, server)
        async with conn.start_sftp_client() as sftp:
            entries = await sftp.readdir(remote_path)
            items: list[dict[str, Any]] = []
            for entry in entries:
                if entry.filename in (".", ".."):
                    continue
                attrs = entry.attrs
                items.append(
                    {
                        "name": entry.filename,
                        "size": attrs.size,
                        "type": "dir" if attrs.type == asyncssh.FILEXFER_TYPE_DIRECTORY else "file",
                        "permissions": oct(attrs.permissions) if attrs.permissions is not None else None,
                    }
                )
            return items

    async def sftp_read(
        self,
        alias: str,
        server: ServerConfig,
        remote_path: str,
        max_bytes: int = 65536,
    ) -> str:
        """Read up to max_bytes of a UTF-8 text file via SFTP."""
        conn = await self.get_connection(alias, server)
        async with conn.start_sftp_client() as sftp:
            async with sftp.open(remote_path, "rb") as f:
                data = await f.read(max_bytes + 1)
            truncated = len(data) > max_bytes
            text = data[:max_bytes].decode("utf-8", errors="replace")
            if truncated:
                text += f"\n\n[Truncated at {max_bytes} bytes]"
            return text

    async def sftp_write(
        self,
        alias: str,
        server: ServerConfig,
        remote_path: str,
        content: str,
    ) -> int:
        """Write UTF-8 text content to a remote file via SFTP. Returns bytes written."""
        conn = await self.get_connection(alias, server)
        payload = content.encode("utf-8")
        async with conn.start_sftp_client() as sftp:
            async with sftp.open(remote_path, "wb") as f:
                await f.write(payload)
        return len(payload)

    async def close_all(self) -> None:
        """Close all open SSH connections."""
        for conn in self._connections.values():
            if not conn.is_closed():
                conn.close()
                await conn.wait_closed()
        self._connections.clear()
