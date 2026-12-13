"""Tool: get_gpu (lspci -mm -nn + nvidia-smi if present + /sys/class/drm)."""

from __future__ import annotations

from typing import Any

from hwassistant.parsers.gpu import (
    parse_drm_uevent,
    parse_lspci_gpus,
    parse_nvidia_smi_csv,
)
from hwassistant.safety.runner import CommandRunner
from hwassistant.tools.base import ToolDefinition, ToolEnvelope


def run_get_gpu(
    runner: CommandRunner,
    _args: dict[str, str],
) -> ToolEnvelope:
    sources: list[str] = []
    notes: list[str] = []
    gpus: list[dict[str, Any]] = []

    lspci_res = runner.run_command("lspci_mm_nn")
    if lspci_res.status == "ok":
        gpus = parse_lspci_gpus(lspci_res.stdout)
        sources.append("lspci -mm -nn")
    elif lspci_res.status == "missing_tool":
        notes.append("`lspci` is not installed; attempting DRM fallback.")

    nvidia_info: list[dict[str, Any]] = []
    if runner.which("nvidia-smi") is not None:
        nv_res = runner.run_command("nvidia_smi")
        if nv_res.status == "ok":
            nvidia_info = parse_nvidia_smi_csv(nv_res.stdout)
            if nvidia_info:
                sources.append("nvidia-smi")
        else:
            notes.append(f"nvidia-smi present but returned {nv_res.status}.")

    # Enrich NVIDIA GPUs from lspci with VRAM & driver version from nvidia-smi.
    if nvidia_info:
        nv_idx = 0
        for gpu in gpus:
            if "nvidia" in (gpu.get("vendor") or "").lower() and nv_idx < len(nvidia_info):
                nv = nvidia_info[nv_idx]
                gpu["nvidia_smi_name"] = nv["name"]
                gpu["vram_mib"] = nv["vram_mib"]
                gpu["vram_gib"] = nv["vram_gib"]
                gpu["driver_version"] = nv["driver_version"]
                nv_idx += 1
        # Append any remaining nvidia-smi entries if lspci was missing.
        while nv_idx < len(nvidia_info):
            nv = nvidia_info[nv_idx]
            gpus.append(
                {
                    "slot": None,
                    "device_class": "GPU",
                    "vendor": "NVIDIA Corporation",
                    "model": nv["name"],
                    "kind": "dGPU",
                    "vram_mib": nv["vram_mib"],
                    "vram_gib": nv["vram_gib"],
                    "driver_version": nv["driver_version"],
                }
            )
            nv_idx += 1

    # Fallback / supplement from /sys/class/drm/card*/device/uevent (e.g. ARM SBCs).
    drm_uevents = runner.glob_files("/sys/class/drm/card*/device/uevent")
    drm_cards: list[dict[str, str]] = []
    for path in drm_uevents:
        fres = runner.read_file(path)
        if fres.status == "ok":
            parsed_drm = parse_drm_uevent(fres.content)
            if parsed_drm:
                drm_cards.append(parsed_drm)
    if drm_cards:
        sources.append("/sys/class/drm")
        if not gpus:
            for card in drm_cards:
                gpus.append(
                    {
                        "slot": card.get("PCI_SLOT_NAME"),
                        "device_class": "DRM Display",
                        "vendor": card.get("DRIVER") or "Unknown",
                        "model": card.get("OF_FULLNAME") or card.get("DRIVER") or "DRM GPU",
                        "kind": "iGPU",
                        "vram_mib": None,
                        "vram_gib": None,
                        "driver_version": None,
                    }
                )

    if not gpus:
        if lspci_res.status == "missing_tool":
            return ToolEnvelope(
                tool="get_gpu",
                status="missing_tool",
                data={"gpu_count": 0, "gpus": []},
                notes=notes + ["No GPUs detected and lspci is missing."],
                sources=sources,
                confidence="low",
                unknown_reasons=["tool_missing"],
            )
        return ToolEnvelope(
            tool="get_gpu",
            status="unsupported",
            data={"gpu_count": 0, "gpus": []},
            notes=notes + ["No VGA, 3D, Display, or DRM graphics adapters found."],
            sources=sources,
            confidence="medium",
            unknown_reasons=["unsupported_hardware"],
        )

    if len(gpus) > 1:
        notes.append(
            f"Multiple GPUs detected ({len(gpus)}); report all of them (e.g. iGPU and dGPU)."
        )

    return ToolEnvelope(
        tool="get_gpu",
        status="ok",
        data={
            "gpu_count": len(gpus),
            "is_hybrid": len(gpus) > 1,
            "gpus": gpus,
        },
        notes=notes,
        sources=sources,
        confidence="high",
    )


TOOL_DEFINITION = ToolDefinition(
    name="get_gpu",
    description=(
        "List all graphics adapters (iGPU and dGPU), vendors, models, NVIDIA VRAM and driver version."
    ),
    handler=run_get_gpu,
    cache_class="static",
)
