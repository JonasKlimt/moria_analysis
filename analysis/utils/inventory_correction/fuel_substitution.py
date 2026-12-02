"""Replace fossil fuel inputs that lack combustion emissions by ecoinvent combustion datasets.

Runs on the foreground database (``config.FG_DB``) after notebook 02 has written it, with the combustion
datasets of the background database (``config.BG_DB``) and the rules in ``exchanges_to_check.yml``.
Modifies the foreground database in place and writes the correction log next to this script (path in
``config.py``).

We are aware that other exchanges are missing in the inventories, such as some tailings, smelter slag and
water flows, but no automated way of correcting the inventories for these exchanges was implemented.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import bw2data as bd
import pandas as pd
from bw2data.backends.proxies import Activity

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from utils.inventory_correction.emission_edits import (
    add_emissions,
    add_heat_exchange,
    reduce_emissions,
)
from utils.inventory_correction.fuel_inputs import (
    FuelInput,
    Profiles,
    anode_inputs,
    list_fuel_inputs,
    present_co2,
    split_exempt,
)
from utils.inventory_correction.fuel_rules import Rules, load_rules
from utils.inventory_correction.heat_profiles import load_heat_profiles
from utils.inventory_correction.route_coverage import count_routes_touched

LOG_COLUMNS = [
    "activity name",
    "reference product",
    "fuel class",
    "fuel exchange",
    "activity co2 emissions",
    "expected co2 emissions",
    "missing co2 emissions",
    "fuel exchange substituted by",
    "co2 reduced/deleted",
    "other direct emissions reduced/deleted",
    "emissions added",
    "activity location",
    "rule",
]
ACTIVITY_COLUMNS = ["activity name", "reference product", "activity location"]

RULE_SUBSTITUTED = "fuel substituted"
RULE_SUBSTITUTED_NO_CO2 = "fuel substituted, no CO2 booked: emissions kept"
RULE_ANODE = "anode consumer: emissions added"


def heat_label(item: FuelInput) -> str:
    """Describe the replacing combustion dataset and the heat taken from it.

    Args:
        item: Fuel input with its heat dataset.

    Returns:
        Text with dataset name, location and heat amount.
    """
    profile = item.profile
    return f"{profile.name} [{profile.location}] {item.heat_mj:.4g} {profile.unit}"


def correction_row(
    act: Activity,
    item: FuelInput,
    present: float,
    expected: float,
    substituted_by: str,
    other_emissions: list[str],
    co2_removed: float,
    added: list[str],
    rule: str,
) -> dict[str, Any]:
    """Build one row of the correction log.

    Args:
        act: Corrected foreground activity.
        item: Fuel input the row refers to.
        present: CO2 booked by the activity before correction.
        expected: CO2 expected from all its fuels.
        substituted_by: Text of the replacing dataset.
        other_emissions: Text per reduced or deleted non-CO2 flow.
        co2_removed: CO2 removed from the activity.
        added: Text per added flow.
        rule: Rule that applied.

    Returns:
        Row with the columns of ``LOG_COLUMNS``.
    """
    values = [  # same order as LOG_COLUMNS
        act["name"],
        act["reference product"],
        item.fuel,
        item.label,
        present,
        expected,
        max(expected - present, 0.0),
        substituted_by,
        co2_removed,
        "; ".join(other_emissions),
        "; ".join(added),
        act["location"],
        rule,
    ]
    return dict(zip(LOG_COLUMNS, values, strict=True))


def correct_activity(
    act: Activity, fg_db: str, rules: Rules, profiles: Profiles
) -> tuple[list[dict[str, Any]], str]:
    """Check one activity and correct it when its fuel CO2 is missing.

    Emissions are reduced only if the activity books CO2; without any CO2 the other combustion
    emissions are assumed to be missing as well and are left as they are.

    Args:
        act: Foreground activity (modified in place when corrected).
        fg_db: Name of the foreground database.
        rules: Loaded rules.
        profiles: Profiles by (fuel class, dataset location).

    Returns:
        Log rows and the status ("none", "passed" or "corrected").
    """
    checked, _ = split_exempt(act, list_fuel_inputs(act, rules, profiles), rules)
    anode = anode_inputs(act, fg_db, rules, profiles)
    if not checked and not anode:
        return [], "none"
    present = present_co2(act, rules.cfg["co2_flows"])
    expected = sum(item.expected_co2 for item in checked + anode)
    if present >= rules.cfg["co2_tolerance"] * expected:
        return [], "passed"
    booked = present > 0  # no CO2 booked: assume no combustion emissions are booked either
    rule = RULE_SUBSTITUTED if booked else RULE_SUBSTITUTED_NO_CO2
    rows = []
    for item in checked:
        other_emissions, co2_removed = reduce_emissions(act, item, rules) if booked else ([], 0.0)
        item.exchange.delete()
        add_heat_exchange(act, item.profile, item.heat_mj)
        rows.append(
            correction_row(
                act,
                item,
                present,
                expected,
                heat_label(item),
                other_emissions,
                co2_removed,
                [],
                rule,
            )
        )
    for item in anode:
        # keeps max(existing, added) when CO2 is booked
        other_emissions, co2_removed = reduce_emissions(act, item, rules) if booked else ([], 0.0)
        added = add_emissions(act, item)
        rows.append(
            correction_row(
                act,
                item,
                present,
                expected,
                f"emissions of {heat_label(item)}",
                other_emissions,
                co2_removed,
                added,
                RULE_ANODE,
            )
        )
    return rows, "corrected"


def count_activities(rows: pd.DataFrame) -> int:
    """Count the distinct activities in log rows.

    Args:
        rows: Rows of the correction log.

    Returns:
        Number of distinct activities.
    """
    return len(rows[ACTIVITY_COLUMNS].drop_duplicates())


def print_totals(exchanges: int, routes_touched: int, routes_total: int, datasets: int) -> None:
    """Print how many exchanges, production routes and LCI datasets the correction touched.

    Args:
        exchanges: Number of exchanges for which emissions were corrected.
        routes_touched: Number of production routes with a corrected activity in their supply chain.
        routes_total: Number of production routes.
        datasets: Number of corrected LCI datasets (foreground activities).
    """
    print(f"Exchanges with corrected emissions: {exchanges}")
    print(f"Production routes touched: {routes_touched} (of {routes_total})")
    print(f"LCI datasets touched: {datasets}")


def print_summary(log: list[dict[str, Any]], rules: Rules) -> None:
    """Print the activities per fuel class.

    Args:
        log: Rows of the correction log.
        rules: Loaded rules.
    """
    rows = pd.DataFrame(log, columns=LOG_COLUMNS)
    anode = rows["rule"] == RULE_ANODE
    for fuel, fuel_rows in rows[~anode].groupby("fuel class", sort=False):
        heat_activity = rules.cfg["fuels"][fuel]["heat_activity"]
        print(f"{fuel} converted to {heat_activity} for {count_activities(fuel_rows)} activities")
    for fuel, fuel_rows in rows[anode].groupby("fuel class", sort=False):
        print(f"{fuel} in anodes: combustion emissions added for {count_activities(fuel_rows)} activities")


def run_fuel_substitution(
    fg_db: str, bg_db: str, rules_path: Path, log_csv: Path, markets_yml: Path
) -> dict[str, int]:
    """Correct missing fuel emissions in the foreground database, write the log and print a summary.

    Args:
        fg_db: Name of the foreground database (modified).
        bg_db: Name of the background database (read only).
        rules_path: Path of ``exchanges_to_check.yml``.
        log_csv: Output path of the correction log.
        markets_yml: Path of ``market_activity_names.yml``, which lists the production routes.

    Returns:
        Counts of activities by status, exchanges changed and production routes touched and in total.
    """
    rules = load_rules(rules_path)
    profiles = load_heat_profiles(bg_db, rules)
    database = bd.Database(fg_db)
    log: list[dict[str, Any]] = []
    counts = {"none": 0, "passed": 0, "corrected": 0}
    corrected_keys = set()
    for act in list(database):
        new_log, status = correct_activity(act, fg_db, rules, profiles)
        log += new_log
        counts[status] += 1
        if status == "corrected":
            corrected_keys.add(act.key)
    database.process()
    pd.DataFrame(log, columns=LOG_COLUMNS).to_csv(log_csv, index=False)
    routes_touched, routes_total = count_routes_touched(fg_db, corrected_keys, markets_yml)
    print_totals(len(log), routes_touched, routes_total, counts["corrected"])
    print_summary(log, rules)
    return {
        **counts,
        "exchanges changed": len(log),
        "routes touched": routes_touched,
        "routes total": routes_total,
    }
