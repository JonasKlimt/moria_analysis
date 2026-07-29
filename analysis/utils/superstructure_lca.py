"""Fast scenario LCA driven directly by an Activity-Browser-style scenario difference file.

This module is the *consumer* side of superstructure mode. Given

  * a base ("superstructure") Brightway database (foreground + all additional inventories),
    written once by ``parametrize_inventories(..., superstructure=True)``, and
  * the scenario difference file (SDF) it exported (``;``-delimited CSV, AB layout),

it computes LCA scores + product contribution analysis for every scenario **without** reading
or writing one Brightway database per scenario. One base LCA is factorized a single time; each
scenario is applied as a small ``bw_processing`` overlay datapackage that *replaces* the
affected technosphere/biosphere matrix cells (``sum_inter_duplicates=False``), reusing the base
packages via ``bw2calc``'s ``data_objs`` composition.

It reads the same AB-compatible SDF you would load into Activity Browser alongside the base
database. ``run_superstructure_lca`` overlays a single (foreground) SDF; the paper pipeline uses
``run_superstructure_lca_combined``, which overlays a background *and* a foreground SDF at once
(one factorization per background x foreground combination) -- the same result Activity Browser
produces from the two superstructure files with a "product" combination.

See ``analysis/03_run_superstructure_mode.ipynb`` and ``analysis/04_superstructure_lca.ipynb``.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

import bw2calc as bc
import bw2data as bd
import bw_processing as bwp
from bw2data.backends import ActivityDataset

from simpl_minerals.load.export_scenario_difference import METADATA_COLUMNS

# Technosphere flow types that keep their sign on the diagonal / as avoided burden (no flip).
PRODUCTION_TYPES = {"production", "substitution", "generic production"}


# --------------------------------------------------------------------------
# Reading the scenario difference file
# --------------------------------------------------------------------------


def _parse_key(value: Any) -> tuple[str, str] | None:
    """Parse a ``(database, code)`` key cell from the SDF into a tuple."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None
    if isinstance(value, tuple):
        return value
    parsed = ast.literal_eval(str(value))
    return tuple(parsed)


def load_sdf(path: str | Path) -> pd.DataFrame:
    """Load a ``;``-delimited scenario difference file and parse its key columns.

    Returns the DataFrame with ``from key`` / ``to key`` parsed into ``(database, code)``
    tuples. All columns after ``flow type`` are scenario columns holding absolute amounts.
    """
    df = pd.read_csv(path, sep=";")
    df["from key"] = df["from key"].map(_parse_key)
    df["to key"] = df["to key"].map(_parse_key)
    return df


def scenario_columns(sdf: pd.DataFrame) -> list[str]:
    """Return the scenario column names (everything that is not an SDF metadata column)."""
    return [column for column in sdf.columns if column not in set(METADATA_COLUMNS)]


# --------------------------------------------------------------------------
# Overlay construction
# --------------------------------------------------------------------------


def build_id_mapping(db_names: list[str]) -> dict[tuple[str, str], int]:
    """Map ``(database, code)`` -> Brightway integer id for the given databases."""
    query = (
        ActivityDataset.select(
            ActivityDataset.database, ActivityDataset.code, ActivityDataset.id
        )
        .where(ActivityDataset.database << list(db_names))
        .tuples()
    )
    return {(database, code): id_ for database, code, id_ in query}


def build_overlay(
    sdf: pd.DataFrame,
    scenario_column: str,
    id_mapping: dict[tuple[str, str], int],
    name: str,
) -> bwp.Datapackage:
    """Build an in-memory overlay datapackage that sets each SDF cell to its scenario value.

    Uses the default ``create_datapackage`` (``sum_inter_duplicates=False``), so when this
    overlay is composed **after** the base packages it *replaces* the base matrix cell rather
    than adding to it.
    """
    tech_rows: list[tuple[int, int]] = []
    tech_amounts: list[float] = []
    tech_flips: list[bool] = []
    bio_rows: list[tuple[int, int]] = []
    bio_amounts: list[float] = []

    # Resolve column positions once (itertuples renames columns containing spaces, so index
    # the returned namedtuples positionally).
    amount_pos = sdf.columns.get_loc(scenario_column)
    from_key_pos = sdf.columns.get_loc("from key")
    to_key_pos = sdf.columns.get_loc("to key")
    flow_type_pos = sdf.columns.get_loc("flow type")

    for row in sdf.itertuples(index=False):
        amount = row[amount_pos]
        if amount is None or (isinstance(amount, float) and np.isnan(amount)):
            continue

        from_key = row[from_key_pos]
        to_key = row[to_key_pos]
        flow_type = row[flow_type_pos]

        try:
            row_id = id_mapping[tuple(from_key)]
            col_id = id_mapping[tuple(to_key)]
        except KeyError as exc:
            raise KeyError(
                f"Scenario '{scenario_column}': could not resolve Brightway id for "
                f"{from_key} -> {to_key}. Is the base superstructure database registered "
                f"and passed to build_id_mapping?"
            ) from exc

        if flow_type == "biosphere":
            bio_rows.append((row_id, col_id))
            bio_amounts.append(float(amount))
        else:
            tech_rows.append((row_id, col_id))
            tech_amounts.append(float(amount))
            tech_flips.append(flow_type not in PRODUCTION_TYPES)

    dp = bwp.create_datapackage(name=name)
    if tech_rows:
        dp.add_persistent_vector(
            matrix="technosphere_matrix",
            indices_array=np.array(tech_rows, dtype=bwp.INDICES_DTYPE),
            data_array=np.array(tech_amounts, dtype=float),
            flip_array=np.array(tech_flips, dtype=bool),
            name=f"{name}_technosphere",
        )
    if bio_rows:
        dp.add_persistent_vector(
            matrix="biosphere_matrix",
            indices_array=np.array(bio_rows, dtype=bwp.INDICES_DTYPE),
            data_array=np.array(bio_amounts, dtype=float),
            flip_array=np.zeros(len(bio_rows), dtype=bool),
            name=f"{name}_biosphere",
        )
    return dp


