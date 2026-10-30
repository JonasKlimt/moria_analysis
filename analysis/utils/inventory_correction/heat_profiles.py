"""Reads fuel use and emissions per MJ from the background combustion datasets.

Reads the datasets named in ``exchanges_to_check.yml`` from the background database (``config.BG_DB``).
Keeps the values in memory only and passes ``HeatProfile`` tuples to the other
``inventory_correction`` modules.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import NamedTuple

import bw2data as bd
from bw2data.backends import ActivityDataset
from bw2data.backends.proxies import Activity

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from utils.inventory_correction.fuel_rules import Rules, heat_location

FlowId = tuple[str, str, str]  # (flow name, top-level compartment, unit)


class Flow(NamedTuple):
    """One emission of a combustion dataset per MJ of heat."""

    key: tuple[str, str]  # biosphere flow key
    per_mj: float


class HeatProfile(NamedTuple):
    """Fuel use and emissions per MJ of one background combustion dataset (memory only)."""

    name: str
    location: str
    key: tuple[str, str]  # activity key
    unit: str
    fuel_per_mj: float  # in the unit of the dataset's fuel input
    flows: dict[FlowId, Flow]


def co2_per_mj(profile: HeatProfile, co2_names: list[str]) -> float:
    """Sum the CO2 emitted to air per MJ of heat.

    Args:
        profile: Combustion dataset profile.
        co2_names: Names of the flows that count as CO2.

    Returns:
        CO2 in kg per MJ.
    """
    return sum(
        flow.per_mj for (name, comp, _), flow in profile.flows.items() if name in co2_names and comp == "air"
    )


def build_heat_profile(activity: Activity, fuel_rule: dict, compartments: list[str]) -> HeatProfile:
    """Read fuel use and emissions per MJ from a background combustion dataset.

    Fuel use is the sum of all positive exchanges of the fuel (regional datasets list it on many lines).

    Args:
        activity: Background combustion activity producing 1 MJ.
        fuel_rule: Entry of ``fuels`` in the rules.
        compartments: Top-level compartments whose flows are kept.

    Returns:
        The profile of the dataset.

    Raises:
        ValueError: If the dataset does not produce 1 MJ or its fuel unit differs from the rules.
    """
    produced = sum(exc["amount"] for exc in activity.production())
    if abs(produced - 1.0) > 1e-9:
        raise ValueError(f"{activity['name']!r} does not produce 1 unit of heat")
    fuel_per_mj, units = 0.0, set()
    for exc in activity.technosphere():
        if exc.input["reference product"] == fuel_rule["heat_fuel_product"] and exc["amount"] > 0:
            fuel_per_mj += exc["amount"]
            units.add(exc["unit"])
    if units != {fuel_rule["heat_fuel_unit"]}:
        raise ValueError(f"{activity['name']!r}: fuel units {units}, expected {fuel_rule['heat_fuel_unit']}")
    flows: dict[FlowId, Flow] = {}
    for exc in activity.biosphere():
        comp = exc.input["categories"][0]
        if comp not in compartments or exc["amount"] == 0:  # zero lines would add empty exchanges
            continue
        flow_id = (exc.input["name"], comp, exc["unit"])
        previous = flows[flow_id].per_mj if flow_id in flows else 0.0
        flows[flow_id] = Flow(exc.input.key, previous + exc["amount"])
    return HeatProfile(
        activity["name"], activity["location"], activity.key, activity["unit"], fuel_per_mj, flows
    )


def index_heat_activities(bg_db: str, names: set[str]) -> dict[tuple[str, str], Activity]:
    """Index the background activities with the given names by (name, location).

    Args:
        bg_db: Name of the background database.
        names: Activity names to index.

    Returns:
        Activities by (name, location).

    Raises:
        ValueError: If a name and location pair is not unique.
    """
    query = ActivityDataset.select().where(
        (ActivityDataset.database == bg_db) & (ActivityDataset.name.in_(sorted(names)))
    )
    activities: dict[tuple[str, str], Activity] = {}
    for row in query:
        if (row.name, row.location) in activities:
            raise ValueError(f"combustion dataset {(row.name, row.location)} is not unique in {bg_db!r}")
        activities[(row.name, row.location)] = bd.get_activity((row.database, row.code))
    return activities


def load_heat_profiles(bg_db: str, rules: Rules) -> dict[tuple[str, str], HeatProfile]:
    """Build the profile of every combustion dataset listed in the rules.

    Args:
        bg_db: Name of the background database.
        rules: Loaded rules.

    Returns:
        Profiles by (fuel class, dataset location).

    Raises:
        ValueError: If a listed combustion dataset is missing in the background database.
    """
    fuels = rules.cfg["fuels"]
    activities = index_heat_activities(bg_db, {rule["heat_activity"] for rule in fuels.values()})
    compartments = rules.cfg["emission_compartments"]
    profiles = {}
    for fuel, rule in fuels.items():
        for location in rule["heat_locations"]:
            activity = activities.get((rule["heat_activity"], location))
            if activity is None:
                raise ValueError(f"{rule['heat_activity']!r} [{location}] is missing in {bg_db!r}")
            profiles[(fuel, location)] = build_heat_profile(activity, rule, compartments)
    return profiles


def select_profile(
    profiles: dict[tuple[str, str], HeatProfile], rules: Rules, fuel: str, activity_location: str
) -> HeatProfile:
    """Pick the profile that replaces a fuel used at an activity location.

    Args:
        profiles: Profiles by (fuel class, dataset location).
        rules: Loaded rules.
        fuel: Fuel class name.
        activity_location: Location of the foreground activity.

    Returns:
        The matching combustion dataset profile.

    Raises:
        ValueError: If the rules hold no combustion dataset for the location.
    """
    return profiles[(fuel, heat_location(rules, fuel, activity_location))]
