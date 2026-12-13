"""Parser unit tests (including malformed inputs) and scenario-matrix tool tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hwassistant.parsers.battery import parse_battery_fields
from hwassistant.parsers.cpu import parse_lscpu_json, parse_proc_cpuinfo
from hwassistant.parsers.devices import parse_lspci_mm, parse_lsusb
from hwassistant.parsers.dmi import parse_dmi_fields
from hwassistant.parsers.gpu import parse_lspci_gpus, parse_nvidia_smi_csv
from hwassistant.parsers.memory import parse_dmidecode_memory, parse_proc_meminfo
from hwassistant.parsers.network import parse_ip_link_json
from hwassistant.parsers.os_release import parse_os_release, parse_uname
from hwassistant.parsers.sensors import parse_hwmon_device
from hwassistant.parsers.storage import parse_lsblk_json
from hwassistant.safety.runner import FixtureRunner
from hwassistant.tools import build_default_registry

FIXTURES_ROOT = Path(__file__).resolve().parent / "fixtures"

EXPECTED_SCENARIOS = [
    "laptop_2slots_1populated",
    "desktop_4slots",
    "vm_no_dmi",
    "arm_sbc",
    "nvme_plus_sata",
    "no_battery",
    "nvidia_hybrid_gpu",
    "missing_lscpu",
    "permission_denied_dmidecode",
    "malicious_device_name",
    "non_english_locale_output",
]


# ---------------------------------------------------------------------------
# Malformed-input parser tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("bad", ["", "   \n", "{broken json", '{"lscpu": "not-a-list"}', "{}"])
def test_lscpu_parser_handles_malformed_input(bad: str) -> None:
    assert parse_lscpu_json(bad) == {}


@pytest.mark.parametrize("bad", ["", "   ", "no colons here\njust junk"])
def test_cpuinfo_parser_handles_malformed_input(bad: str) -> None:
    assert parse_proc_cpuinfo(bad) == {}


@pytest.mark.parametrize("bad", ["", "   ", "MemTotal: notanumber kB", "RandomKey: 123 kB"])
def test_meminfo_parser_handles_malformed_input(bad: str) -> None:
    assert parse_proc_meminfo(bad) == {}


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "# dmidecode 3.5\n# No SMBIOS entry point\n",
        "Handle 0x0010, DMI type 16, 23 bytes\n\tMaximum Capacity: garbage\n",
    ],
)
def test_dmidecode_parser_handles_malformed_or_empty_input(bad: str) -> None:
    parsed = parse_dmidecode_memory(bad)
    if bad.startswith("Handle"):
        assert parsed["board_max_capacity_gb"] is None
    else:
        assert parsed == {}


def test_dmidecode_parser_drops_serial_asset_and_part_numbers_at_parse_time() -> None:
    sample = """
Handle 0x0010, DMI type 16, 23 bytes
Physical Memory Array
\tMaximum Capacity: 64 GB
\tNumber Of Devices: 2

