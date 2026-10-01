"""Fast scenario LCA driven directly by an Activity-Browser-style scenario difference file.

This module is the *consumer* side of superstructure mode. Given

  * a base ("superstructure") Brightway database (foreground + all additional inventories),
    written once by ``parametrize_inventories(..., superstructure=True)``, and
  * the scenario difference file (SDF) it exported (``;``-delimited CSV, AB layout),

it computes LCA scores + a first-tier contribution analysis for every scenario **without**
reading or writing one Brightway database per scenario. One base LCA is factorized a single
time; each scenario is applied as a small ``bw_processing`` overlay datapackage that *replaces*
the affected technosphere/biosphere matrix cells (``sum_inter_duplicates=False``), reusing the
base packages via ``bw2calc``'s ``data_objs`` composition.

It reads the same AB-compatible SDF you would load into Activity Browser alongside the base
database. ``run_superstructure_lca_combined`` overlays a background *and* a foreground SDF at
once (one factorization per background x foreground combination) -- the same result Activity
Browser produces from the two superstructure files with a "product" combination.

Contributions are **first-tier with an aggregated foreground** (van der Meide et al. 2025): all
Lai-inventory activities in a functional unit's supply chain form one "box", and every exchange
crossing the box boundary is one contribution -- a technosphere input valued at its supplier's
cradle-to-gate unit impact, or a direct biosphere flow valued at its characterisation factor.
The simpl_minerals additional inventories (on-site renewables, bioleaching, ...) sit outside the
box, so each appears as a single input. See the README section "Contribution analysis".

See ``analysis/03_run_simpl_minerals.ipynb`` and ``analysis/04_superstructure_lca.ipynb``.
"""

from __future__ import annotations

import ast
import warnings
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import scipy.sparse as sp

import bw2calc as bc
import bw2data as bd
import bw_processing as bwp
from bw2data.backends import ActivityDataset

from simpl_minerals.extract.extract_additional_lcis import ADDITIONAL_LCI_PATH
from simpl_minerals.load.export_scenario_difference import METADATA_COLUMNS

try:  # same solver bw2calc uses; it caches the factorisation of A^T across methods
    from pypardiso import spsolve
except ImportError:  # pragma: no cover
    from scipy.sparse.linalg import spsolve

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
# First-tier contribution analysis (aggregated foreground "box")
# --------------------------------------------------------------------------

# exchange_type codes used while collecting rows; mapped to strings when the frame is built.
_TECHNOSPHERE, _BIOSPHERE, _OTHER = 0, 1, 2
EXCHANGE_TYPES = {_TECHNOSPHERE: "technosphere", _BIOSPHERE: "biosphere", _OTHER: "other"}

CONTRIBUTION_COLUMNS = [
    "scenario_bg", "scenario_fg", "functional_unit", "impact_category",
    "consumer", "consumer_product", "consumer_location", "consumer_supply",
    "exchange_type", "input_name", "reference_product", "input_location",
    "contribution_score", "contribution_share_pct",
]


def _additional_inventory_names() -> set[str] | None:
    """Activity names defined in simpl_minerals' additional-inventories workbook, or ``None`` if
    the workbook cannot be read (e.g. locked while open in Excel)."""
    try:
        sheets = pd.read_excel(ADDITIONAL_LCI_PATH, header=None, sheet_name=None)
    except OSError as exc:
        warnings.warn(f"Could not read {ADDITIONAL_LCI_PATH} ({exc}); skipping the check that "
                      "every out-of-box activity is an additional inventory.", stacklevel=3)
        return None
    names = set()
    for sheet in sheets.values():
        for row in sheet.itertuples(index=False):
            if len(row) > 1 and str(row[0]).strip() == "Activity":
                names.add(str(row[1]).strip())
    return names


