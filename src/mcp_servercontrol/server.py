"""FastMCP server exposing SSH/SFTP tools for Windows and Linux servers."""

from __future__ import annotations

import json
from typing import Any, Literal

try:
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:
    from mcp.server.fastmcp import FastMCP

from .adapters import (
    build_health_command,
    build_manage_service_command,
    build_service_status_command,
    build_tail_log_command,
    wrap_command,
)
from .config import ServerConfig, load_inventory
from .safety import assess_command
from .ssh_pool import SSHPoolManager

mcp = FastMCP("mcp-servercontrol")
pool = SSHPoolManager()


def _get_server(alias: str) -> ServerConfig:
    inventory = load_inventory()
    if alias not in inventory.servers:
        available = ", ".join(sorted(inventory.servers.keys())) or "(none)"
        raise ValueError(f"Unknown server '{alias}'. Available servers: {available}")
    return inventory.servers[alias]


def _confirmation_payload(action: str, alias: str, details: str, reasons: list[str]) -> str:
    return json.dumps(
        {
            "status": "CONFIRMATION_REQUIRED",
            "action": action,
            "server": alias,
            "details": details,
            "reasons": reasons,
            "instruction": (
                "This operation is classified as critical. Present the target server, "
                "exact action/command, and risk reasons to the user and ask for explicit "
                "confirmation before calling this tool again with confirm=True."
            ),
        },
        indent=2,
        ensure_ascii=False,
    )


@mcp.tool()
async def list_servers() -> str:
    """List all servers configured in the local inventory (without exposing secrets)."""
    inventory = load_inventory()
    summary: dict[str, Any] = {}
    for alias, srv in inventory.servers.items():
        summary[alias] = {
            "os": srv.os,
            "shell": srv.shell,
            "host": srv.host,
            "port": srv.port,
            "username": srv.username,
            "read_only": srv.read_only,
            "tags": srv.tags,
        }
    return json.dumps(summary, indent=2, ensure_ascii=False)


@mcp.tool()
async def check_connection(server: str) -> str:
    """Test SSH connectivity and shell responsiveness for a configured server."""
    cfg = _get_server(server)
    cmd = wrap_command("echo MCP_OK", cfg.shell or ("powershell" if cfg.os == "windows" else "bash"))
    res = await pool.run(server, cfg, cmd)
    return json.dumps(
        {
            "server": server,
            "os": cfg.os,
            "connected": res.exit_code == 0 and "MCP_OK" in res.stdout,
            "exit_code": res.exit_code,
            "stdout": res.stdout.strip(),
            "stderr": res.stderr.strip(),
        },
        indent=2,
        ensure_ascii=False,
    )


@mcp.tool()
async def get_server_health(server: str) -> str:
    """Collect CPU, memory, disk, and uptime metrics from a Windows or Linux server (read-only)."""
    cfg = _get_server(server)
    cmd = build_health_command(cfg.os, cfg.shell or ("powershell" if cfg.os == "windows" else "bash"))
    res = await pool.run(server, cfg, cmd)
    if res.exit_code != 0:
        return json.dumps(
            {"server": server, "error": res.stderr.strip() or res.stdout.strip(), "exit_code": res.exit_code},
            indent=2,
            ensure_ascii=False,
        )
    try:
        parsed = json.loads(res.stdout.strip())
        return json.dumps({"server": server, "metrics": parsed}, indent=2, ensure_ascii=False)
    except json.JSONDecodeError:
        return json.dumps({"server": server, "raw_output": res.stdout.strip()}, indent=2, ensure_ascii=False)


@mcp.tool()
async def check_service(server: str, service_name: str) -> str:
    """Check the current status of a Windows service or Linux systemd unit (read-only)."""
    cfg = _get_server(server)
    cmd = build_service_status_command(cfg.os, service_name)
    res = await pool.run(server, cfg, cmd)
    return json.dumps(
        {
            "server": server,
            "service": service_name,
            "exit_code": res.exit_code,
            "output": res.stdout.strip(),
            "stderr": res.stderr.strip(),
        },
        indent=2,
        ensure_ascii=False,
    )


@mcp.tool()
async def read_remote_log(server: str, path: str, lines: int = 100) -> str:
    """Read the last N lines of a remote log file (read-only)."""
    if lines < 1 or lines > 2000:
        raise ValueError("lines must be between 1 and 2000")
    cfg = _get_server(server)
    cmd = build_tail_log_command(cfg.os, path, lines)
    res = await pool.run(server, cfg, cmd)
    return json.dumps(
        {
            "server": server,
            "path": path,
            "exit_code": res.exit_code,
            "content": res.stdout,
            "stderr": res.stderr.strip(),
        },
        indent=2,
        ensure_ascii=False,
    )


