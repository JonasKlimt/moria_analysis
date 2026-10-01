"""Shared helpers of the LCA result figures: functional units, scenarios and impact categories.

The figures themselves live in one module per plot type, both used by
``analysis/05b_plot_route_contributions.ipynb``:

- ``utils/plot_contribution.py``: first-tier contribution timeseries, per impact category.
- ``utils/plot_parameter_effects.py``: 2050 parameter effects across impact categories.

Style, canvas sizes, colours and label tables live in ``utils/plot_style.py``; functional-unit
selections in ``config.py``.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as cfg
from utils import plot_style as ps
from utils.extract_market_activity_names import flatten_functional_units, load_market_activity_names
from utils.superstructure_lca import _build_fu_labels


# --------------------------------------------------------------------------------------------
# Functional units and scenarios
# --------------------------------------------------------------------------------------------
def resolve_contribution_fus(fus: list[dict] | None = None, yml_path: Path | None = None) -> pd.DataFrame:
    """Check each FU against the market-activity yaml and return one row per FU with its CSV label.

    Every entry must name a top-level market that lists the exact (name, reference_product) pair.
    Columns: market, commodity, name, reference_product, label, route (0/1 within the commodity),
    csv_label.
    """
    fus = fus if fus is not None else cfg.FUS_CONTRIBUTION
    yml = load_market_activity_names(yml_path)
    # notebook 4 runs every (name, reference product) pair in the yaml, labelled like this
    csv_labels = _build_fu_labels(flatten_functional_units(yml))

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


def resolve_contribution_fus_all(
    markets: list[str] | None = None, yml_path: Path | None = None
) -> pd.DataFrame:
    """Every production route of the requested markets, one row per route, in yaml order.

    Same columns as ``resolve_contribution_fus`` (market, commodity, name, reference_product,
    label, route, csv_label), so both frames feed the same figure helpers. ``label`` is the full
    activity name -- unlike ``cfg.FUS_CONTRIBUTION`` these routes carry no hand-written short label.

    The "<commodity> global market" activity is left out of its own market: it is the weighted
    average of the routes listed below it, not a route (same rule as ``route_functional_units``).
    Only pairs that notebook 4 actually ran (``flatten_functional_units``) are kept. ``markets``
    defaults to every market in the yaml.
    """
    yml = load_market_activity_names(yml_path)
    markets = list(yml) if markets is None else list(markets)
    unknown = [m for m in markets if m not in yml]
    if unknown:
        raise ValueError(f"markets not found in the yaml: {unknown}")
    # notebook 4 runs every (name, reference product) pair in the yaml, labelled like this
    csv_labels = _build_fu_labels(flatten_functional_units(yml))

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


def pa_background(year: int) -> str:
    """Background scenario string of the SSP2-NDC pathway in ``year``.

    Args:
        year: Scenario year.

    Returns:
        The scenario name as premise writes it, e.g. "remind - SSP2-NDC - 2050".
    """
    return f"remind - SSP2-NDC - {year}"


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
