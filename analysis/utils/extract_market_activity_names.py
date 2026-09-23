"""Extract global-market activity names and their exchanged datasets from the Lai et al. (2026)
inventory excels, and write them to a yaml lookup file.

For each excel in ``data/inventories_Lai_et_al_2026``, this looks at the sheet(s) whose name
contains "Market_GLO" and, within each "Activity" block, keeps only the activity that is the
actual global-market mix (skipping the paired "(... content)" activity, which expresses the
same market normalised to 1 kg of contained element rather than 1 kg of commodity).

Each kept activity's exchange table contributes a ``names`` list of ``{name, reference_product}``
entries -- both columns are needed together because a small number of dataset names are reused
for two genuinely different activities (e.g. a shared multi-output mining/smelting complex that
is allocated once to its lead output and once to its zinc output); resolving by name alone is
ambiguous, resolving by (name, reference product) is not, since that pair is exactly how
``simpl_minerals`` links technosphere exchanges when the foreground database is built.

Run directly (``python extract_market_activity_names.py``) to regenerate the yaml. Import
``load_market_activity_names`` / ``flatten_functional_units`` from a notebook to read it back --
e.g. ``run_superstructure_lca_combined`` in notebook 4 uses every dataset in the yaml as a
functional unit, and ``config.FUNCTIONAL_UNITS`` (a curated subset) is cross-checked against it.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import openpyxl
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as cfg

# Sheets that contain "Market_GLO" in their name but are not the element's global-market
# activity table (e.g. FeMine_Market_GLO is an intermediate ore-mining market, not a refined
# metal market, and doesn't follow the "(... content)" pairing pattern the other sheets use).
EXCLUDED_SHEETS = {"FeMine_Market_GLO"}

CONTENT_SUFFIX_RE = re.compile(r"\(.*\bcontent\)\s*$", re.IGNORECASE)


def is_content_activity(name: str) -> bool:
    """True if ``name`` is the "expressed per kg of contained element" variant of an activity."""
    return bool(CONTENT_SUFFIX_RE.search(name or ""))


def _clean(value):
    """Strip incidental whitespace from excel cell text (e.g. trailing spaces some authors left
    in dataset names) -- Brightway activity names don't carry it, so leaving it in would make
    every such name fail to resolve against the actual foreground database."""
    return value.strip() if isinstance(value, str) else value


def _extract_activity_blocks(ws):
    """Yield (activity_name, reference_product, location, unit, exchanges) per "Activity" block,
    where ``exchanges`` is a list of ``{"name": ..., "reference_product": ...}`` dicts, one per
    row of the block's exchange table (in table order, production row included)."""
    rows = list(ws.iter_rows(values_only=True))
    n = len(rows)
    i = 0
    while i < n:
        row = rows[i]
        if row and row[0] == "Activity":
            activity_name = _clean(row[1])
            reference_product = _clean(rows[i + 1][1]) if i + 1 < n else None
            location = _clean(rows[i + 2][1]) if i + 2 < n else None
            unit = _clean(rows[i + 4][1]) if i + 4 < n else None

            j = i + 1
            while j < n and not (rows[j] and rows[j][0] == "Exchanges"):
                j += 1
            header_row = j + 1  # "name", "reference product", "location", ...
            k = header_row + 1
            exchanges = []
            while k < n and rows[k] and rows[k][0] not in (None, "Activity"):
                exchanges.append({
                    "name": _clean(rows[k][0]),
                    "reference_product": _clean(rows[k][1]) if len(rows[k]) > 1 else None,
                })
                k += 1

            yield activity_name, reference_product, location, unit, exchanges
            i = k
        else:
            i += 1


def extract_market_activity_names(inventory_dir: Path) -> dict:
    """Return {activity_name: {source_file, sheet, reference_product, location, unit, names}}
    for every non-"(... content)" global-market activity found across the inventory excels.
    ``names`` is a list of ``{"name": ..., "reference_product": ...}`` dicts (one per exchange
    row, production row included).
    """
    result: dict[str, dict] = {}
    for xlsx_path in sorted(inventory_dir.glob("*.xlsx")):
        wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
        for sheet_name in wb.sheetnames:
            if "Market_GLO" not in sheet_name or sheet_name in EXCLUDED_SHEETS:
                continue
            ws = wb[sheet_name]
            for activity_name, ref_product, location, unit, exchanges in _extract_activity_blocks(ws):
                if not activity_name or is_content_activity(activity_name):
                    continue
                if activity_name in result:
                    raise ValueError(
                        f"Duplicate activity name '{activity_name}' found in "
                        f"{xlsx_path.name} ({sheet_name}) and "
                        f"{result[activity_name]['source_file']} "
                        f"({result[activity_name]['sheet']})"
                    )
                result[activity_name] = {
                    "source_file": xlsx_path.name,
                    "sheet": sheet_name,
                    "reference_product": ref_product,
                    "location": location,
                    "unit": unit,
                    "names": exchanges,
                }
    return result


def load_market_activity_names(yml_path: Path | None = None) -> dict:
    """Load the yaml written by this script (for use from a notebook)."""
    yml_path = yml_path or cfg.MARKET_ACTIVITY_NAMES_YML
    with open(yml_path, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def flatten_functional_units(activity_names: dict) -> list[tuple[str, str]]:
    """Return every distinct (name, reference_product) pair referenced anywhere in the yaml's
    ``names`` lists, sorted for a stable order.

    (name, reference_product) -- not name alone -- is the resolvable key: a handful of dataset
    names are shared by two different activities (see module docstring), and only the pair
    uniquely identifies the intended one.
    """
    pairs = {
        (exchange["name"], exchange["reference_product"])
        for info in activity_names.values()
        for exchange in info["names"]
    }
    return sorted(pairs)


def check_functional_units(
    activity_names: dict, functional_units: list[tuple[str, str]]
) -> list[tuple[str, str]]:
    """Return the entries of ``functional_units`` that do NOT match one of the extracted
    top-level global-market activities' own (name, reference_product).
    """
    market_keys = {(name, info["reference_product"]) for name, info in activity_names.items()}
    return [fu for fu in functional_units if tuple(fu) not in market_keys]


if __name__ == "__main__":
    data = extract_market_activity_names(cfg.INVENTORY_DIR)
    cfg.MARKET_ACTIVITY_NAMES_YML.parent.mkdir(parents=True, exist_ok=True)
    with open(cfg.MARKET_ACTIVITY_NAMES_YML, "w", encoding="utf-8") as fh:
        yaml.safe_dump(data, fh, sort_keys=True, allow_unicode=True, width=120)
    print(f"Wrote {len(data)} activities to {cfg.MARKET_ACTIVITY_NAMES_YML}")

    all_fus = flatten_functional_units(data)
    print(f"{len(all_fus)} distinct (name, reference product) functional units across all inventories")

    missing = check_functional_units(data, cfg.FUNCTIONAL_UNITS)
    if missing:
        print("FUNCTIONAL_UNITS entries with NO matching extracted activity:")
        for fu in missing:
            print(f"  - {fu!r}")
    else:
        print("All FUNCTIONAL_UNITS entries matched an extracted activity.")
