# Arquitetura — MCP-ServerControl

## Visão Geral

O `MCP-ServerControl` é um servidor MCP (`stdio`) construído com `FastMCP` (`mcp`) e `asyncssh` para operar servidores Windows (Bitvise SSH Server ou OpenSSH) e Linux (OpenSSH) sem depender de wrappers de CLI do Windows.

## Módulos

- `src/mcp_servercontrol/config.py`: Carrega e valida `servers.json` (ou `MCP_SERVERS_FILE`) via Pydantic (`ServerConfig`, `InventoryConfig`), aplicando defaults de shell (`powershell` para Windows, `bash` para Linux) e expandindo `~` em `key_path` e `known_hosts`.
- `src/mcp_servercontrol/ssh_pool.py`: Gerencia conexões `asyncssh.SSHClientConnection` persistentes por alias com `asyncio.Lock`, reconexão automática, execução com timeout e operações SFTP (`sftp_list`, `sftp_read`, `sftp_write`).
- `src/mcp_servercontrol/adapters.py`: Constrói comandos específicos por SO. No Windows/PowerShell utiliza `-EncodedCommand` (UTF-16LE Base64) com `OutputEncoding = UTF8` para evitar falhas de *quoting* e *encoding* entre shells.
- `src/mcp_servercontrol/safety.py`: Classifica comandos em `safe`, `critical` ou `blocked`. Servidores com `read_only=true` bloqueiam mutações; comandos destrutivos ou de parada de serviço exigem `confirm=True`.
- `src/mcp_servercontrol/server.py`: Registra as 10 *tools* MCP e padroniza respostas `CONFIRMATION_REQUIRED` / `BLOCKED`.
