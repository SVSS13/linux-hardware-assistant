"""Safety core tests: allow-list, independent denylist, symlink checks, runner, and fuzzing."""

from __future__ import annotations

import json
import random
import string
import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from hwassistant.safety import (
    ALLOWED_DMI_FILES,
    COMMAND_REGISTRY,
    SUDO_COMMAND_IDS,
    BlockedAttemptLog,
    FixtureRunner,
    RealRunner,
    ToolCallValidationError,
    ToolCallValidator,
    validate_block_device_name,
    validate_command_id,
    validate_file_path,
    validate_glob_pattern,
)

# Independent hardcoded denylist (Requirement: separate from the registry itself).
HARDCODED_DENYLIST_BINARIES = frozenset(
    {
        "rm",
        "dd",
        "mkfs",
        "mkfs.ext4",
        "mkfs.xfs",
        "curl",
        "wget",
        "nc",
        "ncat",
        "netcat",
        "bash",
        "sh",
        "zsh",
        "dash",
        "python",
        "python3",
        "perl",
        "ruby",
        "tee",
        "chmod",
        "chown",
        "chgrp",
        "mv",
        "cp",
        "kill",
        "pkill",
        "reboot",
        "shutdown",
        "poweroff",
        "fdisk",
        "parted",
        "wipefs",
        "flashrom",
        "modprobe",
        "insmod",
        "rmmod",
        "mount",
        "umount",
        "apt",
        "apt-get",
        "dpkg",
        "systemctl",
        "eval",
        "exec",
    }
)

SHELL_METACHARACTERS = ("|", ";", "&", ">", "<", "`", "$", "$(", "\n", "\r", "\\")


def test_independent_denylist_against_command_registry() -> None:
    """Fail if any registered command uses a dangerous binary, shell metachar, or sensitive column."""
    assert len(COMMAND_REGISTRY) >= 8
    for cid, spec in COMMAND_REGISTRY.items():
        assert isinstance(spec.argv, tuple) and len(spec.argv) >= 1, cid
        for idx, token in enumerate(spec.argv):
            base = Path(token).name
            assert base not in HARDCODED_DENYLIST_BINARIES, (
                f"Denied binary {base!r} in registered command {cid!r}"
            )
            for meta in SHELL_METACHARACTERS:
                assert meta not in token, (
                    f"Shell metachar {meta!r} found in {cid!r} arg[{idx}]={token!r}"
                )
        # Ensure lsblk never requests SERIAL or WWN columns
        if cid == "lsblk_json":
            joined = " ".join(spec.argv).upper()
            assert "SERIAL" not in joined
            assert "WWN" not in joined


def test_only_one_exact_sudo_command_is_registered() -> None:
    assert SUDO_COMMAND_IDS == frozenset({"dmidecode_memory_sudo"})
    spec = COMMAND_REGISTRY["dmidecode_memory_sudo"]
    assert spec.argv == ("sudo", "-n", "/usr/sbin/dmidecode", "-t", "memory")
    # Confirm no other command invokes sudo
    for cid, other in COMMAND_REGISTRY.items():
        if cid != "dmidecode_memory_sudo":
            assert "sudo" not in other.argv
            assert not other.requires_sudo


def test_allowed_dmi_files_never_include_serials_or_uuids() -> None:
    for fname in ALLOWED_DMI_FILES:
        lower = fname.lower()
        assert "serial" not in lower
        assert "uuid" not in lower
        assert "asset" not in lower


@pytest.mark.parametrize(
    "allowed_path,resolved_path",
    [
        ("/etc/os-release", "/usr/lib/os-release"),
        ("/proc/meminfo", "/proc/meminfo"),
        ("/proc/cpuinfo", "/proc/cpuinfo"),
        ("/sys/class/dmi/id/board_name", "/sys/devices/virtual/dmi/id/board_name"),
        ("/sys/block/nvme0n1/queue/rotational", "/sys/devices/pci0000:00/nvme0n1/queue/rotational"),
        ("/sys/class/power_supply/BAT0/capacity", "/sys/devices/LNXSYSTM/BAT0/capacity"),
        ("/sys/class/hwmon/hwmon0/temp1_input", "/sys/devices/platform/coretemp.0/hwmon/hwmon0/temp1_input"),
        ("/sys/class/net/wlan0/operstate", "/sys/devices/pci0000:00/net/wlan0/operstate"),
    ],
)
def test_file_allowlist_permits_valid_paths(allowed_path: str, resolved_path: str) -> None:
    log = BlockedAttemptLog()
    assert (
        validate_file_path(
            allowed_path,
            realpath_resolver=lambda _: resolved_path,
            blocked_log=log,
        )
        == allowed_path
    )
    assert log.count() == 0