def build_box_ids(base_db: str, fg_db: str) -> set[int]:
    """Ids of the ``base_db`` activities that form the foreground box.

    The box is every ``base_db`` activity that also exists in ``fg_db`` (the Lai inventories as
    imported by notebook 02), matched on (name, reference product, location) because the
    superstructure export re-codes activities. Everything else in ``base_db`` must be a
    simpl_minerals additional inventory -- those stay outside the box so a lever technology
    shows up as one boundary input. Anything else raises (when the workbook is readable): e.g. a
    Lai activity renamed after notebook 02 would silently fall out of the box. A background
    activity buying from the box is caught separately by the closure check in
    :func:`_score_scenario`.
    """
    fg_keys = {
        (a["name"], a.get("reference product"), a.get("location")) for a in bd.Database(fg_db)
    }
    box_ids, outside = set(), []
    for activity in bd.Database(base_db):
        key = (activity["name"], activity.get("reference product"), activity.get("location"))
        if key in fg_keys:
            box_ids.add(activity.id)
        else:
            outside.append(activity["name"])
    print(f"Contribution box: {len(box_ids)} foreground activities; outside the box "
          f"({len(outside)}): {sorted(set(outside))}")
    additional = _additional_inventory_names()
    unknown = sorted(set(outside) - additional) if additional is not None else []
    if unknown:
        raise ValueError(
            f"{len(unknown)} activities in '{base_db}' are neither in the foreground database "
            f"'{fg_db}' nor simpl_minerals additional inventories: {unknown}"
        )
    return box_ids


class _BoxIndex:
    """Matrix positions of the box for one LCA's index dictionaries (identical across
    scenarios, since overlays only replace existing cells)."""

    def __init__(self, lca: bc.LCA, box_ids: set[int]):
        activity, product = lca.dicts.activity, lca.dicts.product
        self.cols = np.array(sorted(activity[i] for i in box_ids if i in activity), dtype=int)
        self.rows_in_box = np.zeros(len(product), dtype=bool)
        self.rows_in_box[[product[i] for i in box_ids if i in product]] = True


def _method_vectors(lca: bc.LCA, methods: list[tuple]) -> dict[tuple, tuple[np.ndarray, ...]]:
    """Per method: (h, cf, lam) for the scenario currently loaded in ``lca``.

    ``h`` is the direct characterised impact per activity (column sums of C.B), ``cf`` the
    characterisation factor per biosphere row and ``lam`` the cradle-to-gate impact of one unit
    of every product, from one transposed solve  A^T lam = h  (lam = c B A^-1). A^T is the same
    for every method, so the solver reuses its factorisation after the first one.
    """
    a_t = lca.technosphere_matrix.T.tocsr()
    vectors = {}
    for method in methods:
        lca.switch_method(method)
        characterized_bio = lca.characterization_matrix @ lca.biosphere_matrix
        h = np.asarray(characterized_bio.sum(axis=0)).ravel()
        cf = lca.characterization_matrix.diagonal().copy()
        vectors[method] = (h, cf, np.asarray(spsolve(a_t, h)).ravel())
    return vectors


def _boundary_exchanges(
    tech_csc: sp.csc_matrix, bio_csc: sp.csc_matrix, supply: np.ndarray, box: _BoxIndex
) -> tuple[np.ndarray, ...]:
    """Method-independent part of the first tier for one functional unit.

    Returns the box columns actually used (``cols``) and, for every exchange crossing the box
    boundary, its consumer (position in ``cols``), matrix row and scaled amount -- first for
    technosphere, then for biosphere exchanges. Scaled amount = exchange amount x supply of the
    consuming box activity. Technosphere inputs are stored as positive quantities (matrix sign
    flipped), so outputs such as substitution credits come out negative. Exchanges between box
    activities are internal and skipped.
    """
    cols = box.cols[supply[box.cols] != 0]
    col_supply = supply[cols]

    tech = tech_csc[:, cols].tocoo()
    crossing = ~box.rows_in_box[tech.row]
    tech_consumer = tech.col[crossing]
    tech_row = tech.row[crossing]
    tech_amount = -tech.data[crossing] * col_supply[tech_consumer]

    bio = bio_csc[:, cols].tocoo()
    bio_amount = bio.data * col_supply[bio.col]
    return cols, tech_consumer, tech_row, tech_amount, bio.col, bio.row, bio_amount