# --------------------------------------------------------------------------
# Contribution analysis (product-grouped, AB-like)
# --------------------------------------------------------------------------


def _contribution_rows(
    lca: bc.LCA,
    contrib_min_share: float,
    contrib_add_other_row: bool,
    activity_product_cache: dict[Any, str],
) -> pd.DataFrame:
    """Product-grouped process contributions above ``contrib_min_share`` of the total score."""
    total_score = float(lca.score)
    scores = np.asarray(lca.characterized_inventory.sum(axis=0)).ravel().astype(float)
    nonzero_mask = scores != 0
    col_indices = np.flatnonzero(nonzero_mask)
    scores = scores[nonzero_mask]

    tech_index = lca.dicts.activity.reversed
    product_score_pairs = []
    for col_idx, score in zip(col_indices, scores):
        activity_key = tech_index[int(col_idx)]
        product = activity_product_cache.get(activity_key)
        if product is None:
            activity = bd.get_activity(activity_key)
            product = activity.get("reference product", activity.get("name", "Unknown"))
            activity_product_cache[activity_key] = product
        product_score_pairs.append((product, float(score)))

    if not product_score_pairs:
        return pd.DataFrame(
            columns=["reference_product", "contribution_score", "contribution_share_pct"]
        )

    contrib = (
        pd.DataFrame(product_score_pairs, columns=["reference_product", "contribution_score"])
        .groupby("reference_product", as_index=False, sort=False)["contribution_score"]
        .sum()
    )

    if total_score:
        contrib["contribution_share_pct"] = contrib["contribution_score"] / total_score * 100.0
    else:
        contrib["contribution_share_pct"] = np.nan

    cutoff_pct = contrib_min_share * 100.0
    keep_mask = contrib["contribution_share_pct"].abs() >= cutoff_pct
    filtered = contrib.loc[keep_mask].copy()
    filtered = filtered.sort_values(
        "contribution_score", key=lambda s: s.abs(), ascending=False
    )

    if contrib_add_other_row:
        other_score = contrib.loc[~keep_mask, "contribution_score"].sum()
        if other_score != 0:
            other_share = other_score / total_score * 100.0 if total_score else np.nan
            filtered = pd.concat(
                [
                    filtered,
                    pd.DataFrame(
                        [
                            {
                                "reference_product": "other",
                                "contribution_score": float(other_score),
                                "contribution_share_pct": (
                                    float(other_share) if not np.isnan(other_share) else np.nan
                                ),
                            }
                        ]
                    ),
                ],
                ignore_index=True,
            )

    return filtered


# --------------------------------------------------------------------------
# Fast per-scenario LCA
# --------------------------------------------------------------------------


