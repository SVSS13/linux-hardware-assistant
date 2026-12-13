"""Deterministic RAM upgrade analysis computed strictly in Python."""

from __future__ import annotations

from typing import Any


def compute_memory_upgrade_analysis(dmi_memory: dict[str, Any]) -> dict[str, Any]:
    """Compute free slots, headroom, and largest stick that fits from parsed DMI data."""
    total_slots = dmi_memory.get("total_slots")
    populated_slots = dmi_memory.get("populated_slots", 0)
    installed_gb = float(dmi_memory.get("installed_gb") or 0.0)
    board_max_gb = dmi_memory.get("board_max_capacity_gb")
    slots = dmi_memory.get("slots") or []

    free_slots: int | None = None
    if isinstance(total_slots, int) and total_slots >= 0:
        free_slots = max(0, total_slots - int(populated_slots))

    populated = [s for s in slots if s.get("populated")]
    mem_types = sorted({s["type"] for s in populated if s.get("type")})
    form_factors = sorted({s["form_factor"] for s in populated if s.get("form_factor")})
    speeds = sorted(
        {
            s["configured_speed_mts"] or s["speed_mts"]
            for s in populated
            if (s.get("configured_speed_mts") or s.get("speed_mts"))
        }
    )

    total_headroom_gb: float | None = None
    max_per_slot_gb: float | None = None
    largest_stick_to_add_gb: float | None = None
    caveats: list[str] = [
        "Board maximum memory capacity from SMBIOS/DMI is LOW confidence; verify against vendor specs."
    ]

    if isinstance(board_max_gb, (int, float)) and board_max_gb > 0:
        if board_max_gb < installed_gb:
            caveats.append(
                f"SMBIOS reported board maximum ({board_max_gb:g} GB) is lower than installed RAM "
                f"({installed_gb:g} GB), indicating an inaccurate firmware table."
            )
            total_headroom_gb = 0.0
        else:
            total_headroom_gb = round(float(board_max_gb) - installed_gb, 2)

        if isinstance(total_slots, int) and total_slots > 0:
            max_per_slot_gb = round(float(board_max_gb) / total_slots, 2)

        if free_slots and free_slots > 0 and total_headroom_gb is not None and total_headroom_gb > 0:
            if max_per_slot_gb is not None:
                largest_stick_to_add_gb = round(min(max_per_slot_gb, total_headroom_gb), 2)
            else:
                largest_stick_to_add_gb = total_headroom_gb
    else:
        caveats.append("Board maximum memory capacity was not reported by SMBIOS/DMI.")

    can_add_without_replacing = bool(
        free_slots is not None
        and free_slots > 0
        and (total_headroom_gb is None or total_headroom_gb > 0)
    )
    can_upgrade_by_replacing = bool(
        total_headroom_gb is not None and total_headroom_gb > 0
    )

    if free_slots is not None and total_slots is not None:
        if can_add_without_replacing and largest_stick_to_add_gb is not None:
            summary = (
                f"You have {installed_gb:g} GB installed in {populated_slots} of {total_slots} slots "
                f"({free_slots} free). The board reports up to {board_max_gb:g} GB max "
                f"(low confidence), giving {total_headroom_gb:g} GB headroom; you can add a stick "
                f"of up to {largest_stick_to_add_gb:g} GB per free slot."
            )
        elif free_slots == 0 and can_upgrade_by_replacing:
            summary = (
                f"All {total_slots} slots are occupied ({installed_gb:g} GB installed). "
                f"The board reports up to {board_max_gb:g} GB max (low confidence), "
                f"so upgrading requires replacing existing module(s) for up to {total_headroom_gb:g} GB more."
            )
        elif free_slots == 0:
            summary = (
                f"All {total_slots} slots are occupied ({installed_gb:g} GB installed) "
                f"and no additional headroom is reported."
            )
        else:
            summary = (
                f"You have {installed_gb:g} GB in {populated_slots} of {total_slots} slots "
                f"({free_slots} free), but the board maximum capacity could not be reliably determined."
            )
    else:
        summary = "Insufficient DMI slot data to compute a complete upgrade recommendation."

    return {
        "total_slots": total_slots,
        "populated_slots": populated_slots,
        "free_slots": free_slots,
        "installed_gb": installed_gb,
        "board_max_capacity_gb": board_max_gb,
        "board_max_confidence": "low",
        "max_per_slot_gb": max_per_slot_gb,
        "total_headroom_gb": total_headroom_gb,
        "largest_stick_to_add_gb": largest_stick_to_add_gb,
        "can_add_without_replacing": can_add_without_replacing,
        "can_upgrade_by_replacing": can_upgrade_by_replacing,
        "detected_memory_types": mem_types,
        "detected_form_factors": form_factors,
        "detected_speeds_mts": speeds,
        "caveats": caveats,
        "summary": summary,
    }
