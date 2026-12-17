"""OS-specific command builders for Linux (POSIX) and Windows (PowerShell/cmd)."""

from __future__ import annotations

import base64
import shlex
from typing import Literal


def quote_ps(value: str) -> str:
    """Quote a string safely as a PowerShell single-quoted literal."""
    return "'" + value.replace("'", "''") + "'"


def quote_posix(value: str) -> str:
    """Quote a string safely for POSIX shells."""
    return shlex.quote(value)


def encode_powershell_command(script: str) -> str:
    """Encode a PowerShell script as UTF-16LE Base64 for -EncodedCommand."""
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    return f"powershell -NoProfile -NonInteractive -EncodedCommand {encoded}"


def wrap_command(command: str, shell: Literal["bash", "sh", "powershell", "cmd"]) -> str:
    """Wrap a command for reliable remote execution in the target shell."""
    if shell == "powershell":
        # Force UTF-8 output so non-ASCII characters decode cleanly over SSH.
        script = (
            "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
            "$OutputEncoding = [System.Text.Encoding]::UTF8; "
            f"{command}"
        )
        return encode_powershell_command(script)
    return command


def build_health_command(os_type: Literal["linux", "windows"], shell: Literal["bash", "sh", "powershell", "cmd"]) -> str:
    """Return a read-only command that outputs JSON system health metrics."""
    if os_type == "windows":
        ps_script = """
$os = Get-CimInstance Win32_OperatingSystem
$cpu = (Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average
$disks = Get-CimInstance Win32_LogicalDisk -Filter "DriveType=3" | ForEach-Object {
    [PSCustomObject]@{
        drive = $_.DeviceID
        total_gb = [math]::Round($_.Size / 1GB, 2)
        free_gb = [math]::Round($_.FreeSpace / 1GB, 2)
    }
}
$uptime = [int]((Get-Date) - $os.LastBootUpTime).TotalSeconds
[PSCustomObject]@{
    hostname = $env:COMPUTERNAME
    os = $os.Caption
    cpu_load_pct = $cpu
    mem_total_mb = [math]::Round($os.TotalVisibleMemorySize / 1024, 2)
    mem_free_mb = [math]::Round($os.FreePhysicalMemory / 1024, 2)
    uptime_seconds = $uptime
    disks = @($disks)
} | ConvertTo-Json -Compress -Depth 3
""".strip()
        return encode_powershell_command(
            "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; " + ps_script
        )

    # Linux POSIX shell one-liner outputting JSON without assuming Python is installed
    return (
        "sh -c '"
        "HOST=$(hostname 2>/dev/null || echo unknown); "
        "OS=$(grep -m1 \"^PRETTY_NAME=\" /etc/os-release 2>/dev/null | cut -d= -f2- | tr -d \"\\\"\"); "
        "[ -z \"$OS\" ] && OS=$(uname -srm); "
        "LOAD=$(cut -d\" \" -f1-3 /proc/loadavg 2>/dev/null || echo \"0 0 0\"); "
        "CORES=$(nproc 2>/dev/null || grep -c ^processor /proc/cpuinfo 2>/dev/null || echo 1); "
        "MEM_TOTAL=$(awk \"/MemTotal/ {printf \\\"%.2f\\\", \\$2/1024}\" /proc/meminfo 2>/dev/null || echo 0); "
        "MEM_AVAIL=$(awk \"/MemAvailable/ {printf \\\"%.2f\\\", \\$2/1024}\" /proc/meminfo 2>/dev/null || echo 0); "
        "UPTIME=$(awk \"{printf \\\"%d\\\", \\$1}\" /proc/uptime 2>/dev/null || echo 0); "
        "DISK=$(df -BG / 2>/dev/null | awk \"NR==2 {gsub(\\\"G\\\",\\\"\\\",\\$2); gsub(\\\"G\\\",\\\"\\\",\\$4); printf \\\"{\\\\\\\"mount\\\\\\\":\\\\\\\"/\\\\\\\",\\\\\\\"total_gb\\\\\\\":%s,\\\\\\\"free_gb\\\\\\\":%s}\\\", \\$2, \\$4}\"); "
        "[ -z \"$DISK\" ] && DISK=\"{}\"; "
        "printf \"{\\\"hostname\\\":\\\"%s\\\",\\\"os\\\":\\\"%s\\\",\\\"cpu_cores\\\":%s,\\\"load_avg\\\":\\\"%s\\\",\\\"mem_total_mb\\\":%s,\\\"mem_available_mb\\\":%s,\\\"uptime_seconds\\\":%s,\\\"root_disk\\\":%s}\\n\" "
        "\"$HOST\" \"$OS\" \"$CORES\" \"$LOAD\" \"$MEM_TOTAL\" \"$MEM_AVAIL\" \"$UPTIME\" \"$DISK\""
        "'"
    )


def build_service_status_command(
    os_type: Literal["linux", "windows"],
    service_name: str,
) -> str:
    """Return a read-only command to inspect a service status."""
    if os_type == "windows":
        q = quote_ps(service_name)
        script = (
            "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
            f"Get-Service -Name {q} -ErrorAction Stop | "
            "Select-Object Name, DisplayName, @{Name='Status';Expression={$_.Status.ToString()}}, "
            "@{Name='StartType';Expression={$_.StartType.ToString()}} | ConvertTo-Json -Compress"
        )
        return encode_powershell_command(script)

    q = quote_posix(service_name)
    return f"systemctl show {q} --property=Id,ActiveState,SubState,UnitFileState,Description --no-pager"


def build_manage_service_command(
    os_type: Literal["linux", "windows"],
    service_name: str,
    action: Literal["start", "stop", "restart"],
) -> str:
    """Return a command to start, stop, or restart a service."""
    if os_type == "windows":
        verb = {"start": "Start-Service", "stop": "Stop-Service", "restart": "Restart-Service"}[action]
        q = quote_ps(service_name)
        script = (
            "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
            f"{verb} -Name {q} -ErrorAction Stop; "
            f"Get-Service -Name {q} | Select-Object Name, "
            "@{Name='Status';Expression={$_.Status.ToString()}} | ConvertTo-Json -Compress"
        )
        return encode_powershell_command(script)

    q = quote_posix(service_name)
    return f"sudo -n systemctl {action} {q} && systemctl is-active {q}"


def build_tail_log_command(
    os_type: Literal["linux", "windows"],
    path: str,
    lines: int,
) -> str:
    """Return a read-only command to tail the last N lines of a log file."""
    if os_type == "windows":
        q = quote_ps(path)
        script = (
            "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
            f"Get-Content -Path {q} -Tail {lines} -Encoding UTF8 -ErrorAction Stop"
        )
        return encode_powershell_command(script)

    q = quote_posix(path)
    return f"tail -n {lines} -- {q}"