def _score_scenario(
    lca: bc.LCA,
    scenario_labels: dict[str, Any],
    fu_names: list[str],
    activity_ids_by_name: dict[str, int],
    methods: list[tuple],
    first_method: tuple,
    contrib_min_share: float,
    contrib_add_other_row: bool,
    activity_product_cache: dict[Any, str],
    rows: list[dict[str, Any]],
    contrib_rows: list[dict[str, Any]],
) -> None:
    """Score one already-built LCA over all functional units x methods, appending result and
    contribution rows. ``scenario_labels`` (e.g. ``{"scenario": x}`` or
    ``{"scenario_bg": b, "scenario_fg": f}``) is merged into every row, so the single- and
    combined-SDF drivers share this loop. The LCA must be built with ``first_method`` and the
    first functional unit, with ``lci()`` already computed.
    """
    current_method = first_method
    for fu_index, fu_name in enumerate(fu_names):
        if fu_index > 0:
            lca.lci(demand={activity_ids_by_name[fu_name]: 1})
        for method in methods:
            if method != current_method:
                lca.switch_method(method)
                current_method = method
            lca.lcia()

            rows.append(
                {**scenario_labels, "functional_unit": fu_name,
                 "impact_category": method[2], "score": lca.score}
            )
            for _, contrib_row in _contribution_rows(
                lca, contrib_min_share, contrib_add_other_row, activity_product_cache
            ).iterrows():
                contrib_rows.append(
                    {**scenario_labels, "functional_unit": fu_name,
                     "impact_category": method[2],
                     "reference_product": contrib_row["reference_product"],
                     "contribution_score": contrib_row["contribution_score"],
                     "contribution_share_pct": contrib_row["contribution_share_pct"]}
                )


def _validate_fus_methods(
    base_db: str, functional_units: list[str], methods: list[tuple]
) -> tuple[dict[str, int], list[str], list[tuple]]:
    """Resolve functional-unit ids and methods for ``base_db``; raise if any are unavailable.

    Both lists must resolve completely. Silently skipping an unregistered method would drop a
    whole impact category from the results with no signal at all -- the mismatch only surfaces
    much later as a category missing from the plots, if at all.
    """
    activity_ids_by_name = {activity["name"]: activity.id for activity in bd.Database(base_db)}
    valid_fu_names = [fu for fu in functional_units if fu in activity_ids_by_name]
    valid_methods = [method for method in methods if tuple(method) in set(bd.methods)]

    missing_fus = [fu for fu in functional_units if fu not in activity_ids_by_name]
    missing_methods = [method for method in methods if tuple(method) not in set(bd.methods)]
    if missing_fus or missing_methods:
        raise ValueError(
            f"Not all functional units / methods are present in project '{bd.projects.current}'.\n"
            f"  missing functional units ({len(missing_fus)}): {missing_fus}\n"
            f"  missing methods ({len(missing_methods)}): {missing_methods}\n"
            "Check the exact tuples against `bd.methods` -- indicator names differ between "
            "LCIA method families (e.g. EF v3.1 water use is 'user deprivation potential "
            "(deprivation-weighted water consumption)', not 'water scarcity footprint')."
        )
    return activity_ids_by_name, valid_fu_names, valid_methods