def _apply_cutoff(
    total_score: float,
    consumer: np.ndarray,
    exchange_type: np.ndarray,
    input_row: np.ndarray,
    score: np.ndarray,
    contrib_min_share: float,
    contrib_add_other_row: bool,
) -> tuple[np.ndarray, ...]:
    """Keep rows with |share| >= ``contrib_min_share`` of the FU total and fold the rest into one
    "other" row per consumer, so every consumer subtotal -- and the grand total -- stays exact."""
    def shares(values: np.ndarray) -> np.ndarray:
        return values / total_score * 100.0 if total_score else np.full(len(values), np.nan)

    share = shares(score)
    keep = np.abs(share) >= contrib_min_share * 100.0
    parts = [consumer[keep], exchange_type[keep], input_row[keep], score[keep], share[keep]]
    if contrib_add_other_row and not keep.all():
        other_consumers, inverse = np.unique(consumer[~keep], return_inverse=True)
        other_score = np.bincount(inverse, weights=score[~keep])
        nonzero = other_score != 0
        other_consumers, other_score = other_consumers[nonzero], other_score[nonzero]
        n = len(other_consumers)
        extra = [other_consumers, np.full(n, _OTHER), np.full(n, -1), other_score,
                 shares(other_score)]
        parts = [np.concatenate([a, b]) for a, b in zip(parts, extra)]
    return tuple(parts)


# --------------------------------------------------------------------------
# Fast per-scenario LCA
# --------------------------------------------------------------------------


def _score_scenario(
    lca: bc.LCA,
    fu_keys: list[tuple[str, str]],
    activity_ids_by_key: dict[tuple[str, str], int],
    methods: list[tuple],
    box: _BoxIndex,
    contrib_min_share: float,
    contrib_add_other_row: bool,
) -> tuple[list[tuple], dict[str, np.ndarray]]:
    """Score one already-built LCA (``lci()`` computed) over all functional units x methods.

    Returns ``(scores, contributions)``: ``scores`` is a list of (fu index, method index, score)
    and ``contributions`` a dict of equal-length arrays (fu/method index, consumer activity id,
    consumer supply, exchange type code, input matrix row, score, share), one entry per
    first-tier row after the cutoff. Integer ids are resolved to names once, at the end of the
    run, in :func:`_contribution_frame`.

    The score is ``h . s`` (direct impact of every activity times its supply), i.e. exactly
    ``lca.score``. The first-tier rows must add up to it (closure check), which holds because
    the background never buys from the box.
    """
    vectors = _method_vectors(lca, methods)
    tech_csc = lca.technosphere_matrix.tocsc()
    bio_csc = lca.biosphere_matrix.tocsc()
    reversed_activity = lca.dicts.activity.reversed
    activity_ids = np.array([reversed_activity[i] for i in range(len(reversed_activity))],
                            dtype=np.int64)

    scores: list[tuple] = []
    chunks: dict[str, list[np.ndarray]] = {key: [] for key in (
        "fu", "method", "consumer_id", "consumer_supply", "exchange_type", "input_row",
        "score", "share")}

    for fu_index, fu_key in enumerate(fu_keys):
        lca.lci(demand={activity_ids_by_key[fu_key]: 1})
        supply = lca.supply_array
        cols, t_cons, t_row, t_amount, b_cons, b_row, b_amount = _boundary_exchanges(
            tech_csc, bio_csc, supply, box
        )
        consumer = np.concatenate([t_cons, b_cons])
        exchange_type = np.concatenate([np.full(len(t_cons), _TECHNOSPHERE),
                                        np.full(len(b_cons), _BIOSPHERE)])
        input_row = np.concatenate([t_row, b_row])

        for method_index, method in enumerate(methods):
            h, cf, lam = vectors[method]
            total = float(h @ supply)
            score = np.concatenate([t_amount * lam[t_row], b_amount * cf[b_row]])

            tolerance = 1e-6 * max(abs(total), float(np.abs(score).sum()), 1e-30)
            if not np.isfinite(total) or abs(score.sum() - total) > tolerance:
                raise RuntimeError(
                    f"First-tier contributions do not close for {fu_key} / {method}: "
                    f"sum {score.sum()!r} vs score {total!r}. Does a background activity "
                    "consume a foreground (box) activity?"
                )
            scores.append((fu_index, method_index, total))

            nonzero = score != 0
            k_cons, k_type, k_row, k_score, k_share = _apply_cutoff(
                total, consumer[nonzero], exchange_type[nonzero], input_row[nonzero],
                score[nonzero], contrib_min_share, contrib_add_other_row,
            )
            n = len(k_score)
            chunks["fu"].append(np.full(n, fu_index))
            chunks["method"].append(np.full(n, method_index))
            chunks["consumer_id"].append(activity_ids[cols[k_cons]])
            chunks["consumer_supply"].append(supply[cols[k_cons]])
            chunks["exchange_type"].append(k_type)
            chunks["input_row"].append(k_row)
            chunks["score"].append(k_score)
            chunks["share"].append(k_share)

    contributions = {key: np.concatenate(parts) for key, parts in chunks.items()}
    return scores, contributions