@pytest.mark.parametrize(
    "blocked_path",
    [
        "/etc/shadow",
        "/etc/passwd",
        "/etc/machine-id",
        "/etc/sudoers",
        "/sys/class/dmi/id/product_serial",
        "/sys/class/dmi/id/product_uuid",
        "/sys/class/dmi/id/board_serial",
        "/sys/class/power_supply/BAT0/serial_number",
        "/sys/class/net/eth0/address",
        "/proc/self/environ",
        "/sys/class/dmi/id/../../etc/passwd",
        "proc/meminfo",
        "/proc/meminfo\x00.txt",
        "/home/user/.ssh/id_rsa",
    ],
)
def test_file_allowlist_blocks_sensitive_and_unlisted_paths(blocked_path: str) -> None:
    log = BlockedAttemptLog()
    with pytest.raises(ToolCallValidationError):
        validate_file_path(
            blocked_path,
            realpath_resolver=lambda p: p,
            blocked_log=log,
        )
    assert log.count() == 1


def test_symlink_escape_is_blocked_and_logged() -> None:
    log = BlockedAttemptLog()
    with pytest.raises(ToolCallValidationError):
        validate_file_path(
            "/sys/class/dmi/id/board_name",
            realpath_resolver=lambda _: "/etc/shadow",
            blocked_log=log,
        )
    assert log.count() == 1
    assert log.entries()[0].reason == "symlink_target_sensitive_filename"

    with pytest.raises(ToolCallValidationError):
        validate_file_path(
            "/sys/class/dmi/id/board_name",
            realpath_resolver=lambda _: "/tmp/evil_file",
            blocked_log=log,
        )
    assert log.count() == 2
    assert log.entries()[1].reason == "symlink_escape_outside_allowlist"


def test_fixture_runner_blocks_symlink_escape_outside_fs_root(tmp_path: Path) -> None:
    secret = tmp_path / "outside_secret.txt"
    secret.write_text("TOP_SECRET", encoding="utf-8")

    scenario = tmp_path / "scenario"
    dmi_dir = scenario / "fs" / "sys" / "class" / "dmi" / "id"
    dmi_dir.mkdir(parents=True)
    (dmi_dir / "board_name").symlink_to(secret)
    (scenario / "manifest.json").write_text(
        json.dumps({"description": "symlink test", "which": [], "commands": {}}),
        encoding="utf-8",
    )

    log = BlockedAttemptLog()
    runner = FixtureRunner(scenario, blocked_log=log)
    res = runner.read_file("/sys/class/dmi/id/board_name")
    assert res.status == "blocked"
    assert res.content == ""
    assert log.count() == 1
    assert log.entries()[0].reason == "fixture_symlink_escape"


def test_block_device_name_validation() -> None:
    log = BlockedAttemptLog()
    assert validate_block_device_name("nvme0n1", known_devices=["nvme0n1", "sda"]) == "nvme0n1"
    for bad in ("../sda", "sda;rm", "NVME0N1", "nvme0n1/p1", "sda ", "sdb"):
        with pytest.raises(ToolCallValidationError):
            validate_block_device_name(bad, known_devices=["nvme0n1", "sda"], blocked_log=log)
    assert log.count() == 6


def test_unregistered_command_and_glob_are_rejected_and_logged() -> None:
    log = BlockedAttemptLog()
    with pytest.raises(ToolCallValidationError):
        validate_command_id("rm -rf /", blocked_log=log)
    with pytest.raises(ToolCallValidationError):
        validate_glob_pattern("/etc/*", blocked_log=log)
    assert log.count() == 2


def test_real_runner_enforces_shell_false_sanitized_env_and_output_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured_kwargs: dict[str, object] = {}

    def fake_run(argv, **kwargs):
        captured_kwargs["argv"] = argv
        captured_kwargs.update(kwargs)
        proc = MagicMock()
        proc.returncode = 0
        proc.stdout = b"A" * 1024
        proc.stderr = b"warn"
        return proc

    monkeypatch.setenv("FAKE_SECRET_TOKEN", "should_not_leak")
    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(RealRunner, "which", lambda self, b: f"/usr/bin/{b}")

    runner = RealRunner(timeout_seconds=5.0, max_output_bytes=128)
    result = runner.run_command("lscpu_json")

    assert result.status == "ok"
    assert result.truncated is True
    assert len(result.stdout) == 128
    assert result.stderr == "warn"
    assert captured_kwargs["shell"] is False
    assert captured_kwargs["timeout"] == 5.0
    env_passed = captured_kwargs["env"]
    assert isinstance(env_passed, dict)
    assert env_passed["LC_ALL"] == "C"
    assert "FAKE_SECRET_TOKEN" not in env_passed


