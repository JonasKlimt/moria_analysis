"""Edits the exchanges of a foreground activity: heat inputs and combustion emissions.

Changes activities of the foreground database (``config.FG_DB``) in place, using the profiles from
``heat_profiles``. Passes text descriptions of every change to ``fuel_substitution`` for the log.
"""

from __future__ import annotations

import sys
from pathlib import Path

from bw2data.backends.proxies import Activity

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from utils.inventory_correction.fuel_inputs import FuelInput
from utils.inventory_correction.fuel_rules import Rules
from utils.inventory_correction.heat_profiles import HeatProfile


def reduce_flow(
    act: Activity, names: list[str], compartment: str, unit: str, amount: float
) -> tuple[float, bool]:
    """Reduce matching emissions of the activity by an amount; exchanges reaching zero are deleted.

    Args:
        act: Foreground activity (modified in place).
        names: Flow names to reduce, in order.
        compartment: Top-level compartment.
        unit: Unit of the flow amounts.
        amount: Amount to remove.

    Returns:
        The amount actually removed and whether an exchange was deleted.

    Raises:
        ValueError: If a matching exchange has a different unit.
    """
    exchanges = list(act.biosphere())
    candidates = [
        exc
        for name in names
        for exc in exchanges
        if exc.input["name"] == name and exc.input["categories"][0] == compartment and exc["amount"] > 0
    ]
    remaining, deleted = amount, False
    for exc in candidates:
        if remaining <= 0:
            break
        if exc["unit"] != unit:
            raise ValueError(
                f"{act['name']!r}: unit of {exc.input['name']!r} is {exc['unit']!r}, not {unit!r}"
            )
        cut = min(exc["amount"], remaining)
        remaining -= cut
        if exc["amount"] - cut <= 0:
            exc.delete()
            deleted = True
        else:
            exc["amount"] = exc["amount"] - cut
            exc.save()
    return amount - remaining, deleted


def reduce_emissions(act: Activity, item: FuelInput, rules: Rules) -> tuple[list[str], float]:
    """Remove the emissions of the replacing heat from the activity.

    Args:
        act: Foreground activity (modified in place).
        item: Fuel input whose heat dataset carries the emissions.
        rules: Loaded rules.

    Returns:
        Text per reduced non-CO2 flow and the CO2 removed.
    """
    co2_names = rules.cfg["co2_flows"]
    other_emissions, co2_removed = [], 0.0
    for (name, comp, unit), flow in item.profile.flows.items():
        is_co2 = name in co2_names
        removed, deleted = reduce_flow(
            act, co2_names if is_co2 else [name], comp, unit, flow.per_mj * item.heat_mj
        )
        if is_co2:
            co2_removed += removed
        elif removed > 0:
            other_emissions.append(f"{name} [{comp}]: {removed:.3g} {unit}{' (deleted)' if deleted else ''}")
    return other_emissions, co2_removed


def add_emissions(act: Activity, item: FuelInput) -> list[str]:
    """Add the emissions of the carbon fuel's combustion dataset to the activity.

    Args:
        act: Foreground activity (modified in place).
        item: Carbon fuel input with its heat dataset.

    Returns:
        Text per added flow.
    """
    added = []
    for (name, comp, unit), flow in item.profile.flows.items():
        amount = flow.per_mj * item.heat_mj
        existing = next((e for e in act.biosphere() if e.input.key == flow.key), None)
        if existing is None:
            act.new_exchange(input=flow.key, amount=amount, type="biosphere", unit=unit).save()
        else:
            existing["amount"] = existing["amount"] + amount
            existing.save()
        added.append(f"{name} [{comp}]: {amount:.3g} {unit}")
    return added


def add_heat_exchange(act: Activity, profile: HeatProfile, heat_mj: float) -> None:
    """Add heat to the activity, merging into an existing exchange of the same dataset.

    Args:
        act: Foreground activity (modified in place).
        profile: Combustion dataset providing the heat.
        heat_mj: Heat amount in MJ.
    """
    existing = next((e for e in act.technosphere() if e.input.key == profile.key), None)
    if existing is None:
        act.new_exchange(input=profile.key, amount=heat_mj, type="technosphere", unit=profile.unit).save()
    else:
        existing["amount"] = existing["amount"] + heat_mj
        existing.save()
