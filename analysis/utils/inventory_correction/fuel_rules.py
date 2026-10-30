"""Rules of the foreground exchange checks: loads ``exchanges_to_check.yml`` and answers lookups.

Reads the YAML given by ``config.EXCHANGES_TO_CHECK_YML`` and holds no Brightway data.
Passes a ``Rules`` tuple to the other ``inventory_correction`` modules.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, NamedTuple

import yaml


class Rules(NamedTuple):
    """The YAML rules plus lookup tables derived from them."""

    cfg: dict[str, Any]
    input_to_fuel: dict[str, str]  # reference product -> fuel class
    location_group: dict[str, str]  # activity location -> combustion dataset location


def matches_any(text: str, patterns: list[str]) -> bool:
    """Check whether any regular expression finds a match in the text.

    Args:
        text: Text to search.
        patterns: Regular expressions.

    Returns:
        True if at least one pattern matches.
    """
    return any(re.search(pattern, text) for pattern in patterns)


def load_rules(path: Path) -> Rules:
    """Load the YAML rules and build the product and location lookups.

    Args:
        path: Path of ``exchanges_to_check.yml``.

    Returns:
        The rules with lookup tables.

    Raises:
        ValueError: If a reference product is listed under two fuels, or a checked product is
            already a combustion dataset.
    """
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    input_to_fuel: dict[str, str] = {}
    for fuel, rule in cfg["fuels"].items():
        for product in rule["inputs"]:
            if product in input_to_fuel:
                raise ValueError(f"reference product {product!r} is listed under two fuels")
            if matches_any(product, cfg["already_combustion_patterns"]):
                raise ValueError(f"{product!r} is a combustion dataset and cannot be a checked fuel")
            input_to_fuel[product] = fuel
    location_group = {loc: group for group, locs in cfg["location_groups"].items() for loc in locs}
    return Rules(cfg, input_to_fuel, location_group)


def heat_location(rules: Rules, fuel: str, activity_location: str) -> str:
    """Pick the location of the combustion dataset for a fuel used in an activity.

    Args:
        rules: Loaded rules.
        fuel: Fuel class name.
        activity_location: Location of the foreground activity.

    Returns:
        Location of an existing combustion dataset of the fuel.

    Raises:
        ValueError: If no location of the fuel matches.
    """
    fuel_rule = rules.cfg["fuels"][fuel]
    if "fixed_location" in fuel_rule:
        return fuel_rule["fixed_location"]
    default = rules.cfg["default_location"]
    group = rules.location_group.get(activity_location, default)
    for location in [group, *rules.cfg["location_fallbacks"].get(group, []), default]:
        if location in fuel_rule["heat_locations"]:
            return location
    raise ValueError(f"no {fuel} combustion dataset for location {activity_location!r}")


def unit_factor(fg_unit: str, product: str, fuel_rule: dict[str, Any], lhv: dict[str, float]) -> float:
    """Return the factor converting a foreground fuel amount to the unit of the combustion dataset.

    Args:
        fg_unit: Unit of the foreground exchange.
        product: Reference product of the foreground input.
        fuel_rule: Entry of ``fuels`` in the rules.
        lhv: Net calorific values in MJ per kg by reference product.

    Returns:
        Multiplier from foreground unit to dataset unit.

    Raises:
        ValueError: If the units cannot be converted, or the heating value is missing.
    """
    bg_unit = fuel_rule["heat_fuel_unit"]
    if fg_unit == bg_unit:
        return 1.0
    if (fg_unit, bg_unit) == ("kilogram", "megajoule"):
        value = lhv.get(product)
    elif (fg_unit, bg_unit) == ("megajoule", "kilogram"):
        value = lhv.get(fuel_rule["heat_fuel_product"])
    else:
        raise ValueError(f"cannot convert {fg_unit!r} of {product!r} to {bg_unit!r}")
    if value is None:
        raise ValueError(f"no heating value in the rules to convert {product!r} from {fg_unit!r}")
    return value if fg_unit == "kilogram" else 1.0 / value