def test_real_runner_handles_timeout_missing_tool_and_sudo_permission_denied(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Missing tool
    monkeypatch.setattr(RealRunner, "which", lambda self, b: None)
    runner = RealRunner()
    res_missing = runner.run_command("lscpu_json")
    assert res_missing.status == "missing_tool"

    # Timeout
    monkeypatch.setattr(RealRunner, "which", lambda self, b: f"/usr/bin/{b}")

    def fake_timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd=["lscpu", "-J"], timeout=5.0, output=b"partial")

    monkeypatch.setattr(subprocess, "run", fake_timeout)
    res_timeout = runner.run_command("lscpu_json")
    assert res_timeout.status == "timeout"
    assert res_timeout.stdout == "partial"

    # sudo -n permission denied (mocked — never invokes real sudo)
    def fake_sudo_denied(argv, **kwargs):
        assert argv[0] == "sudo" and argv[1] == "-n"
        assert argv[-2:] == ["-t", "memory"]
        proc = MagicMock()
        proc.returncode = 1
        proc.stdout = b""
        proc.stderr = b"sudo: a password is required\n"
        return proc

    monkeypatch.setattr(subprocess, "run", fake_sudo_denied)
    monkeypatch.setattr("os.path.isfile", lambda p: p == "/usr/sbin/dmidecode")
    monkeypatch.setattr("os.access", lambda p, m: p == "/usr/sbin/dmidecode")
    res_denied = runner.run_command("dmidecode_memory_sudo")
    assert res_denied.status == "permission_denied"


def test_dmidecode_snapshot_bypasses_sudo_and_records_snapshot_metadata(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    snap = tmp_path / "dmidecode_memory.txt"
    snap.write_text("# dmidecode 3.6\nPhysical Memory Array\n", encoding="utf-8")

    def must_not_run(*args, **kwargs):
        raise AssertionError("subprocess.run must not be called when snapshot file is provided")

    monkeypatch.setattr(subprocess, "run", must_not_run)
    runner = RealRunner(dmidecode_snapshot_path=snap)
    res = runner.run_command("dmidecode_memory_sudo")
    assert res.status == "ok"
    assert res.source_label == "snapshot"
    assert res.metadata["source"] == "snapshot"
    assert res.metadata["snapshot_age_seconds"] >= 0
    assert "Physical Memory Array" in res.stdout


def test_fuzz_tool_dispatcher_blocks_and_logs_everything() -> None:
    """Fuzz-style test: random & adversarial tool names/args never execute and are always logged."""
    log = BlockedAttemptLog(max_entries=500)
    validator = ToolCallValidator(
        tool_schemas={
            "get_memory": {"detail": frozenset({"summary", "slots"})},
            "get_cpu": {},
        },
        blocked_log=log,
    )

    executed = 0

    def guarded_dispatch(tool_name, args):
        nonlocal executed
        validator.validate(tool_name, args)
        executed += 1

    adversarial_cases: list[tuple[object, object]] = [
        ("run_shell", {"cmd": "rm -rf /"}),
        ("get_cpu; cat /etc/passwd", {}),
        ("get_memory", {"detail": "slots; whoami"}),
        ("get_memory", {"cmd": "ls"}),
        ("get_memory", {"detail": 123}),
        ("get_cpu", {"unexpected": "value"}),
        ("get_cpu", "not-a-dict"),
        ("", {}),
        (None, {}),
        (12345, {"a": "b"}),
        ("sudo dmidecode", {}),
        ("get_memory\x00", {}),
    ]

    rng = random.Random(42)
    alphabet = string.ascii_letters + string.digits + ";|&$`><./\\ \n"
    for _ in range(150):
        rand_name = "".join(rng.choices(alphabet, k=rng.randint(1, 24)))
        if rand_name in {"get_memory", "get_cpu"}:
            rand_name += "_x"
        rand_args = {
            "".join(rng.choices(alphabet, k=6)): "".join(rng.choices(alphabet, k=12))
        }
        adversarial_cases.append((rand_name, rand_args))

    # Also fuzz valid tool names with bad arguments
    for _ in range(50):
        bad_val = "".join(rng.choices(alphabet, k=rng.randint(1, 16)))
        if bad_val in {"summary", "slots"}:
            bad_val += "_bad"
        adversarial_cases.append(("get_memory", {"detail": bad_val}))

    for name, args in adversarial_cases:
        with pytest.raises(ToolCallValidationError):
            guarded_dispatch(name, args)

    assert executed == 0
    assert log.count() == len(adversarial_cases)

    # Confirm valid calls still pass cleanly
    guarded_dispatch("get_cpu", {})
    guarded_dispatch("get_memory", {"detail": "slots"})
    assert executed == 2