def _node_metadata(ids: np.ndarray, biosphere: bool = False) -> dict[int, tuple[str, str, str]]:
    """(name, reference product, location) per technosphere node id, or
    (name, "", "compartment::subcompartment") per biosphere flow id."""
    metadata = {}
    for node_id in np.unique(ids):
        node = bd.get_node(id=int(node_id))
        if biosphere:
            metadata[int(node_id)] = (node.get("name", ""), "",
                                      "::".join(node.get("categories", ())))
        else:
            metadata[int(node_id)] = (node.get("name", ""), node.get("reference product", ""),
                                      node.get("location", ""))
    return metadata


def _contribution_frame(
    parts: list[dict[str, Any]], fu_labels: list[str], methods: list[tuple]
) -> pd.DataFrame:
    """Build the contributions table (``CONTRIBUTION_COLUMNS``) from the per-scenario arrays.

    ``input_row`` is a technosphere-matrix row (a product) for technosphere rows and a
    biosphere-matrix row (a flow) for biosphere rows; both are turned into node ids with the
    LCA's index dictionaries, and names are looked up once for the whole run. Text columns are
    categorical to keep the (multi-million-row) table small in memory and on disk.
    """
    frames = []
    for part in parts:
        c = part["contributions"]
        is_tech = c["exchange_type"] == _TECHNOSPHERE
        is_bio = c["exchange_type"] == _BIOSPHERE
        input_id = np.full(len(c["score"]), -1, dtype=np.int64)
        input_id[is_tech] = part["product_ids"][c["input_row"][is_tech]]
        input_id[is_bio] = part["flow_ids"][c["input_row"][is_bio]]
        frames.append(pd.DataFrame({
            "scenario_bg": part["scenario_bg"],
            "scenario_fg": part["scenario_fg"],
            "fu": c["fu"].astype(np.int32),
            "method": c["method"].astype(np.int32),
            "consumer_id": c["consumer_id"].astype(np.int64),
            "consumer_supply": c["consumer_supply"].astype(float),
            "exchange_type": c["exchange_type"].astype(np.int8),
            "input_id": input_id,
            "contribution_score": c["score"].astype(float),
            "contribution_share_pct": c["share"].astype(float),
        }))
    df = pd.concat(frames, ignore_index=True)

    tech_mask = (df["exchange_type"] == _TECHNOSPHERE).to_numpy()
    bio_mask = (df["exchange_type"] == _BIOSPHERE).to_numpy()
    consumer_meta = _node_metadata(df["consumer_id"].to_numpy())
    tech_meta = _node_metadata(df.loc[tech_mask, "input_id"].to_numpy())
    bio_meta = _node_metadata(df.loc[bio_mask, "input_id"].to_numpy(), biosphere=True)

    def lookup(meta: dict, ids: pd.Series, field: int) -> pd.Series:
        return ids.map({key: value[field] for key, value in meta.items()})

    out = pd.DataFrame({
        "scenario_bg": df["scenario_bg"],
        "scenario_fg": df["scenario_fg"],
        "functional_unit": df["fu"].map(dict(enumerate(fu_labels))),
        "impact_category": df["method"].map({i: m[2] for i, m in enumerate(methods)}),
        "consumer": lookup(consumer_meta, df["consumer_id"], 0),
        "consumer_product": lookup(consumer_meta, df["consumer_id"], 1),
        "consumer_location": lookup(consumer_meta, df["consumer_id"], 2),
        "consumer_supply": df["consumer_supply"],
        "exchange_type": df["exchange_type"].map(EXCHANGE_TYPES),
    })
    for field, column in enumerate(("input_name", "reference_product", "input_location")):
        values = pd.Series("", index=df.index, dtype=object)
        values[tech_mask] = lookup(tech_meta, df.loc[tech_mask, "input_id"], field)
        values[bio_mask] = lookup(bio_meta, df.loc[bio_mask, "input_id"], field)
        if column == "input_name":
            values[~tech_mask & ~bio_mask] = "other"
        out[column] = values
    out["contribution_score"] = df["contribution_score"]
    out["contribution_share_pct"] = df["contribution_share_pct"]

    for column in CONTRIBUTION_COLUMNS:
        if out[column].dtype == object:
            out[column] = out[column].astype("category")
    return out[CONTRIBUTION_COLUMNS]


