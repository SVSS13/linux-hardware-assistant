"""Static, read-only command and file-read registries.

No command string or free-text shell argument is ever constructed here.
Every command is a static argv tuple executed with shell=False.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from types import MappingProxyType


@dataclass(frozen=True)
class CommandSpec:
    """Immutable specification for an allow-listed read-only command."""

    command_id: str
    argv: tuple[str, ...]
    description: str
    requires_sudo: bool = False
    binary_for_which: str | None = None

    @property
    def executable(self) -> str:
        return self.binary_for_which or self.argv[0]


# Exact set of DMI files permitted under /sys/class/dmi/id.
# Explicitly excludes product_serial, board_serial, chassis_serial, product_uuid.
ALLOWED_DMI_FILES: frozenset[str] = frozenset(
    {
        "sys_vendor",
        "product_name",
        "product_version",
        "board_vendor",
        "board_name",
        "bios_vendor",
        "bios_version",
        "bios_date",
        "chassis_type",
    }
)

# Exact static command registry.
_RAW_COMMANDS: dict[str, CommandSpec] = {
    "lscpu_json": CommandSpec(
        command_id="lscpu_json",
        argv=("lscpu", "-J"),
        description="CPU architecture, cores, threads, clocks, caches, and flags as JSON",
    ),
    "lsblk_json": CommandSpec(
        command_id="lsblk_json",
        argv=(
            "lsblk",
            "-J",
            "-b",
            "-o",
            "NAME,MODEL,SIZE,TYPE,ROTA,TRAN,MOUNTPOINTS",
        ),
        description="Block devices in bytes with explicit non-identifying columns (no SERIAL/WWN)",
    ),
    "lspci_mm_nn": CommandSpec(
        command_id="lspci_mm_nn",
        argv=("lspci", "-mm", "-nn"),
        description="Machine-readable PCI devices with numeric vendor/device IDs",
    ),
    "lspci_mm": CommandSpec(
        command_id="lspci_mm",
        argv=("lspci", "-mm"),
        description="Machine-readable PCI device names",
    ),
    "lsusb": CommandSpec(
        command_id="lsusb",
        argv=("lsusb",),
        description="USB bus and device names",
    ),
    "ip_link_json": CommandSpec(
        command_id="ip_link_json",
        argv=("ip", "-j", "link"),
        description="Network link interfaces as JSON (MACs redacted at parse time)",
    ),
    "nvidia_smi": CommandSpec(
        command_id="nvidia_smi",
        argv=(
            "nvidia-smi",
            "--query-gpu=name,memory.total,driver_version",
            "--format=csv",
        ),
        description="NVIDIA GPU name, VRAM total, and driver version",
    ),
    "systemd_detect_virt": CommandSpec(
        command_id="systemd_detect_virt",
        argv=("systemd-detect-virt",),
        description="Detect container or VM virtualization",
    ),
    "uname_info": CommandSpec(
        command_id="uname_info",
        argv=("uname", "-s", "-r", "-m"),
        description="Kernel name, release, and machine hardware architecture",
    ),
    "dmidecode_memory_sudo": CommandSpec(
        command_id="dmidecode_memory_sudo",
        argv=("sudo", "-n", "/usr/sbin/dmidecode", "-t", "memory"),
        description="Memory slot topology and board max capacity via narrow non-interactive sudo rule",
        requires_sudo=True,
        binary_for_which="dmidecode",
    ),
}

COMMAND_REGISTRY: MappingProxyType[str, CommandSpec] = MappingProxyType(_RAW_COMMANDS)

SUDO_COMMAND_IDS: frozenset[str] = frozenset(
    cid for cid, spec in COMMAND_REGISTRY.items() if spec.requires_sudo
)

# Trusted fallback paths for dmidecode across Linux distributions.
TRUSTED_DMIDECODE_PATHS: tuple[str, ...] = (
    "/usr/sbin/dmidecode",
    "/usr/bin/dmidecode",
    "/sbin/dmidecode",
)

# Regex patterns for allow-listed read-only system files.
ALLOWED_FILE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^/etc/os-release$"),
    re.compile(r"^/usr/lib/os-release$"),
    re.compile(r"^/proc/meminfo$"),
    re.compile(r"^/proc/cpuinfo$"),
    re.compile(r"^/proc/version$"),
    re.compile(
        r"^/sys/class/dmi/id/(" + "|".join(sorted(ALLOWED_DMI_FILES)) + r")$"
    ),
    re.compile(r"^/sys/block/[a-z0-9]+/queue/rotational$"),
    re.compile(r"^/sys/class/drm/card[0-9]+/device/(vendor|device|uevent)$"),
    re.compile(
        r"^/sys/class/power_supply/BAT[0-9]+/"
        r"(status|capacity|energy_full|energy_full_design|charge_full|charge_full_design|"
        r"cycle_count|voltage_now|power_now|present|manufacturer|model_name)$"
    ),
    re.compile(
        r"^/sys/class/net/[a-zA-Z0-9_.-]+/"
        r"(type|operstate|speed|carrier|uevent)$"
    ),
    re.compile(r"^/sys/class/net/[a-zA-Z0-9_.-]+/device/uevent$"),
    re.compile(
        r"^/sys/class/hwmon/hwmon[0-9]+/"
        r"(name|temp[0-9]+_(input|label|max|crit)|fan[0-9]+_(input|label))$"
    ),
)

# Exact allow-listed glob patterns callers may expand.
ALLOWED_GLOB_PATTERNS: frozenset[str] = frozenset(
    {
        "/sys/block/*/queue/rotational",
        "/sys/class/drm/card*/device/uevent",
        "/sys/class/drm/card*/device/vendor",
        "/sys/class/drm/card*/device/device",
        "/sys/class/power_supply/BAT*",
        "/sys/class/power_supply/BAT*/*",
        "/sys/class/net/*",
        "/sys/class/net/*/wireless",
        "/sys/class/hwmon/hwmon*",
        "/sys/class/hwmon/hwmon*/*",
    }
)

# Safe sanitized environment for subprocess execution.
SANITIZED_ENV: MappingProxyType[str, str] = MappingProxyType(
    {
        "LC_ALL": "C",
        "LANG": "C",
        "PATH": "/usr/sbin:/usr/bin:/sbin:/bin",
    }
)
