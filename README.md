# MCP-ServerControl

> **Control, monitor, and manage Windows and Linux servers from any MCP-compatible AI client over native SSH & SFTP.**

`MCP-ServerControl` is a Python [Model Context Protocol (MCP)](https://modelcontextprotocol.io/) server built on `asyncssh` and `FastMCP`. It provides a unified, cross-OS toolset for **Linux** (OpenSSH) and **Windows** (Bitvise SSH Server or Windows OpenSSH), backed by persistent SSH connection pooling and a hybrid safety guardrail that prevents destructive actions without explicit human confirmation.

---

## Features

- **Persistent SSH Connection Pool** — Reuses `asyncssh` sessions per server alias for low-latency operations.
- **Cross-OS Abstraction (Linux & Windows)** — Uniform tools for health metrics, service management (`systemd` on Linux, PowerShell `*-Service` on Windows), log tailing, and shell execution.
- **PowerShell-Safe Execution** — Automatically wraps Windows PowerShell commands with UTF-8 encoding and `-EncodedCommand` to avoid quoting and encoding issues.
- **Native SFTP File Operations** — List directories, read files, and write/create remote files without shell escaping hacks.
- **Hybrid Safety Guardrails** —
  - Read-only commands execute immediately.
  - Critical operations (stopping/restarting services, SFTP writes, destructive shell patterns like `rm -rf`, `shutdown`, `Format-Volume`, `DROP TABLE`, etc.) return `CONFIRMATION_REQUIRED` with risk reasons until re-invoked with `confirm=True`.
  - Per-server `read_only: true` lock in `servers.json` blocks all mutating operations at the inventory level.
- **Secret-Safe Inventory** — `list_servers` exposes metadata (`os`, `shell`, `host`, `port`, `username`, `tags`) without leaking key paths or credentials.

---

## Available Tools

| Tool | Description | Safety |
| :--- | :--- | :--- |
| `list_servers` | List all configured servers from local inventory (no secrets exposed). | Read-only |
| `check_connection` | Test SSH connectivity and shell responsiveness (`MCP_OK`). | Read-only |
| `get_server_health` | Collect CPU cores, load/CPU, memory, root disk, and uptime in JSON. | Read-only |
| `check_service` | Query status of a Linux `systemd` unit or Windows service. | Read-only |
| `manage_service` | `start`, `stop`, or `restart` a service on Linux or Windows. | Requires `confirm=True` for `stop` / `restart` |
| `read_remote_log` | Tail the last *N* lines of a remote log file. | Read-only |
| `sftp_list_dir` | List files and directories at a remote path via SFTP. | Read-only |
| `sftp_read_file` | Read the contents of a remote file via SFTP. | Read-only |
| `sftp_write_file` | Write or overwrite a remote file via SFTP. | Requires `confirm=True` |
| `execute_command` | Run an arbitrary shell command (`bash` or `powershell`). | Requires `confirm=True` for critical patterns |

---

## Requirements

- **Python** `>= 3.10`
- **[uv](https://docs.astral.sh/uv/)** (recommended) or `pip`
- SSH key-based access (OpenSSH format) to your target servers and a populated `known_hosts` file

---

## Installation

```bash
git clone https://github.com/<your-username>/MCP-ServerControl.git
cd MCP-ServerControl
uv sync
```

---

## Configuration

1. Copy the example inventory file:

   ```bash
   cp servers.example.json servers.json
   ```
   *(On Windows PowerShell: `Copy-Item servers.example.json servers.json`)*

2. Edit `servers.json` with your servers:

   ```json
   {
     "servers": {
       "prod-linux-01": {
         "os": "linux",
         "shell": "bash",
         "host": "192.168.1.10",
         "port": 22,
         "username": "deploy",
         "key_path": "~/.ssh/id_ed25519",
         "known_hosts": "~/.ssh/known_hosts",
         "read_only": false,
         "tags": ["linux", "web"]
       },
       "win-app-01": {
         "os": "windows",
         "shell": "powershell",
         "host": "192.168.1.20",
         "port": 22,
         "username": "Administrator",
         "key_path": "~/.ssh/id_ed25519_win",
         "known_hosts": "~/.ssh/known_hosts",
         "read_only": false,
         "tags": ["windows", "bitvise-server"]
       }
     }
   }
   ```

   > **Tip for Bitvise SSH Server on Windows:** Export your private key in OpenSSH format from the Bitvise *Client Key Manager*, and configure the server's default shell or allow PowerShell execution.

3. *(Optional)* Set the `MCP_SERVERS_FILE` environment variable to point to an absolute path for `servers.json`.

---

## MCP Client Setup

Add `servercontrol` to your MCP client configuration (e.g. **Antigravity**, **Claude Desktop**, or **Cursor**):

```json
{
  "mcpServers": {
    "servercontrol": {
      "command": "uv",
      "args": [
        "--directory",
        "/absolute/path/to/MCP-ServerControl",
        "run",
        "mcp-servercontrol"
      ],
      "env": {
        "MCP_SERVERS_FILE": "/absolute/path/to/MCP-ServerControl/servers.json"
      }
    }
  }
}
```

---

## Documentation & Examples

- **[Usage Examples](docs/examples.md)** — Natural-language prompts, tool payloads, confirmation handshakes, and SFTP/health/log examples.
- **[Architecture Specification](spec/architecture.md)** — Design details, SSH pool lifecycle, OS adapters, and safety model.

---

## Project Structure

```text
MCP-ServerControl/
├── docs/
│   └── examples.md    # Practical tool & prompt examples
├── src/mcp_servercontrol/
│   ├── server.py      # FastMCP server & tool definitions
│   ├── ssh_pool.py    # Persistent asyncssh connection pool
│   ├── adapters.py    # Linux (bash/systemd) & Windows (PowerShell) command builders
│   ├── safety.py      # Critical command classifier & confirmation guardrails
│   └── config.py      # Pydantic inventory loader & validation
├── spec/
│   └── architecture.md
├── servers.example.json
├── pyproject.toml
├── CHANGELOG.md
└── README.md
```

---

## Security Notes

- **Never commit `servers.json` or private keys.** Both `servers.json` and `*.pem` / `*.key` / `*.ppk` / `.env` are excluded in `.gitignore`.
- **Use `known_hosts` verification** to prevent MITM attacks on SSH connections.
- **Use `read_only: true`** for production servers where only diagnostics, health checks, and log inspection should be permitted.
