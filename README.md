<div align="center">

# 🖥️ MCP-ServerControl

**Control, monitor, and manage Windows & Linux servers from any AI client over native SSH & SFTP.**

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)](pyproject.toml)
[![MCP](https://img.shields.io/badge/MCP-1.25.0-000000?style=flat-square)](https://modelcontextprotocol.io/)
[![asyncssh](https://img.shields.io/badge/SSH%2FSFTP-asyncssh-2E8B57?style=flat-square)](https://asyncssh.readthedocs.io/)
[![OS](https://img.shields.io/badge/Targets-Linux%20%7C%20Windows-0078D6?style=flat-square)](#features)

[Features](#features) • [Architecture](#architecture) • [Tools](#available-tools) • [Quick Start](#quick-start) • [Safety Model](#safety-model) • [Examples](docs/examples.md)

</div>

---

## ✨ Features

- **Cross-OS Native Control** — Unified MCP tools for **Linux** (`OpenSSH`, `bash`, `systemd`) and **Windows** (`Bitvise SSH Server` / `OpenSSH`, `PowerShell`).
- **Persistent SSH Pool** — Reuses `asyncssh` connections per server alias for fast, low-overhead execution.
- **PowerShell-Safe Wrapper** — Automatically encodes Windows commands with UTF-8 + `-EncodedCommand`, eliminating quoting and character-encoding bugs.
- **Native SFTP** — List directories, read UTF-8 files, and write configs directly over SFTP.
- **Hybrid Safety Guardrails** — Read-only queries run immediately; destructive commands, service stops/restarts, and file writes require explicit `confirm=True` after human approval.
- **Per-Server `read_only` Lock** — Enforce strict read-only access on sensitive production hosts right in `servers.json`.

---

## 🏗️ Architecture

```mermaid
flowchart LR
    Client["AI Client<br/>(Antigravity / Claude / Cursor)"] -->|stdio MCP| Server["FastMCP Server<br/>(server.py)"]
    Server --> Safety["Safety Guardrail<br/>(safety.py)"]
    Safety -->|read-only / confirmed| Pool["SSHPoolManager<br/>(asyncssh)"]
    Safety -.->|missing confirm=True| Confirm["CONFIRMATION_REQUIRED"]
    Safety -.->|read_only=true| Blocked["BLOCKED"]
    Pool -->|SSH / SFTP| Linux["Linux Hosts<br/>bash + systemd"]
    Pool -->|SSH / SFTP| Win["Windows Hosts<br/>PowerShell -EncodedCommand"]
```

---

## 🧰 Available Tools

| Tool | Purpose | Safety |
| :--- | :--- | :--- |
| `list_servers` | List configured servers without exposing secrets | `Read-only` |
| `check_connection` | Verify SSH connectivity & shell responsiveness (`MCP_OK`) | `Read-only` |
| `get_server_health` | Collect CPU cores, load/CPU, RAM, disk, and uptime (JSON) | `Read-only` |
| `check_service` | Query status of a Linux `systemd` unit or Windows service | `Read-only` |
| `read_remote_log` | Tail the last *N* lines (`1–2000`) of a remote log file | `Read-only` |
| `sftp_list_dir` | List files and directories via SFTP | `Read-only` |
| `sftp_read_file` | Read UTF-8 text files via SFTP (up to 1 MB) | `Read-only` |
| `manage_service` | `start`, `stop`, or `restart` a service | `confirm=True` for `stop`/`restart` |
| `sftp_write_file` | Create or overwrite a remote file via SFTP | `confirm=True` |
| `execute_command` | Run shell commands (`bash` / `powershell`) | `confirm=True` for critical patterns |

---

## 🚀 Quick Start

### 1. Install

```bash
git clone https://github.com/dougrn/MCP-ServerControl.git
cd MCP-ServerControl
uv sync
```

### 2. Configure Inventory

Copy the template and add your servers:

```bash
cp servers.example.json servers.json
```

<details>
<summary><strong>View example <code>servers.json</code> configuration</strong></summary>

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

> [!TIP]
> **Using Bitvise SSH Server on Windows?** Export your private key in **OpenSSH format** from Bitvise *Client Key Manager* and ensure PowerShell is allowed as the target shell.

</details>

### 3. Connect Your MCP Client

Add `servercontrol` to your MCP client config (Antigravity, Claude Desktop, or Cursor):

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

## 🛡️ Safety Model

> [!IMPORTANT]
> **Human-in-the-loop by default.** Critical operations (`stop`/`restart` services, `sftp_write_file`, and destructive shell patterns like `rm -rf`, `shutdown`, `Format-Volume`, or `DROP TABLE`) never run on the first call. The server returns `CONFIRMATION_REQUIRED` with the exact command and risk reasons, waiting for `confirm=True`.

- **`servers.json` stays local:** Ignored by `.gitignore` alongside `*.pem`, `*.key`, `*.ppk`, and `.env`.
- **`known_hosts` verification:** Protects SSH connections against MITM attacks.
- **`read_only: true`:** Hard-blocks any mutating action on protected hosts (`BLOCKED`).

---

## 📚 Documentation

- **[Usage Examples](docs/examples.md)** — Natural-language prompts, JSON tool payloads, and confirmation flows.
- **[Architecture Spec](spec/architecture.md)** — Internal design, SSH pool lifecycle, and adapter details.
- **[Changelog](CHANGELOG.md)** — Release history.