def run_superstructure_lca(
    project_name: str,
    base_db: str,
    bg_db: str,
    sdf: pd.DataFrame,
    functional_units: list[str],
    methods: list[tuple],
    contrib_min_share: float = 0.01,
    contrib_add_other_row: bool = True,
    biosphere_db: str = "biosphere3",
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run LCA + contribution analysis for every scenario in a single ``sdf`` against ``base_db``.

    One base LCA is factorized once; each scenario is applied as an overlay datapackage that
    replaces the affected matrix cells. A ``"base"`` row (no overlay) is always included.

    Returns ``(results_df, contrib_df)`` with a ``scenario`` column.
    """
    bd.projects.set_current(project_name)
    id_mapping = build_id_mapping([base_db, bg_db, biosphere_db])
    activity_ids_by_name, valid_fu_names, valid_methods = _validate_fus_methods(
        base_db, functional_units, methods
    )

    first_fu = {activity_ids_by_name[valid_fu_names[0]]: 1}
    first_method = valid_methods[0]
    base_lca = bc.LCA(first_fu, first_method)
    base_lca.lci(factorize=True)
    base_packages = list(base_lca.packages)

    # (scenario_label, overlay | None); the base has no overlay.
    scenario_entries: list[tuple[str, bwp.Datapackage | None]] = [("base", None)]
    for idx, scenario in enumerate(scenario_columns(sdf)):
        scenario_entries.append(
            (scenario, build_overlay(sdf, scenario, id_mapping, name=f"scenario_overlay_{idx}"))
        )

    rows: list[dict[str, Any]] = []
    contrib_rows: list[dict[str, Any]] = []
    activity_product_cache: dict[Any, str] = {}

    for scenario_label, overlay in scenario_entries:
        print(f"Scenario: {scenario_label}")
        data_objs = base_packages + ([overlay] if overlay is not None else [])
        lca = bc.LCA(first_fu, first_method, data_objs=data_objs)
        lca.lci(factorize=True)
        _score_scenario(
            lca, {"scenario": scenario_label}, valid_fu_names, activity_ids_by_name,
            valid_methods, first_method, contrib_min_share, contrib_add_other_row,
            activity_product_cache, rows, contrib_rows,
        )

    return pd.DataFrame(rows), pd.DataFrame(contrib_rows)


def net_self_loops(sdf: pd.DataFrame) -> pd.DataFrame:
    """Net self-referential technosphere rows of a (premise) background SDF into production.

    premise lists an activity's self-consumption as a separate ``technosphere`` row with
    ``from key == to key``. Applied with replace semantics, ``build_overlay`` would write
    ``-value`` onto the matrix diagonal, overwriting the activity's +1 production and making the
    technosphere matrix singular (NaN scores). premise's own exporter notes that such a
    "self-loop technosphere exchange nets against the diagonal production exchange and should
    stay represented as a production row"; this reproduces that: each self-referential
    technosphere row becomes a ``production`` entry with value
    ``reference_production (=1) - self_consumption`` so the correct net lands on the diagonal.

    Assumes reference production 1 and that such activities have no separate production row in
    the SDF (both true for premise markets). A no-op on foreground SDFs, which carry no
    self-referential technosphere rows.
    """
    sdf = sdf.copy()
    scenario_cols = scenario_columns(sdf)
    mask = (sdf["from key"] == sdf["to key"]) & (sdf["flow type"] == "technosphere")
    sdf.loc[mask, scenario_cols] = 1.0 - sdf.loc[mask, scenario_cols].astype(float)
    sdf.loc[mask, "flow type"] = "production"
    return sdf


def run_superstructure_lca_combined(
    project_name: str,
    base_db: str,
    bg_db: str,
    fg_sdf: pd.DataFrame,
    bg_sdf: pd.DataFrame,
    functional_units: list[str],
    methods: list[tuple],
    combinations: list[tuple[str | None, str | None]] | None = None,
    contrib_min_share: float = 0.01,
    contrib_add_other_row: bool = True,
    biosphere_db: str = "biosphere3",
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run LCA + contributions over background x foreground scenario combinations.

    Overlays a background SDF (``bg_db`` cells) and a foreground SDF (``base_db`` cells) on one
    factorized base LCA. The two overlays touch disjoint matrix columns, so they compose without
    conflict. ``combinations`` is a list of ``(background_scenario, foreground_scenario)`` pairs;
    ``None`` on either side keeps that layer's base values (so ``(bg, None)`` is the
    background-only baseline). Defaults to the full product of every background column x
    ``[None] + foreground columns``.

    The background SDF is passed through :func:`net_self_loops` first (premise self-loop fix).
    Returns ``(results_df, contrib_df)`` with ``scenario_bg`` / ``scenario_fg`` columns.
    """
    bd.projects.set_current(project_name)
    bg_sdf = net_self_loops(bg_sdf)

    id_mapping = build_id_mapping([base_db, bg_db, biosphere_db])
    activity_ids_by_name, valid_fu_names, valid_methods = _validate_fus_methods(
        base_db, functional_units, methods
    )

    first_fu = {activity_ids_by_name[valid_fu_names[0]]: 1}
    first_method = valid_methods[0]
    base_lca = bc.LCA(first_fu, first_method)
    base_lca.lci(factorize=True)
    base_packages = list(base_lca.packages)

    if combinations is None:
        combinations = [
            (bg_col, fg_col)
            for bg_col in scenario_columns(bg_sdf)
            for fg_col in [None] + scenario_columns(fg_sdf)
        ]

    # Build each needed overlay once and reuse it across combinations.
    overlay_cache: dict[tuple[str, str], bwp.Datapackage] = {}

    def overlay_for(layer: str, sdf: pd.DataFrame, column: str | None):
        if column is None:
            return None
        if (layer, column) not in overlay_cache:
            overlay_cache[(layer, column)] = build_overlay(
                sdf, column, id_mapping, name=f"{layer}::{column}"
            )
        return overlay_cache[(layer, column)]

    rows: list[dict[str, Any]] = []
    contrib_rows: list[dict[str, Any]] = []
    activity_product_cache: dict[Any, str] = {}

    for bg_col, fg_col in combinations:
        print(f"background={bg_col!r}  foreground={fg_col!r}")
        overlays = [
            ov for ov in (overlay_for("bg", bg_sdf, bg_col), overlay_for("fg", fg_sdf, fg_col))
            if ov is not None
        ]
        lca = bc.LCA(first_fu, first_method, data_objs=base_packages + overlays)
        lca.lci(factorize=True)
        _score_scenario(
            lca, {"scenario_bg": bg_col, "scenario_fg": fg_col}, valid_fu_names,
            activity_ids_by_name, valid_methods, first_method, contrib_min_share,
            contrib_add_other_row, activity_product_cache, rows, contrib_rows,
        )

    return pd.DataFrame(rows), pd.DataFrame(contrib_rows)
