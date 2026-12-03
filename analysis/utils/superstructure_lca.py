"""Fast scenario LCA and first-tier contributions from Activity-Browser-style scenario difference files.

One base LCA of the superstructure database is factorised once and every background x foreground
scenario is applied as a small ``bw_processing`` overlay, so no database is written per scenario.
Inputs are the two SDFs written by notebooks 01 and 03; the results and contributions go to
``config.RESULTS_TOTAL_CSV`` and ``config.RESULTS_CONTRIB_PARQUET`` (notebook 04); the maths is in
the README section "Contribution analysis".
"""

from __future__ import annotations

import ast
import warnings
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import scipy.sparse as sp
from scipy.sparse.linalg import SuperLU, splu

import bw2calc as bc
import bw2data as bd
import bw_processing as bwp
from bw2data.backends import ActivityDataset

from moria.extract.extract_additional_lcis import (
    ADDITIONAL_LCI_PATH,
    MULTIFUNCTIONALITY_OPTIONS,
)
from moria.load.export_scenario_difference import METADATA_COLUMNS

try:  # same solver bw2calc uses; it caches the factorisation of A^T across methods
    from pypardiso import spsolve
except ImportError:  # pragma: no cover
    from scipy.sparse.linalg import spsolve

INDEX_DICTS = (
    "activity",
    "product",
    "biosphere",
)  # index dictionaries that must not change per scenario
NODE_QUERY_CHUNK = 500  # ids per database query when looking up node names

# Technosphere flow types that keep their sign on the diagonal / as avoided burden (no flip).
PRODUCTION_TYPES = {"production", "substitution", "generic production"}

# Copies that moria handlers create (e.g. "biobased reductant" heat datasets).
HANDLER_CREATED_TERMS = ("bio-based coke",)


# --------------------------------------------------------------------------
# Reading the scenario difference file
# --------------------------------------------------------------------------


def _parse_key(value: Any) -> tuple[str, str] | None:
    """Parse a ``(database, code)`` key cell from the SDF into a tuple.

    Args:
        value: Cell text such as "('db', 'code')", or a missing value.

    Returns:
        The key, or None if the cell is missing.
    """
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None
    return tuple(ast.literal_eval(str(value)))


def load_sdf(path: str | Path) -> pd.DataFrame:
    """Load a ``;``-delimited scenario difference file and parse its key columns.

    Args:
        path: The SDF.

    Returns:
        The frame with ``from key`` / ``to key`` as ``(database, code)`` tuples. All columns after
        ``flow type`` are scenario columns holding absolute amounts.
    """
    df = pd.read_csv(path, sep=";")
    df["from key"] = df["from key"].map(_parse_key)
    df["to key"] = df["to key"].map(_parse_key)
    return df


def scenario_columns(sdf: pd.DataFrame) -> list[str]:
    """Scenario column names of an SDF.

    Args:
        sdf: Frame as returned by ``load_sdf``.

    Returns:
        Every column that is not an SDF metadata column.
    """
    return [column for column in sdf.columns if column not in set(METADATA_COLUMNS)]


# --------------------------------------------------------------------------
# Overlay construction
# --------------------------------------------------------------------------


