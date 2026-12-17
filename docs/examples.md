# Usage Examples

Practical examples showing how to interact with **MCP-ServerControl** from an AI client (Antigravity, Claude Desktop, Cursor) and what the underlying MCP tool calls and responses look like.

---

## 1. Natural-Language Prompts

You don't need to invoke tools manually—your AI assistant maps natural requests to the right MCP tools:

- *"Are all my servers online?"* → `list_servers` + `check_connection`
- *"Check CPU, memory, and disk usage on `prod-linux-01`."* → `get_server_health`
- *"Is `nginx` running on `prod-linux-01`? Restart it if needed."* → `check_service` → `manage_service` (asks for confirmation first)
- *"Show me the last 200 lines of `/var/log/nginx/error.log` on `prod-linux-01`."* → `read_remote_log`
- *"List files in `C:\inetpub\logs` on `win-app-01`."* → `sftp_list_dir`
- *"Read `/etc/nginx/sites-available/default` from `prod-linux-01`."* → `sftp_read_file`

---

## 2. Inventory & Connectivity

### `list_servers`

Lists configured server aliases without exposing `key_path` or `known_hosts`.

**Response:**

```json
{
  "prod-linux-01": {
    "os": "linux",
    "shell": "bash",
    "host": "192.168.1.10",
    "port": 22,
    "username": "deploy",
    "read_only": false,
    "tags": ["linux", "web"]
  },
  "win-app-01": {
    "os": "windows",
    "shell": "powershell",
    "host": "192.168.1.20",
    "port": 22,
    "username": "Administrator",
    "read_only": false,
    "tags": ["windows", "bitvise-server"]
  }
}
```

### `check_connection`

**Arguments:**

```json
{ "server": "prod-linux-01" }
```

**Response:**

```json
{
  "server": "prod-linux-01",
  "os": "linux",
  "connected": true,
  "exit_code": 0,
  "stdout": "MCP_OK",
  "stderr": ""
}
```

---

## 3. Server Health Metrics

### `get_server_health`

**Arguments:**

```json
{ "server": "prod-linux-01" }
```

**Response:**

```json
{
  "server": "prod-linux-01",
  "metrics": {
    "hostname": "prod-linux-01",
    "os": "Ubuntu 24.04.5 LTS",
    "cpu_cores": 4,
    "load_avg": "0.12 0.08 0.05",
    "mem_total_mb": 7962.4,
    "mem_available_mb": 5410.1,
    "uptime_seconds": 432190,
    "root_disk": {
      "mount": "/",
      "total_gb": 80,
      "free_gb": 52
    }
  }
}
```

---

## 4. Service Monitoring & Management

### `check_service` (Read-Only)

**Linux (`systemd`):**

```json
{ "server": "prod-linux-01", "service_name": "nginx" }
```

**Windows (PowerShell `Get-Service`):**

```json
{ "server": "win-app-01", "service_name": "W3SVC" }
```

### `manage_service` (Confirmation Handshake)

`start` runs immediately (unless the server is `read_only: true`). `stop` and `restart` require `confirm=True`.

**Step 1 — Initial call without `confirm`:**

```json
{ "server": "prod-linux-01", "service_name": "nginx", "action": "restart" }
```

**Response:**

```json
{
  "status": "CONFIRMATION_REQUIRED",
  "action": "manage_service",
  "server": "prod-linux-01",
  "details": "restart service 'nginx'",
  "reasons": [
    "Service 'restart' causes downtime or interrupts running workloads."
  ],
  "instruction": "This operation is classified as critical. Present the target server, exact action/command, and risk reasons to the user and ask for explicit confirmation before calling this tool again with confirm=True."
}
```

**Step 2 — After explicit user confirmation:**

```json
{
  "server": "prod-linux-01",
  "service_name": "nginx",
  "action": "restart",
  "confirm": true
}
```

---

## 5. Log Tailing

### `read_remote_log`

Supports `lines` between `1` and `2000` (default `100`).

```json
{
  "server": "prod-linux-01",
  "path": "/var/log/nginx/error.log",
  "lines": 50
}
```

---

## 6. SFTP File Operations

### `sftp_list_dir`

```json
{ "server": "prod-linux-01", "remote_path": "/etc/nginx/sites-enabled" }
```

### `sftp_read_file`

Reads UTF-8 text files up to `max_bytes` (`1` to `1048576`, default `65536`).

```json
{
  "server": "prod-linux-01",
  "remote_path": "/etc/nginx/sites-enabled/default",
  "max_bytes": 65536
}
```

### `sftp_write_file`

Always requires `confirm=True` (and is blocked if `read_only: true`).

```json
{
  "server": "prod-linux-01",
  "remote_path": "/tmp/healthcheck.txt",
  "content": "ok\n",
  "confirm": true
}
```

---

## 7. Shell Command Execution & Safety Guardrails

### `execute_command`

**Read-only command (executes immediately):**

```json
{
  "server": "prod-linux-01",
  "command": "df -h && free -m",
  "timeout_seconds": 15
}
```

**Read-only server lock (`read_only: true`):**

Any mutating command, service change, or SFTP write against a `read_only: true` server returns:

```json
{
  "status": "BLOCKED",
  "server": "prod-linux-01",
  "reason": "Server is configured with read_only=true."
}
```
