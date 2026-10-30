"""Shared helpers of the LCA result figures: functional units, scenarios and impact categories.

Used by ``plot_contribution.py`` and ``plot_parameter_effects.py`` (notebook 05b). Reads
``market_activity_names.yml`` and ``config.py``; passes frames of routes and category lists on.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import config as cfg
from utils.plotting import plot_style as ps
from utils.extract_market_activity_names import (
    flatten_functional_units,
    load_market_activity_names,
)
from utils.superstructure_lca import build_fu_labels


# --------------------------------------------------------------------------------------------
# Functional units and scenarios
# --------------------------------------------------------------------------------------------
def resolve_contribution_fus(
    fus: list[dict[str, str]] | None = None, yml_path: Path | None = None
) -> pd.DataFrame:
    """Check each FU against the market-activity yaml and return one row per FU with its CSV label.

    Args:
        fus: Entries like ``cfg.FUS_CONTRIBUTION``; defaults to that list.
        yml_path: The market-activity yaml; defaults to ``cfg.MARKET_ACTIVITY_NAMES_YML``.

    Returns:
        Frame with columns market, commodity, name, reference_product, label, route (0/1 within the
        commodity) and csv_label.

    Raises:
        ValueError: If an entry is not in the yaml, or a market does not have exactly two routes.
    """
    fus = fus if fus is not None else cfg.FUS_CONTRIBUTION
    yml = load_market_activity_names(yml_path)
    # notebook 4 runs every (name, reference product) pair in the yaml, labelled like this
    csv_labels = build_fu_labels(flatten_functional_units(yml))

    rows, errors = [], []
    for fu in fus:
        market = yml.get(fu["market"])
        pair = {"name": fu["name"], "reference_product": fu["reference_product"]}
        if market is None:
            errors.append(f"market {fu['market']!r} not in yaml")
        elif pair not in market["names"]:
            errors.append(f"({fu['name']!r}, {fu['reference_product']!r}) not listed under {fu['market']!r}")
        else:
            rows.append({**fu, "csv_label": csv_labels[(fu["name"], fu["reference_product"])]})
    if errors:
        raise ValueError("FUS_CONTRIBUTION entries not found in the yaml:\n  " + "\n  ".join(errors))

    df = pd.DataFrame(rows)
    df["commodity"] = df["market"].str.replace(" global market", "", regex=False)
    df["route"] = df.groupby("market").cumcount()
    if (df.groupby("market").size() != 2).any():
        raise ValueError("FUS_CONTRIBUTION must hold exactly two routes per market")
    return df


def resolve_route_fus(fus: list[dict[str, str]], yml_path: Path | None = None) -> pd.DataFrame:
    """Check routes of any market against the market-activity yaml and add their CSV labels.

    Unlike ``resolve_contribution_fus`` the entries need no market and may be any number per market.

    Args:
        fus: Entries with ``name``, ``reference_product`` and ``label``.
        yml_path: The market-activity yaml; defaults to ``cfg.MARKET_ACTIVITY_NAMES_YML``.

    Returns:
        The entries, in order, with an added ``csv_label`` column.

    Raises:
        ValueError: If an entry's (name, reference product) pair is not in the yaml.
    """
    csv_labels = build_fu_labels(flatten_functional_units(load_market_activity_names(yml_path)))
    unknown = [
        (f["name"], f["reference_product"])
        for f in fus
        if (f["name"], f["reference_product"]) not in csv_labels
    ]
    if unknown:
        raise ValueError("routes not found in the yaml:\n  " + "\n  ".join(map(str, unknown)))
    df = pd.DataFrame(fus)
    df["csv_label"] = [csv_labels[(f["name"], f["reference_product"])] for f in fus]
    return df


def resolve_contribution_fus_all(
    markets: list[str] | None = None, yml_path: Path | None = None
) -> pd.DataFrame:
    """Every production route of the requested markets, one row per route, in yaml order.

    The "<commodity> global market" activity is left out of its own market: it is the weighted
    average of its routes. Only pairs that notebook 4 ran are kept.

    Args:
        markets: Markets to include; defaults to every market in the yaml.
        yml_path: The market-activity yaml; defaults to ``cfg.MARKET_ACTIVITY_NAMES_YML``.

    Returns:
        Frame with the columns of ``resolve_contribution_fus``; ``label`` is the full activity name.

    Raises:
        ValueError: If a market is not in the yaml.
    """
    yml = load_market_activity_names(yml_path)
    markets = list(yml) if markets is None else list(markets)
    unknown = [m for m in markets if m not in yml]
    if unknown:
        raise ValueError(f"markets not found in the yaml: {unknown}")
    # notebook 4 runs every (name, reference product) pair in the yaml, labelled like this
    csv_labels = build_fu_labels(flatten_functional_units(yml))

    rows = []
    for market in markets:
        info = yml[market]
        market_key = (market, info["reference_product"])
        for entry in info["names"]:
            key = (entry["name"], entry["reference_product"])
            if key == market_key or key not in csv_labels:
                continue
            rows.append(
                {
                    "market": market,
                    "commodity": market.replace(" global market", ""),
                    "name": entry["name"],
                    "reference_product": entry["reference_product"],
                    "label": entry["name"],
                    "csv_label": csv_labels[key],
                }
            )
    df = pd.DataFrame(rows)
    df["route"] = df.groupby("market").cumcount()
    return df


def pa_background(year: int, pathway: str | None = None) -> str:
    """Background scenario string of a pathway (default ``cfg.MAIN_BG_PATHWAY``) in ``year``.

    Args:
        year: Scenario year.
        pathway: Pathway name, e.g. "SSP2-RCP26"; defaults to the main pathway.

    Returns:
        The scenario name as premise writes it, e.g. "tiam-ucl - SSP2-RCP45 - 2050".

    Raises:
        KeyError: If ``cfg.PREMISE_SCENARIOS`` has no scenario of the pathway in ``year``.
    """
    if pathway is None:
        return cfg.BG_SCENARIO_BY_YEAR[year]
    return cfg.bg_scenario_by_year(pathway)[year]


# --------------------------------------------------------------------------------------------
# Impact categories
# --------------------------------------------------------------------------------------------
def impact_categories(methods: list[tuple] | None = None) -> list[tuple[str, str]]:
    """Impact categories of the configured methods, with their abbreviation, in method order.

    The category is the third element of the method tuple, exactly as notebook 4 writes it to the
    ``impact_category`` column of the results.

    Args:
        methods: Brightway method tuples; defaults to ``cfg.METHODS``.

    Returns:
        (impact category, abbreviation) pairs.

    Raises:
        ValueError: If a category has no entry in ``ps.IMPACT_CATEGORY_ABBREV`` or
            ``ps.IMPACT_CATEGORY_PLOT_LABELS``.
    """
    categories = [m[2] for m in (methods or cfg.METHODS)]
    missing = [
        c for c in categories if c not in ps.IMPACT_CATEGORY_ABBREV or c not in ps.IMPACT_CATEGORY_PLOT_LABELS
    ]
    if missing:
        raise ValueError(f"impact categories missing from the plot_style tables: {missing}")
    return [(c, ps.IMPACT_CATEGORY_ABBREV[c]) for c in categories]
