"""Safety classification and confirmation guardrails for remote operations."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel

from .config import ServerConfig


class SafetyAssessment(BaseModel):
    """Result of evaluating a command or action against safety rules."""

    level: Literal["safe", "critical", "blocked"]
    reasons: list[str]


_CRITICAL_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\brm\s+[^\n]*(-[rRfF]+|--recursive|--force)", re.IGNORECASE), "Recursive or forced file deletion (rm)"),
    (re.compile(r"\b(mkfs|fdisk|parted|wipefs|dd\s+if=)\b", re.IGNORECASE), "Disk or filesystem modification"),
    (re.compile(r"\b(shred|srm)\b", re.IGNORECASE), "Secure file destruction"),
    (re.compile(r"\bRemove-Item\b[^\n]*(-Recurse|-Force)", re.IGNORECASE), "Recursive or forced PowerShell deletion (Remove-Item)"),
    (re.compile(r"\b(Format-Volume|Clear-Disk|Initialize-Disk)\b", re.IGNORECASE), "Windows disk/volume formatting"),
    (re.compile(r"\b(del|erase)\s+[^\n]*/[sqf]", re.IGNORECASE), "Forced/quiet Windows file deletion"),
    (re.compile(r"\b(rmdir|rd)\s+[^\n]*/s", re.IGNORECASE), "Recursive Windows directory removal"),
    (re.compile(r"\b(shutdown|reboot|poweroff|halt)\b", re.IGNORECASE), "System power state change (shutdown/reboot)"),
    (re.compile(r"\b(Restart-Computer|Stop-Computer)\b", re.IGNORECASE), "Windows power state change"),
    (re.compile(r"\bsystemctl\s+(stop|disable|mask|restart|reload)\b", re.IGNORECASE), "Systemd service state modification"),
    (re.compile(r"\bservice\s+\S+\s+(stop|restart|reload)\b", re.IGNORECASE), "Service state modification"),
    (re.compile(r"\b(Stop-Service|Restart-Service|Set-Service)\b", re.IGNORECASE), "Windows service state modification"),
    (re.compile(r"\bsc(?:\.exe)?\s+(stop|delete|config)\b", re.IGNORECASE), "Windows SC service modification"),
    (re.compile(r"\b(kill\s+-9|pkill|killall|Stop-Process|taskkill)\b", re.IGNORECASE), "Process termination"),
    (re.compile(r"\b(iptables\s+-F|ufw\s+(disable|reset)|netsh\s+advfirewall\s+set)\b", re.IGNORECASE), "Firewall rule modification"),
    (re.compile(r"\b(DROP\s+(DATABASE|TABLE|SCHEMA)|TRUNCATE\s+TABLE)\b", re.IGNORECASE), "Destructive SQL statement"),
    (re.compile(r"\bdocker\s+(rm|rmi|system\s+prune|volume\s+rm|compose\s+down)\b", re.IGNORECASE), "Docker container/volume removal"),
    (re.compile(r"\b(apt|apt-get|yum|dnf|pacman|choco|winget)\s+(remove|purge|uninstall)\b", re.IGNORECASE), "Package removal"),
    (re.compile(r"\b(chmod\s+(-R\s+)?777|chown\s+-R)\b", re.IGNORECASE), "Broad permission/ownership change"),
    (re.compile(r"\b(userdel|usermod|passwd|visudo|Remove-LocalUser|Add-LocalGroupMember)\b", re.IGNORECASE), "User or privilege modification"),
]


def assess_command(command: str, server: ServerConfig) -> SafetyAssessment:
    """Evaluate whether a command is safe, critical (needs confirmation), or blocked."""
    if server.read_only:
        return SafetyAssessment(
            level="blocked",
            reasons=["Server is configured with read_only=true; arbitrary command execution is disabled."],
        )

    matched = [reason for pattern, reason in _CRITICAL_PATTERNS if pattern.search(command)]
    if matched:
        return SafetyAssessment(level="critical", reasons=matched)

    return SafetyAssessment(level="safe", reasons=[])
