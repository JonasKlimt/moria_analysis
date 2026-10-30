"""Finds the fuel inputs of foreground activities and the CO2 their combustion would emit.

Reads activities of the foreground database (``config.FG_DB``) and the profiles from ``heat_profiles``.
Passes ``FuelInput`` tuples, split into checked inputs and carbon kept in the product, to
``fuel_substitution``.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import NamedTuple

from bw2data.backends.proxies import Activity, Exchange

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from utils.inventory_correction.fuel_rules import Rules, matches_any, unit_factor
from utils.inventory_correction.heat_profiles import HeatProfile, co2_per_mj, select_profile

Profiles = dict[tuple[str, str], HeatProfile]


class FuelInput(NamedTuple):
    """One fuel input of an activity, expressed as heat in the matching combustion dataset."""

    exchange: Exchange  # technosphere exchange (not modified for anode inputs)
    fuel: str
    label: str  # text for the log: where the fuel comes from
    profile: HeatProfile
    heat_mj: float
    expected_co2: float


def make_fuel_input(
    exchange: Exchange, fuel: str, location: str, rules: Rules, profiles: Profiles
) -> FuelInput:
    """Express one foreground fuel exchange as heat in the matching combustion dataset.

    Args:
        exchange: Technosphere exchange of a fuel input.
        fuel: Fuel class of the input.
        location: Location of the activity holding the fuel.
        rules: Loaded rules.
        profiles: Profiles by (fuel class, dataset location).

    Returns:
        The fuel input with its heat amount and expected CO2.
    """
    profile = select_profile(profiles, rules, fuel, location)
    factor = unit_factor(
        exchange["unit"],
        exchange.input["reference product"],
        rules.cfg["fuels"][fuel],
        rules.cfg["lhv_mj_per_kg"],
    )
    heat_mj = exchange["amount"] * factor / profile.fuel_per_mj
    expected = heat_mj * co2_per_mj(profile, rules.cfg["co2_flows"])
    source = exchange.input
    label = f"{source['name']} [{source['location']}] {exchange['amount']:.4g} {exchange['unit']}"
    return FuelInput(exchange, fuel, label, profile, heat_mj, expected)


def list_fuel_inputs(act: Activity, rules: Rules, profiles: Profiles) -> list[FuelInput]:
    """List all positive technosphere inputs of the activity that belong to a checked fuel class.

    Args:
        act: Foreground activity.
        rules: Loaded rules.
        profiles: Profiles by (fuel class, dataset location).

    Returns:
        The fuel inputs of the activity.
    """
    inputs = []
    for exc in act.technosphere():
        fuel = rules.input_to_fuel.get(exc.input["reference product"])
        if fuel is not None and exc["amount"] > 0:  # negative = co-product credit
            inputs.append(make_fuel_input(exc, fuel, act["location"], rules, profiles))
    return inputs


def is_carbon_in_product(act: Activity, rules: Rules) -> bool:
    """Check whether the activity keeps its carbon fuel inputs in its product.

    Args:
        act: Foreground activity.
        rules: Loaded rules.

    Returns:
        True if the activity name matches ``carbon_in_product``.
    """
    return matches_any(act["name"], rules.cfg["carbon_in_product"]["name_patterns"])


def split_exempt(
    act: Activity, inputs: list[FuelInput], rules: Rules
) -> tuple[list[FuelInput], list[FuelInput]]:
    """Split fuel inputs into those to check and carbon inputs that stay in the product.

    Args:
        act: Foreground activity.
        inputs: All fuel inputs of the activity.
        rules: Loaded rules.

    Returns:
        Inputs to check, carbon inputs kept.
    """
    if not is_carbon_in_product(act, rules):
        return inputs, []
    carbon = rules.cfg["carbon_fuels"]
    return [x for x in inputs if x.fuel not in carbon], [x for x in inputs if x.fuel in carbon]


def anode_inputs(act: Activity, fg_db: str, rules: Rules, profiles: Profiles) -> list[FuelInput]:
    """List the carbon fuels that reach the activity inside anode inputs, per functional unit.

    Args:
        act: Foreground activity consuming anodes.
        fg_db: Name of the foreground database.
        rules: Loaded rules.
        profiles: Profiles by (fuel class, dataset location).

    Returns:
        Carbon fuel inputs of the anode producers, scaled to the anode amount consumed.
    """
    result = []
    for exc in act.technosphere():
        producer = exc.input
        if producer.key[0] != fg_db or producer["reference product"] not in rules.cfg["anode_products"]:
            continue
        if not is_carbon_in_product(producer, rules):
            continue
        scale = exc["amount"] / sum(e["amount"] for e in producer.production())
        _, carbon = split_exempt(producer, list_fuel_inputs(producer, rules, profiles), rules)
        for item in carbon:
            label = f"anode via {producer['name']} [{producer['location']}]: {item.label}"
            result.append(
                item._replace(
                    label=label, heat_mj=item.heat_mj * scale, expected_co2=item.expected_co2 * scale
                )
            )
    return result


def present_co2(act: Activity, co2_names: list[str]) -> float:
    """Sum the CO2 booked by the activity to air (all CO2 flows, all air compartments).

    Args:
        act: Foreground activity.
        co2_names: Names of the flows that count as CO2.

    Returns:
        CO2 in kg per functional unit.
    """
    return sum(
        exc["amount"]
        for exc in act.biosphere()
        if exc.input["name"] in co2_names and exc.input["categories"][0] == "air"
    )