def build_id_mapping(db_names: list[str]) -> dict[tuple[str, str], int]:
    """Map ``(database, code)`` to the Brightway integer id.

    Args:
        db_names: Databases to include.

    Returns:
        The id of every activity of those databases.
    """
    query = (
        ActivityDataset.select(ActivityDataset.database, ActivityDataset.code, ActivityDataset.id)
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

    It uses ``sum_inter_duplicates=False``, so composed **after** the base packages it *replaces*
    the base matrix cell rather than adding to it.

    Args:
        sdf: Frame as returned by ``load_sdf``.
        scenario_column: Scenario column holding the amounts.
        id_mapping: Result of ``build_id_mapping``.
        name: Name of the datapackage.

    Returns:
        The overlay, with a technosphere and a biosphere vector where rows exist.

    Raises:
        KeyError: If a key of the SDF is not in ``id_mapping``.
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
            row_id = id_mapping[from_key]
            col_id = id_mapping[to_key]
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
EXCHANGE_TYPES = {
    _TECHNOSPHERE: "technosphere",
    _BIOSPHERE: "biosphere",
    _OTHER: "other",
}

CONTRIBUTION_COLUMNS = [
    "scenario_bg",
    "scenario_fg",
    "functional_unit",
    "impact_category",
    "consumer",
    "consumer_product",
    "consumer_location",
    "consumer_supply",
    "exchange_type",
    "input_name",
    "reference_product",
    "input_location",
    "contribution_score",
    "contribution_share_pct",
]


def _additional_inventory_names() -> set[str] | None:
    """Activity names defined in moria' additional-inventories workbook.

    Returns:
        The names, or None if the workbook cannot be read (e.g. locked while open in Excel).
    """
    try:
        sheets = pd.read_excel(ADDITIONAL_LCI_PATH, header=None, sheet_name=None)
    except OSError as exc:
        warnings.warn(
            f"Could not read {ADDITIONAL_LCI_PATH} ({exc}); skipping the check that "
            "every out-of-box activity is an additional inventory.",
            stacklevel=3,
        )
        return None
    names = set()
    for sheet in sheets.values():
        for row in sheet.itertuples(index=False):
            if len(row) > 1 and str(row[0]).strip() == "Activity":
                name = str(row[1]).strip()
                # moria strips the multifunctionality tag from the dataset names it writes
                for option in MULTIFUNCTIONALITY_OPTIONS:
                    name = name.removesuffix(f" ({option})")
                names.add(name)
    return names


def _activity_rows(db_name: str) -> Iterator[tuple[int, dict[str, Any]]]:
    """Yield (id, data) of every activity of a database without building ``Activity`` objects.

    Args:
        db_name: Database name.

    Yields:
        The Brightway id and the data dict of each activity.
    """
    query = ActivityDataset.select(ActivityDataset.id, ActivityDataset.data).where(
        ActivityDataset.database == db_name
    )
    for row in query.tuples():
        yield row


def _box_key(data: dict[str, Any]) -> tuple[str, str | None, str | None]:
    """Matching key of an activity: (name, reference product, location)."""
    return data["name"], data.get("reference product"), data.get("location")


def build_box_ids(base_db: str, fg_db: str) -> set[int]:
    """Ids of the ``base_db`` activities that form the foreground box.

    The box is every ``base_db`` activity that also exists in ``fg_db`` (matched on name, reference
    product, location, as the superstructure export re-codes activities). Everything else must be a
    moria additional inventory, which stays outside so a lever technology is one input.

    Args:
        base_db: The superstructure database.
        fg_db: The foreground database of the Lai inventories.

    Returns:
        The Brightway ids of the box activities.

    Raises:
        ValueError: If an activity outside the box is not an additional inventory (checked only when
            the workbook is readable), e.g. a Lai activity renamed after notebook 02.
    """
    fg_keys = {_box_key(data) for _, data in _activity_rows(fg_db)}
    box_ids, outside = set(), []
    for activity_id, data in _activity_rows(base_db):
        if _box_key(data) in fg_keys:
            box_ids.add(activity_id)
        else:
            outside.append(data["name"])
    print(
        f"Contribution box: {len(box_ids)} foreground activities; outside the box "
        f"({len(outside)}): {sorted(set(outside))}"
    )
    additional = _additional_inventory_names()
    unknown = (
        sorted(
            name
            for name in set(outside) - additional
            if not any(term in name for term in HANDLER_CREATED_TERMS)
        )
        if additional is not None
        else []
    )
    if unknown:
        raise ValueError(
            f"{len(unknown)} activities in '{base_db}' are neither in the foreground database "
            f"'{fg_db}' nor moria additional inventories: {unknown}"
        )
    return box_ids


def _ids_by_position(index: Any) -> np.ndarray:
    """Brightway ids of an index dictionary, ordered by matrix position.

    Args:
        index: One of the ``lca.dicts`` mappings (id to position).

    Returns:
        The id at each position.
    """
    reverse = index.reversed
    return np.array([reverse[i] for i in range(len(reverse))], dtype=np.int64)


class _BoxIndex:
    """Matrix positions of the box and the id of every activity column, from one LCA's index dictionaries.

    They are identical across scenarios, since overlays only replace existing cells, so one instance
    built from the base LCA serves every scenario.

    Args:
        lca: An LCA whose ``dicts`` are built.
        box_ids: Result of ``build_box_ids``.
        lever_ids: Ids of the base database activities outside the box (additional inventories).
    """

    def __init__(self, lca: bc.LCA, box_ids: set[int], lever_ids: set[int]) -> None:
        activity, product = lca.dicts.activity, lca.dicts.product
        self.activity_ids = _ids_by_position(activity)
        ids = sorted((i for i in box_ids if i in activity), key=lambda i: activity[i])
        self.cols = np.array([activity[i] for i in ids], dtype=int)
        self.rows = np.array([product[i] for i in ids], dtype=int)  # same order as cols
        self.rows_in_box = np.zeros(len(product), dtype=bool)
        self.rows_in_box[self.rows] = True
        self.lever_cols = np.array(sorted(activity[i] for i in lever_ids if i in activity), dtype=int)


def _method_vectors(lca: bc.LCA, methods: list[tuple]) -> dict[tuple, tuple[np.ndarray, ...]]:
    """Per method: (h, cf, lam) for the scenario currently loaded in ``lca``.

    ``h`` is the direct characterised impact per activity (column sums of C.B), ``cf`` the
    characterisation factor per biosphere row and ``lam`` the cradle-to-gate impact of one unit of
    every product, from one transposed solve A^T lam = h.

    Args:
        lca: LCA with the scenario loaded.
        methods: Brightway method tuples.

    Returns:
        The three arrays per method.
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


def _box_supply(
    supply: np.ndarray, box_lu: SuperLU, lever_to_box: sp.csc_matrix, box: _BoxIndex
) -> np.ndarray:
    """Supply of the box without the demand that outside-box activities place back on it.

    A lever technology that buys from the box (bioleaching credits foreground products) already carries
    that impact in its own score, so it must not also scale the box activities. Solves
    s_B = s_B(full) + A_BB^-1 A_BL s_L.

    Args:
        supply: Full supply array of the functional unit.
        box_lu: Factorisation of the box block A_BB.
        lever_to_box: Block A_BL, box products consumed by the lever activities.
        box: Box positions.

    Returns:
        The supply array with corrected box entries; ``supply`` itself if no lever buys from the box.
    """
    feedback = lever_to_box @ supply[box.lever_cols]
    if not feedback.any():
        return supply
    corrected = supply.copy()
    corrected[box.cols] += box_lu.solve(feedback)
    return corrected


def _boundary_exchanges(
    tech_csc: sp.csc_matrix, bio_csc: sp.csc_matrix, supply: np.ndarray, box: _BoxIndex
) -> tuple[np.ndarray, ...]:
    """Method-independent part of the first tier for one functional unit.

    Scaled amount = exchange amount x supply of the consuming box activity. Technosphere inputs
    come out positive (matrix sign flipped), so substitution credits are negative. Exchanges between
    box activities are internal and skipped.

    Args:
        tech_csc: Technosphere matrix.
        bio_csc: Biosphere matrix.
        supply: Supply array of the functional unit, as returned by ``_box_supply``.
        box: Box positions.

    Returns:
        The used box columns, then consumer (position in them), matrix row and scaled amount of every
        boundary-crossing technosphere exchange, then the same three for biosphere exchanges.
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
    """Keep rows with |share| >= ``contrib_min_share`` and fold the rest into one "other" row per consumer.

    Every consumer subtotal, and the grand total, stays exact.

    Args:
        total_score: Score of the functional unit.
        consumer: Consumer position per row.
        exchange_type: Exchange type code per row.
        input_row: Matrix row of the input per row.
        score: Contribution score per row.
        contrib_min_share: Minimum share (fraction) of the total to keep a row.
        contrib_add_other_row: Whether to add the "other" rows.

    Returns:
        Consumer, exchange type, input row, score and share (%) of the remaining rows.
    """

    def shares(values: np.ndarray) -> np.ndarray:
        return values / total_score * 100.0 if total_score else np.full(len(values), np.nan)

    share = shares(score)
    keep = np.abs(share) >= contrib_min_share * 100.0
    parts = [
        consumer[keep],
        exchange_type[keep],
        input_row[keep],
        score[keep],
        share[keep],
    ]
    if contrib_add_other_row and not keep.all():
        other_consumers, inverse = np.unique(consumer[~keep], return_inverse=True)
        other_score = np.bincount(inverse, weights=score[~keep])
        nonzero = other_score != 0
        other_consumers, other_score = other_consumers[nonzero], other_score[nonzero]
        n = len(other_consumers)
        extra = [
            other_consumers,
            np.full(n, _OTHER),
            np.full(n, -1),
            other_score,
            shares(other_score),
        ]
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

    The score is ``h . s`` (direct impact times supply), i.e. exactly ``lca.score``; the first-tier
    rows must add up to it. Ids are resolved to names once, at the end, in ``_contribution_frame``.

    Args:
        lca: LCA of one scenario combination.
        fu_keys: (name, reference product) functional units.
        activity_ids_by_key: Result of ``_validate_fus_methods``.
        methods: Brightway method tuples.
        box: Box positions.
        contrib_min_share: See ``_apply_cutoff``.
        contrib_add_other_row: See ``_apply_cutoff``.

    Returns:
        ``(scores, contributions)``: (fu index, method index, score) tuples, and equal-length arrays
        (fu, method, consumer id, consumer supply, exchange type, input row, score, share) with one
        entry per first-tier row after the cutoff.

    Raises:
        RuntimeError: If the rows do not add up to the score, i.e. a background activity buys from
            the box.
    """
    vectors = _method_vectors(lca, methods)
    tech_csc = lca.technosphere_matrix.tocsc()
    bio_csc = lca.biosphere_matrix.tocsc()
    box_products = tech_csc[box.rows]
    box_lu = splu(box_products[:, box.cols].tocsc())
    lever_to_box = box_products[:, box.lever_cols]

    scores: list[tuple] = []
    chunks: dict[str, list[np.ndarray]] = {
        key: []
        for key in (
            "fu",
            "method",
            "consumer_id",
            "consumer_supply",
            "exchange_type",
            "input_row",
            "score",
            "share",
        )
    }

    for fu_index, fu_key in enumerate(fu_keys):
        lca.lci(demand={activity_ids_by_key[fu_key]: 1})
        supply = lca.supply_array
        box_supply = _box_supply(supply, box_lu, lever_to_box, box)
        (
            cols,
            tech_consumer,
            tech_row,
            tech_amount,
            bio_consumer,
            bio_row,
            bio_amount,
        ) = _boundary_exchanges(tech_csc, bio_csc, box_supply, box)
        consumer = np.concatenate([tech_consumer, bio_consumer])
        exchange_type = np.concatenate(
            [
                np.full(len(tech_consumer), _TECHNOSPHERE),
                np.full(len(bio_consumer), _BIOSPHERE),
            ]
        )
        input_row = np.concatenate([tech_row, bio_row])

        for method_index, method in enumerate(methods):
            h, cf, lam = vectors[method]
            total = float(h @ supply)
            score = np.concatenate([tech_amount * lam[tech_row], bio_amount * cf[bio_row]])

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
                total,
                consumer[nonzero],
                exchange_type[nonzero],
                input_row[nonzero],
                score[nonzero],
                contrib_min_share,
                contrib_add_other_row,
            )
            n = len(k_score)
            chunks["fu"].append(np.full(n, fu_index))
            chunks["method"].append(np.full(n, method_index))
            chunks["consumer_id"].append(box.activity_ids[cols[k_cons]])
            chunks["consumer_supply"].append(box_supply[cols[k_cons]])
            chunks["exchange_type"].append(k_type)
            chunks["input_row"].append(k_row)
            chunks["score"].append(k_score)
            chunks["share"].append(k_share)

    contributions = {key: np.concatenate(parts) for key, parts in chunks.items()}
    return scores, contributions


def _node_metadata(ids: np.ndarray, biosphere: bool = False) -> dict[int, tuple[str, str, str]]:
    """Names of nodes.

    Args:
        ids: Node ids.
        biosphere: Whether the ids are biosphere flows.

    Returns:
        (name, reference product, location) per technosphere id, or (name, "",
        "compartment::subcompartment") per biosphere id.
    """
    unique_ids = [int(i) for i in np.unique(ids)]
    metadata = {}
    for start in range(0, len(unique_ids), NODE_QUERY_CHUNK):  # stay below SQLite's variable limit
        chunk = unique_ids[start : start + NODE_QUERY_CHUNK]
        query = ActivityDataset.select(ActivityDataset.id, ActivityDataset.data).where(
            ActivityDataset.id << chunk
        )
        for node_id, data in query.tuples():
            if biosphere:
                metadata[node_id] = (
                    data.get("name", ""),
                    "",
                    "::".join(data.get("categories", ())),
                )
            else:
                metadata[node_id] = (
                    data.get("name", ""),
                    data.get("reference product", ""),
                    data.get("location", ""),
                )
    return metadata


def _contribution_frame(
    parts: list[dict[str, Any]], fu_labels: list[str], methods: list[tuple]
) -> pd.DataFrame:
    """Build the contributions table (``CONTRIBUTION_COLUMNS``) from the per-scenario arrays.

    Matrix rows become node ids via the LCA's index dictionaries, and names are looked up once for
    the whole run. Text columns are categorical to keep the multi-million-row table small.

    Args:
        parts: Per scenario combination: scenario names, contributions, product and flow ids.
        fu_labels: Functional-unit label per index.
        methods: Brightway method tuples.

    Returns:
        The contributions frame.
    """
    frames = []
    for part in parts:
        c = part["contributions"]
        is_tech = c["exchange_type"] == _TECHNOSPHERE
        is_bio = c["exchange_type"] == _BIOSPHERE
        input_id = np.full(len(c["score"]), -1, dtype=np.int64)
        input_id[is_tech] = part["product_ids"][c["input_row"][is_tech]]
        input_id[is_bio] = part["flow_ids"][c["input_row"][is_bio]]
        frames.append(
            pd.DataFrame(
                {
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
                }
            )
        )
    df = pd.concat(frames, ignore_index=True)

    tech_mask = (df["exchange_type"] == _TECHNOSPHERE).to_numpy()
    bio_mask = (df["exchange_type"] == _BIOSPHERE).to_numpy()
    consumer_meta = _node_metadata(df["consumer_id"].to_numpy())
    tech_meta = _node_metadata(df.loc[tech_mask, "input_id"].to_numpy())
    bio_meta = _node_metadata(df.loc[bio_mask, "input_id"].to_numpy(), biosphere=True)

    def metadata_field(meta: dict, ids: pd.Series, field: int) -> pd.Series:
        return ids.map({key: value[field] for key, value in meta.items()})

    out = pd.DataFrame(
        {
            "scenario_bg": df["scenario_bg"],
            "scenario_fg": df["scenario_fg"],
            "functional_unit": df["fu"].map(dict(enumerate(fu_labels))),
            "impact_category": df["method"].map({i: m[2] for i, m in enumerate(methods)}),
            "consumer": metadata_field(consumer_meta, df["consumer_id"], 0),
            "consumer_product": metadata_field(consumer_meta, df["consumer_id"], 1),
            "consumer_location": metadata_field(consumer_meta, df["consumer_id"], 2),
            "consumer_supply": df["consumer_supply"],
            "exchange_type": df["exchange_type"].map(EXCHANGE_TYPES),
        }
    )
    for field, column in enumerate(("input_name", "reference_product", "input_location")):
        values = pd.Series("", index=df.index, dtype=object)
        values[tech_mask] = metadata_field(tech_meta, df.loc[tech_mask, "input_id"], field)
        values[bio_mask] = metadata_field(bio_meta, df.loc[bio_mask, "input_id"], field)
        if column == "input_name":
            values[~tech_mask & ~bio_mask] = "other"
        out[column] = values
    out["contribution_score"] = df["contribution_score"]
    out["contribution_share_pct"] = df["contribution_share_pct"]

    for column in CONTRIBUTION_COLUMNS:
        if out[column].dtype == object:
            out[column] = out[column].astype("category")
    return out[CONTRIBUTION_COLUMNS]


def build_fu_labels(fu_keys: list[tuple[str, str]]) -> dict[tuple[str, str], str]:
    """Map each (name, reference product) functional-unit key to its "functional_unit" label.

    The label is the name, plus the reference product for the rare name shared by two activities
    (e.g. a multi-output mine allocated once per output metal).

    Args:
        fu_keys: (name, reference product) pairs.

    Returns:
        The label per key.
    """
    name_counts = Counter(name for name, _ in fu_keys)
    return {
        (name, ref_product): (name if name_counts[name] == 1 else f"{name} ({ref_product})")
        for name, ref_product in fu_keys
    }


def _validate_fus_methods(
    base_db: str, functional_units: list[tuple[str, str]], methods: list[tuple]
) -> tuple[dict[tuple[str, str], int], list[tuple[str, str]], list[tuple]]:
    """Resolve functional-unit ids and methods for ``base_db``.

    Functional units are (name, reference product) pairs, since some names are shared by two
    activities. Both lists must resolve completely: skipping a method would silently drop an impact
    category from the results.

    Args:
        base_db: The superstructure database.
        functional_units: (name, reference product) pairs.
        methods: Brightway method tuples.

    Returns:
        Activity id per (name, reference product) of ``base_db``, the functional units as tuples,
        and the methods.

    Raises:
        ValueError: If a functional unit or method is not available.
    """
    activity_ids_by_key = {
        (activity["name"], activity.get("reference product")): activity.id
        for activity in bd.Database(base_db)
    }
    functional_units = [tuple(fu) for fu in functional_units]

    missing_fus = [fu for fu in functional_units if fu not in activity_ids_by_key]
    registered_methods = set(bd.methods)
    missing_methods = [method for method in methods if tuple(method) not in registered_methods]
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
    return activity_ids_by_key, functional_units, methods


def net_self_loops(sdf: pd.DataFrame) -> pd.DataFrame:
    """Net self-referential technosphere rows of a (premise) background SDF into production.

    premise lists self-consumption as a ``technosphere`` row with ``from key == to key``; replacing
    cells would overwrite the diagonal +1 production and make the matrix singular. Each such row
    becomes a ``production`` entry of ``1 - self_consumption``. This assumes reference production 1
    and no separate production row (true for premise markets); it is a no-op on foreground SDFs.

    Args:
        sdf: Background SDF as returned by ``load_sdf``.

    Returns:
        A copy with the self-loops netted.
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

    A background SDF (``bg_db`` cells, netted by ``net_self_loops`` first) and a foreground SDF
    (``base_db`` cells) are overlaid on one factorised base LCA; they touch disjoint columns, so
    they compose without conflict.

    Args:
        project_name: Brightway project.
        base_db: The superstructure database.
        bg_db: The background database.
        fg_db: The foreground database whose activities define the contribution box.
        fg_sdf: Foreground SDF.
        bg_sdf: Background SDF.
        functional_units: (name, reference product) pairs.
        methods: Brightway method tuples.
        combinations: (background, foreground) scenario pairs; None on a side keeps that layer's base
            values. Defaults to every background column x (None + every foreground column).
        contrib_min_share: Minimum share (fraction) of a functional unit's score to keep a row.
        contrib_add_other_row: Whether to add one "other" row per consumer for the remainder.
        biosphere_db: The biosphere database.

    Returns:
        The scores (scenario_bg, scenario_fg, functional_unit, impact_category, score) and the
        contributions (``CONTRIBUTION_COLUMNS``).
    """
    bd.projects.set_current(project_name)
    bg_sdf = net_self_loops(bg_sdf)

    id_mapping = build_id_mapping([base_db, bg_db, biosphere_db])
    activity_ids_by_key, valid_fu_keys, valid_methods = _validate_fus_methods(
        base_db, functional_units, methods
    )
    fu_labels = build_fu_labels(valid_fu_keys)
    box_ids = build_box_ids(base_db, fg_db)

    first_fu = {activity_ids_by_key[valid_fu_keys[0]]: 1}
    first_method = valid_methods[0]
    base_lca = bc.LCA(first_fu, first_method)
    base_lca.lci(factorize=True)
    base_packages = list(base_lca.packages)
    lever_ids = {id_ for (database, _), id_ in id_mapping.items() if database == base_db} - box_ids
    box = _BoxIndex(base_lca, box_ids, lever_ids)
    product_ids = _ids_by_position(base_lca.dicts.product)
    flow_ids = _ids_by_position(base_lca.dicts.biosphere)

    if combinations is None:
        combinations = [
            (bg_col, fg_col)
            for bg_col in scenario_columns(bg_sdf)
            for fg_col in [None] + scenario_columns(fg_sdf)
        ]

    # Build each needed overlay once and reuse it across combinations.
    overlay_cache: dict[tuple[str, str], bwp.Datapackage] = {}

    def overlay_for(layer: str, sdf: pd.DataFrame, column: str | None) -> bwp.Datapackage | None:
        if column is None:
            return None
        if (layer, column) not in overlay_cache:
            overlay_cache[(layer, column)] = build_overlay(sdf, column, id_mapping, name=f"{layer}::{column}")
        return overlay_cache[(layer, column)]

    rows: list[dict[str, Any]] = []
    contrib_parts: list[dict[str, Any]] = []

    for bg_col, fg_col in combinations:
        print(f"background={bg_col!r}  foreground={fg_col!r}")
        overlays = [
            ov
            for ov in (
                overlay_for("bg", bg_sdf, bg_col),
                overlay_for("fg", fg_sdf, fg_col),
            )
            if ov is not None
        ]
        lca = bc.LCA(first_fu, first_method, data_objs=base_packages + overlays)
        lca.lci(factorize=True)
        if any(len(getattr(lca.dicts, d)) != len(getattr(base_lca.dicts, d)) for d in INDEX_DICTS):
            raise RuntimeError(f"Overlay {bg_col!r} / {fg_col!r} changed the matrix indices of the base LCA")
        scores, contributions = _score_scenario(
            lca,
            valid_fu_keys,
            activity_ids_by_key,
            valid_methods,
            box,
            contrib_min_share,
            contrib_add_other_row,
        )
        rows.extend(
            {
                "scenario_bg": bg_col,
                "scenario_fg": fg_col,
                "functional_unit": fu_labels[valid_fu_keys[fu_index]],
                "impact_category": valid_methods[method_index][2],
                "score": score,
            }
            for fu_index, method_index, score in scores
        )
        contrib_parts.append(
            {
                "scenario_bg": bg_col,
                "scenario_fg": fg_col,
                "contributions": contributions,
                "product_ids": product_ids,
                "flow_ids": flow_ids,
            }
        )

    contrib_df = _contribution_frame(contrib_parts, [fu_labels[key] for key in valid_fu_keys], valid_methods)
    return pd.DataFrame(rows), contrib_df