Handle 0x0011, DMI type 17, 92 bytes
Memory Device
\tSize: 16 GB
\tLocator: DIMM_A
\tType: DDR4
\tSpeed: 3200 MT/s
\tManufacturer: SampleVendor
\tSerial Number: SENSITIVE-SERIAL-998877
\tAsset Tag: CORP-ASSET-5544
\tPart Number: SECRET-PART-1234
"""
    parsed = parse_dmidecode_memory(sample)
    serialized = json.dumps(parsed)
    assert "SENSITIVE-SERIAL-998877" not in serialized
    assert "CORP-ASSET-5544" not in serialized
    assert "SECRET-PART-1234" not in serialized
    assert parsed["total_slots"] == 2
    assert parsed["populated_slots"] == 1
    assert parsed["empty_slots"] == 1
    assert parsed["board_max_confidence"] == "low"


@pytest.mark.parametrize("bad", ["", "not json", '{"blockdevices": null}', '{"wrong": []}'])
def test_lsblk_parser_handles_malformed_input(bad: str) -> None:
    assert parse_lsblk_json(bad) == {}


@pytest.mark.parametrize("bad", ["", "unclosed \"quote line", "too short"])
def test_lspci_and_lsusb_handle_malformed_input(bad: str) -> None:
    assert parse_lspci_gpus(bad) == []
    assert parse_lspci_mm(bad) == []
    assert parse_lsusb(bad) == []


@pytest.mark.parametrize("bad", ["", "name, memory.total [MiB], driver_version\n", "only_one_col"])
def test_nvidia_smi_parser_handles_malformed_input(bad: str) -> None:
    assert parse_nvidia_smi_csv(bad) == []


def test_ip_link_parser_drops_mac_addresses_at_parse_time() -> None:
    raw = json.dumps(
        [
            {
                "ifname": "wlan0",
                "link_type": "ether",
                "operstate": "UP",
                "mtu": 1500,
                "address": "aa:bb:cc:dd:ee:ff",
                "broadcast": "ff:ff:ff:ff:ff:ff",
                "permaddr": "11:22:33:44:55:66",
            }
        ]
    )
    parsed = parse_ip_link_json(raw, wireless_ifaces={"wlan0"})
    serialized = json.dumps(parsed).lower()
    assert "aa:bb:cc:dd:ee:ff" not in serialized
    assert "11:22:33:44:55:66" not in serialized
    assert parsed[0]["kind"] == "wireless"
    assert parsed[0]["mac_redacted"] is True


def test_ip_link_parser_handles_malformed_input() -> None:
    assert parse_ip_link_json("") == []
    assert parse_ip_link_json("{bad") == []
    assert parse_ip_link_json('{"not": "a list"}') == []


def test_battery_dmi_sensors_os_release_malformed_inputs() -> None:
    bat = parse_battery_fields("BAT0", {"capacity": "bad", "cycle_count": "-1", "energy_full_design": "0"})
    assert bat["capacity_percent"] is None
    assert bat["cycle_count"] is None
    assert bat["health_percent"] is None

    dmi = parse_dmi_fields({"board_name": "To Be Filled By O.E.M.", "chassis_type": "99"})
    assert "board_name" not in dmi
    assert dmi["chassis_type"] == "Type 99"

    hwmon = parse_hwmon_device("hwmon0", {"name": "chip", "temp1_input": "not_int", "fan1_input": "bad"})
    assert hwmon["temperatures"] == []
    assert hwmon["fans"] == []

    assert parse_os_release("  # comment\nno_equals\n") == {
        "name": None,
        "pretty_name": None,
        "id": None,
        "version_id": None,
        "version": None,
    }
    assert parse_uname("only_two tokens")["architecture"] is None


# ---------------------------------------------------------------------------
# Scenario matrix tests across all 11 fixtures and all 10 tools
# ---------------------------------------------------------------------------


def test_all_11_expected_scenarios_exist() -> None:
    present = sorted(p.name for p in FIXTURES_ROOT.iterdir() if p.is_dir())
    for name in EXPECTED_SCENARIOS:
        assert name in present, f"Missing scenario fixture: {name}"


@pytest.mark.parametrize("scenario", EXPECTED_SCENARIOS)
def test_every_tool_returns_valid_envelope_in_every_scenario(scenario: str) -> None:
    runner = FixtureRunner(FIXTURES_ROOT / scenario)
    registry = build_default_registry(blocked_log=runner.blocked_log)
    assert len(registry.names()) == 10

    for tool_name in registry.names():
        env = registry.dispatch(tool_name, {}, runner)
        assert env.tool == tool_name
        assert env.status in {"ok", "partial", "missing_tool", "permission_denied", "unsupported", "error"}
        assert env.confidence in {"high", "medium", "low"}
        # Ensure zero MAC addresses or fixture serials leak into any tool envelope
        serialized = env.model_dump_json()
        assert "FAKE-SN-" not in serialized
        assert "FAKE-ASSET-" not in serialized
        assert "FAKE-PART-" not in serialized
        assert "02:00:00:00:00:" not in serialized


def test_laptop_2slots_1populated_scenario_details() -> None:
    runner = FixtureRunner(FIXTURES_ROOT / "laptop_2slots_1populated")
    registry = build_default_registry()

    mem = registry.dispatch("get_memory", {}, runner)
    assert mem.status == "ok"
    assert mem.data["dmi_memory"]["total_slots"] == 2
    assert mem.data["dmi_memory"]["populated_slots"] == 1
    assert mem.data["dmi_memory"]["empty_slots"] == 1
    assert mem.data["dmi_memory"]["installed_gb"] == 16.0
    assert mem.data["dmi_memory"]["board_max_capacity_gb"] == 64.0
    assert mem.data["dmi_memory"]["board_max_confidence"] == "low"

    storage = registry.dispatch("get_storage", {}, runner)
    assert storage.status == "ok"
    assert storage.data["has_nvme"] is True
    assert storage.data["disks"][0]["media_type"] == "NVMe SSD"

    bat = registry.dispatch("get_battery", {}, runner)
    assert bat.status == "ok"
    assert bat.data["batteries"][0]["capacity_percent"] == 78
    assert bat.data["batteries"][0]["health_percent"] == 90.0

    sensors = registry.dispatch("get_sensors", {}, runner)
    assert sensors.status == "ok"
    assert sensors.data["temperature_count"] == 1
    assert sensors.data["fan_count"] == 1


def test_nvidia_hybrid_gpu_reports_both_gpus() -> None:
    runner = FixtureRunner(FIXTURES_ROOT / "nvidia_hybrid_gpu")
    registry = build_default_registry()

    gpu = registry.dispatch("get_gpu", {}, runner)
    assert gpu.status == "ok"
    assert gpu.data["gpu_count"] == 2
    assert gpu.data["is_hybrid"] is True
    vendors = [g["vendor"] for g in gpu.data["gpus"]]
    assert any("Intel" in v for v in vendors)
    assert any("NVIDIA" in v for v in vendors)
    nv_gpu = next(g for g in gpu.data["gpus"] if "NVIDIA" in g["vendor"])
    assert nv_gpu["vram_mib"] == 4096
    assert nv_gpu["driver_version"] == "550.163.01"


def test_nvme_plus_sata_classifies_all_three_media_types() -> None:
    runner = FixtureRunner(FIXTURES_ROOT / "nvme_plus_sata")
    registry = build_default_registry()

    storage = registry.dispatch("get_storage", {}, runner)
    assert storage.status == "ok"
    by_name = {d["name"]: d["media_type"] for d in storage.data["disks"]}
    assert by_name == {
        "nvme0n1": "NVMe SSD",
        "sda": "SATA SSD",
        "sdb": "HDD",
    }


def test_missing_lscpu_falls_back_to_proc_cpuinfo() -> None:
    runner = FixtureRunner(FIXTURES_ROOT / "missing_lscpu")
    registry = build_default_registry()

    cpu = registry.dispatch("get_cpu", {}, runner)
    assert cpu.status == "partial"
    assert "tool_missing" in cpu.unknown_reasons
    assert "/proc/cpuinfo" in cpu.sources
    assert cpu.data["physical_cores"] == 4
    assert cpu.data["logical_threads"] == 8
    assert "i5-1135G7" in cpu.data["model_name"]


def test_permission_denied_dmidecode_returns_partial_without_inventing_slots() -> None:
    runner = FixtureRunner(FIXTURES_ROOT / "permission_denied_dmidecode")
    registry = build_default_registry()

    mem = registry.dispatch("get_memory", {}, runner)
    assert mem.status == "partial"
    assert "permission_denied" in mem.unknown_reasons
    assert "meminfo" in mem.data
    assert "dmi_memory" not in mem.data
    assert any("visudo" in n for n in mem.notes)


def test_dmidecode_snapshot_file_path_with_get_memory(tmp_path: Path) -> None:
    snap = tmp_path / "snap.txt"
    snap.write_text(
        (FIXTURES_ROOT / "laptop_2slots_1populated" / "commands" / "dmidecode_memory_sudo.stdout").read_text(
            encoding="utf-8"
        ),
        encoding="utf-8",
    )
    runner = FixtureRunner(
        FIXTURES_ROOT / "permission_denied_dmidecode",
        dmidecode_snapshot_path=snap,
    )
    registry = build_default_registry()

    mem = registry.dispatch("get_memory", {}, runner)
    assert mem.status == "ok"
    assert mem.data["dmi_source"] == "snapshot"
    assert mem.data["snapshot_age_seconds"] >= 0
    assert mem.data["dmi_memory"]["total_slots"] == 2
    assert "FAKE-SN-" not in mem.model_dump_json()


def test_vm_arm_no_battery_and_non_english_locale() -> None:
    registry = build_default_registry()

    vm = FixtureRunner(FIXTURES_ROOT / "vm_no_dmi")
    assert registry.dispatch("get_system_overview", {}, vm).data["is_vm"] is True
    assert registry.dispatch("get_board", {}, vm).status == "unsupported"
    assert registry.dispatch("get_battery", {}, vm).status == "unsupported"
    assert registry.dispatch("get_sensors", {}, vm).status == "unsupported"

    arm = FixtureRunner(FIXTURES_ROOT / "arm_sbc")
    arm_cpu = registry.dispatch("get_cpu", {}, arm)
    assert arm_cpu.data["architecture"] == "aarch64"
    assert arm_cpu.data["features"]["neon"] is True
    assert registry.dispatch("get_storage", {}, arm).data["disks"][0]["media_type"] == "eMMC/SD"
    assert registry.dispatch("get_gpu", {}, arm).status == "ok"

    no_bat = FixtureRunner(FIXTURES_ROOT / "no_battery")
    bat_env = registry.dispatch("get_battery", {}, no_bat)
    assert bat_env.status == "unsupported"
    assert "unsupported_hardware" in bat_env.unknown_reasons

    de = FixtureRunner(FIXTURES_ROOT / "non_english_locale_output")
    de_cpu = registry.dispatch("get_cpu", {}, de)
    assert de_cpu.status == "ok"
    assert de_cpu.data["model_name"] == "AMD Ryzen 5 7640U"
    assert de_cpu.data["physical_cores"] == 6
    assert de_cpu.data["logical_threads"] == 12
    assert de_cpu.data["max_mhz"] == 4900.0