@mcp.tool()
async def sftp_list_dir(server: str, remote_path: str = ".") -> str:
    """List files and directories at a remote path via SFTP (read-only)."""
    cfg = _get_server(server)
    entries = await pool.sftp_list(server, cfg, remote_path)
    return json.dumps({"server": server, "path": remote_path, "entries": entries}, indent=2, ensure_ascii=False)


@mcp.tool()
async def sftp_read_file(server: str, remote_path: str, max_bytes: int = 65536) -> str:
    """Read a UTF-8 text file from a remote server via SFTP (read-only)."""
    if max_bytes < 1 or max_bytes > 1048576:
        raise ValueError("max_bytes must be between 1 and 1048576")
    cfg = _get_server(server)
    content = await pool.sftp_read(server, cfg, remote_path, max_bytes=max_bytes)
    return content


@mcp.tool()
async def sftp_write_file(
    server: str,
    remote_path: str,
    content: str,
    confirm: bool = False,
) -> str:
    """Write UTF-8 text content to a remote file via SFTP. Requires confirm=True."""
    cfg = _get_server(server)
    if cfg.read_only:
        return json.dumps(
            {"status": "BLOCKED", "server": server, "reason": "Server is configured with read_only=true."},
            indent=2,
            ensure_ascii=False,
        )
    if not confirm:
        return _confirmation_payload(
            action="sftp_write_file",
            alias=server,
            details=f"Write {len(content.encode('utf-8'))} bytes to '{remote_path}'",
            reasons=["Overwriting or creating remote files can alter system or application state."],
        )
    written = await pool.sftp_write(server, cfg, remote_path, content)
    return json.dumps(
        {"status": "OK", "server": server, "remote_path": remote_path, "bytes_written": written},
        indent=2,
        ensure_ascii=False,
    )


@mcp.tool()
async def manage_service(
    server: str,
    service_name: str,
    action: Literal["start", "stop", "restart"],
    confirm: bool = False,
) -> str:
    """Start, stop, or restart a Windows service or Linux systemd unit. Requires confirm=True for stop/restart."""
    cfg = _get_server(server)
    if cfg.read_only:
        return json.dumps(
            {"status": "BLOCKED", "server": server, "reason": "Server is configured with read_only=true."},
            indent=2,
            ensure_ascii=False,
        )
    if action in ("stop", "restart") and not confirm:
        return _confirmation_payload(
            action="manage_service",
            alias=server,
            details=f"{action} service '{service_name}'",
            reasons=[f"Service '{action}' causes downtime or interrupts running workloads."],
        )
    cmd = build_manage_service_command(cfg.os, service_name, action)
    res = await pool.run(server, cfg, cmd)
    return json.dumps(
        {
            "server": server,
            "service": service_name,
            "action": action,
            "exit_code": res.exit_code,
            "output": res.stdout.strip(),
            "stderr": res.stderr.strip(),
        },
        indent=2,
        ensure_ascii=False,
    )


@mcp.tool()
async def execute_command(
    server: str,
    command: str,
    confirm: bool = False,
    timeout_seconds: int | None = None,
) -> str:
    """Execute a shell command on a remote server. Critical commands require confirm=True."""
    cfg = _get_server(server)
    assessment = assess_command(command, cfg)

    if assessment.level == "blocked":
        return json.dumps(
            {"status": "BLOCKED", "server": server, "reasons": assessment.reasons},
            indent=2,
            ensure_ascii=False,
        )

    if assessment.level == "critical" and not confirm:
        return _confirmation_payload(
            action="execute_command",
            alias=server,
            details=command,
            reasons=assessment.reasons,
        )

    wrapped = wrap_command(command, cfg.shell or ("powershell" if cfg.os == "windows" else "bash"))
    res = await pool.run(server, cfg, wrapped, timeout=timeout_seconds)
    return json.dumps(
        {
            "server": server,
            "exit_code": res.exit_code,
            "stdout": res.stdout,
            "stderr": res.stderr,
        },
        indent=2,
        ensure_ascii=False,
    )


def main() -> None:
    """Run the MCP server over stdio."""
    mcp.run()


if __name__ == "__main__":
    main()
