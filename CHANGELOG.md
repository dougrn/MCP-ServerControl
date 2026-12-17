# Changelog

## [0.1.0] - 2026-12-17
### Added
- Estrutura inicial do projeto `mcp-servercontrol` com `pyproject.toml`, `servers.example.json` e `.gitignore`.
- Pool de conexões SSH/SFTP assíncronas (`SSHPoolManager` com `asyncssh`).
- Adaptadores de comando para Windows (PowerShell `-EncodedCommand` UTF-8) e Linux (POSIX/systemd).
- Camada de segurança híbrida (`safety.py`) com bloqueio para servidores `read_only` e confirmação obrigatória (`confirm=True`) para ações críticas.
- 10 ferramentas MCP para inventário, monitoramento de saúde, serviços, logs, SFTP e execução de comandos.
- Documentação em `README.md`, `docs/examples.md` e `spec/architecture.md`.