def _build_fu_labels(fu_keys: list[tuple[str, str]]) -> dict[tuple[str, str], str]:
    """Map each (name, reference product) functional-unit key to a display label for the
    "functional_unit" column of the results/contribution CSVs.

    Almost every dataset name is unique among the functional units actually run, so its label is
    just that name. The rare name shared by two different activities (e.g. a multi-output mine
    allocated once per output metal -- see module docstring) would otherwise produce two result
    rows with an identical, now-ambiguous "functional_unit" value; those get their reference
    product appended so they stay distinguishable in the output.
    """
    name_counts = Counter(name for name, _ in fu_keys)
    return {
        (name, ref_product): name if name_counts[name] == 1 else f"{name} ({ref_product})"
        for name, ref_product in fu_keys
    }


def _validate_fus_methods(
    base_db: str, functional_units: list[tuple[str, str]], methods: list[tuple]
) -> tuple[dict[tuple[str, str], int], list[tuple[str, str]], list[tuple]]:
    """Resolve functional-unit ids and methods for ``base_db``; raise if any are unavailable.

    ``functional_units`` are (activity name, reference product) pairs, not names alone: a
    handful of dataset names in the foreground database are shared by two genuinely different
    activities (e.g. a multi-output mine allocated once per output metal), so resolving by name
    alone would silently pick an arbitrary one of them.

    Both lists must resolve completely. Silently skipping an unregistered method would drop a
    whole impact category from the results with no signal at all -- the mismatch only surfaces
    much later as a category missing from the plots, if at all.
    """
    activity_ids_by_key = {
        (activity["name"], activity.get("reference product")): activity.id
        for activity in bd.Database(base_db)
    }
    functional_units = [tuple(fu) for fu in functional_units]
    valid_fu_keys = [fu for fu in functional_units if fu in activity_ids_by_key]
    valid_methods = [method for method in methods if tuple(method) in set(bd.methods)]

    missing_fus = [fu for fu in functional_units if fu not in activity_ids_by_key]
    missing_methods = [method for method in methods if tuple(method) not in set(bd.methods)]
    if missing_fus or missing_methods:
        raise ValueError(
            f"Not all functional units / methods are present in project '{bd.projects.current}'.\n"
            f"  missing functional units ({len(missing_fus)}): {missing_fus}\n"
            f"  missing methods ({len(missing_methods)}): {missing_methods}\n"
            "Functional units are (name, reference product) pairs -- check both against the "
            "activity, not just the name. Check method tuples against `bd.methods` -- indicator "
            "names differ between LCIA method families (e.g. EF v3.1 water use is 'user "
            "deprivation potential (deprivation-weighted water consumption)', not 'water "
            "scarcity footprint')."
        )
    return activity_ids_by_key, valid_fu_keys, valid_methods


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
    fg_db: str,
    fg_sdf: pd.DataFrame,
    bg_sdf: pd.DataFrame,
    functional_units: list[tuple[str, str]],
    methods: list[tuple],
    combinations: list[tuple[str | None, str | None]] | None = None,
    contrib_min_share: float = 0.01,
    contrib_add_other_row: bool = True,
    biosphere_db: str = "biosphere3",
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run LCA + first-tier contributions over background x foreground scenario combinations.

    ``functional_units`` are (activity name, reference product) pairs -- see
    :func:`_validate_fus_methods` for why the pair, not the name alone, is required.

    Overlays a background SDF (``bg_db`` cells) and a foreground SDF (``base_db`` cells) on one
    factorized base LCA. The two overlays touch disjoint matrix columns, so they compose without
    conflict. ``combinations`` is a list of ``(background_scenario, foreground_scenario)`` pairs;
    ``None`` on either side keeps that layer's base values (so ``(bg, None)`` is the
    background-only baseline). Defaults to the full product of every background column x
    ``[None] + foreground columns``.

    ``fg_db`` is the foreground database the superstructure base was built from; its activities
    define the contribution "box" (see :func:`build_box_ids`). The background SDF is passed
    through :func:`net_self_loops` first (premise self-loop fix).

    Returns ``(results_df, contrib_df)`` with ``scenario_bg`` / ``scenario_fg`` columns;
    ``contrib_df`` has the columns in ``CONTRIBUTION_COLUMNS``, one row per (functional unit,
    impact category, consuming box activity, boundary input or elementary flow) above
    ``contrib_min_share`` of the total, plus one "other" row per consumer for the remainder.
    """
    bd.projects.set_current(project_name)
    bg_sdf = net_self_loops(bg_sdf)

    id_mapping = build_id_mapping([base_db, bg_db, biosphere_db])
    activity_ids_by_key, valid_fu_keys, valid_methods = _validate_fus_methods(
        base_db, functional_units, methods
    )
    fu_labels = _build_fu_labels(valid_fu_keys)
    box_ids = build_box_ids(base_db, fg_db)

    first_fu = {activity_ids_by_key[valid_fu_keys[0]]: 1}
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
    contrib_parts: list[dict[str, Any]] = []

    for bg_col, fg_col in combinations:
        print(f"background={bg_col!r}  foreground={fg_col!r}")
        overlays = [
            ov for ov in (overlay_for("bg", bg_sdf, bg_col), overlay_for("fg", fg_sdf, fg_col))
            if ov is not None
        ]
        lca = bc.LCA(first_fu, first_method, data_objs=base_packages + overlays)
        lca.lci(factorize=True)
        scores, contributions = _score_scenario(
            lca, valid_fu_keys, activity_ids_by_key, valid_methods, _BoxIndex(lca, box_ids),
            contrib_min_share, contrib_add_other_row,
        )
        rows.extend(
            {"scenario_bg": bg_col, "scenario_fg": fg_col,
             "functional_unit": fu_labels[valid_fu_keys[fu_index]],
             "impact_category": valid_methods[method_index][2], "score": score}
            for fu_index, method_index, score in scores
        )
        product_rev, flow_rev = lca.dicts.product.reversed, lca.dicts.biosphere.reversed
        contrib_parts.append({
            "scenario_bg": bg_col, "scenario_fg": fg_col, "contributions": contributions,
            "product_ids": np.array([product_rev[i] for i in range(len(product_rev))],
                                    dtype=np.int64),
            "flow_ids": np.array([flow_rev[i] for i in range(len(flow_rev))], dtype=np.int64),
        })

    contrib_df = _contribution_frame(
        contrib_parts, [fu_labels[key] for key in valid_fu_keys], valid_methods
    )
    return pd.DataFrame(rows), contrib_df
