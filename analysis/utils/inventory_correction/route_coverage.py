"""Counts the production routes whose supply chain contains a corrected foreground activity.

Reads the activities of the foreground database (``config.FG_DB``) and the routes listed in
``config.MARKET_ACTIVITY_NAMES_YML``; changes nothing. A route is touched if it, or any foreground
activity upstream of it, was corrected. The walk does not enter global-market activities, so a
correction counts only for the routes of its own chain. Used by ``fuel_substitution`` for its summary.
"""

from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

import bw2data as bd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from utils.extract_market_activity_names import flatten_functional_units, load_market_activity_names

Key = tuple[str, str]  # (database, code)
Pair = tuple[str, str]  # (name, reference product)


def market_pairs(activity_names: dict[str, dict]) -> set[Pair]:
    """List the (name, reference product) pairs of the global-market activities.

    Args:
        activity_names: Result of ``load_market_activity_names``.

    Returns:
        The pairs of the top-level market entries.
    """
    return {(name, info["reference_product"]) for name, info in activity_names.items()}


def route_pairs(activity_names: dict[str, dict]) -> set[Pair]:
    """List the (name, reference product) pairs of the production routes.

    Args:
        activity_names: Result of ``load_market_activity_names``.

    Returns:
        Every pair of the ``names`` lists that is not a global-market activity.
    """
    return set(flatten_functional_units(activity_names)) - market_pairs(activity_names)


def build_consumers(
    database: bd.Database, pair_by_key: dict[Key, Pair], markets: set[Pair]
) -> dict[Key, set[Key]]:
    """Map each foreground activity to the foreground activities that buy from it.

    Inputs from global-market activities are skipped, so a walk over the result never enters a market.

    Args:
        database: Foreground database.
        pair_by_key: (name, reference product) of every foreground activity.
        markets: Pairs of the global-market activities.

    Returns:
        Keys of the consuming activities by key of the supplying activity.
    """
    consumers: dict[Key, set[Key]] = defaultdict(set)
    for act in database:
        for exc in act.technosphere():
            source = exc["input"]
            if source in pair_by_key and pair_by_key[source] not in markets:  # foreground, no market
                consumers[source].add(act.key)
    return consumers


def reach_consumers(start: set[Key], consumers: dict[Key, set[Key]]) -> set[Key]:
    """Collect the activities that buy, directly or indirectly, from the start activities.

    Args:
        start: Keys of the activities to start from.
        consumers: Result of ``build_consumers``.

    Returns:
        The start activities and all activities downstream of them.
    """
    reached = set(start)
    queue = list(start)
    while queue:
        for consumer in consumers.get(queue.pop(), ()):
            if consumer not in reached:
                reached.add(consumer)
                queue.append(consumer)
    return reached


def count_routes_touched(fg_db: str, corrected: set[Key], markets_yml: Path) -> tuple[int, int]:
    """Count the production routes with a corrected activity in their supply chain.

    Args:
        fg_db: Name of the foreground database (read only).
        corrected: Keys of the corrected foreground activities.
        markets_yml: Path of ``market_activity_names.yml``.

    Returns:
        Number of routes touched and number of routes.

    Raises:
        ValueError: If a route of the yaml has no activity in the foreground database.
    """
    activity_names = load_market_activity_names(markets_yml)
    routes = route_pairs(activity_names)
    database = bd.Database(fg_db)
    pair_by_key = {act.key: (act["name"], act["reference product"]) for act in database}
    missing = routes - set(pair_by_key.values())
    if missing:
        raise ValueError(f"routes of {markets_yml.name} not found in {fg_db!r}: {sorted(missing)}")
    consumers = build_consumers(database, pair_by_key, market_pairs(activity_names))
    touched = {pair_by_key[key] for key in reach_consumers(corrected, consumers)}
    return len(routes & touched), len(routes)
