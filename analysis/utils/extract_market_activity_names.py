"""Extract the global-market activities and their exchanged datasets from the Lai et al. inventories.

Reads the "Market_GLO" sheets of ``config.INVENTORY_DIR`` and writes ``config.MARKET_ACTIVITY_NAMES_YML``
(run it directly; needed only when the inventories change). Notebook 04 and the plotting modules read
the yaml back to get every (name, reference product) functional unit.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import openpyxl
import yaml
from openpyxl.worksheet.worksheet import Worksheet

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as cfg

# Sheets that contain "Market_GLO" in their name but are not the element's global-market
# activity table (e.g. FeMine_Market_GLO is an intermediate ore-mining market, not a refined
# metal market, and doesn't follow the "(... content)" pairing pattern the other sheets use).
EXCLUDED_SHEETS = {"FeMine_Market_GLO"}

CONTENT_SUFFIX_RE = re.compile(r"\(.*\bcontent\)\s*$", re.IGNORECASE)


def is_content_activity(name: str) -> bool:
    """Whether a name is the "expressed per kg of contained element" variant of an activity.

    Args:
        name: Activity name.

    Returns:
        True for names ending in "(... content)".
    """
    return bool(CONTENT_SUFFIX_RE.search(name or ""))


def _clean(value: Any) -> Any:
    """Strip incidental whitespace from excel cell text (Brightway names do not carry it).

    Args:
        value: Cell value.

    Returns:
        The stripped text, or the value unchanged if it is not text.
    """
    return value.strip() if isinstance(value, str) else value


def _cell(row: tuple, col: int) -> Any:
    """Cleaned value of a row's column, or None if the row is too short."""
    return _clean(row[col]) if len(row) > col else None


def _value_below(rows: list[tuple], index: int) -> Any:
    """Cleaned second-column value of a row, or None if the sheet ends before it."""
    return _cell(rows[index], 1) if index < len(rows) else None


def _extract_activity_blocks(
    ws: Worksheet,
) -> Iterator[tuple[str, str, str, str, list[dict[str, str]]]]:
    """Yield the "Activity" blocks of a sheet.

    Args:
        ws: Inventory worksheet.

    Yields:
        (activity name, reference product, location, unit, exchanges), where ``exchanges`` holds one
        ``{"name", "reference_product"}`` dict per row of the exchange table, production row included.
    """
    rows = list(ws.iter_rows(values_only=True))
    n = len(rows)
    i = 0
    while i < n:
        row = rows[i]
        if row and row[0] == "Activity":
            activity_name = _clean(row[1])
            reference_product = _value_below(rows, i + 1)
            location = _value_below(rows, i + 2)
            unit = _value_below(rows, i + 4)

            j = i + 1
            while j < n and not (rows[j] and rows[j][0] == "Exchanges"):
                j += 1
            header_row = j + 1  # "name", "reference product", "location", ...
            k = header_row + 1
            exchanges = []
            while k < n and rows[k] and rows[k][0] not in (None, "Activity"):
                exchanges.append({"name": _clean(rows[k][0]), "reference_product": _cell(rows[k], 1)})
                k += 1

            yield activity_name, reference_product, location, unit, exchanges
            i = k
        else:
            i += 1


def extract_market_activity_names(inventory_dir: Path) -> dict[str, dict]:
    """Collect every non-"(... content)" global-market activity across the inventory excels.

    Args:
        inventory_dir: Folder with the inventory excels.

    Returns:
        ``{activity_name: {source_file, sheet, reference_product, location, unit, names}}``, where
        ``names`` lists ``{"name", "reference_product"}`` dicts, one per exchange row.

    Raises:
        ValueError: If an activity name occurs twice.
    """
    result: dict[str, dict] = {}
    for xlsx_path in sorted(inventory_dir.glob("*.xlsx")):
        wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
        for sheet_name in wb.sheetnames:
            if "Market_GLO" not in sheet_name or sheet_name in EXCLUDED_SHEETS:
                continue
            ws = wb[sheet_name]
            for (
                activity_name,
                ref_product,
                location,
                unit,
                exchanges,
            ) in _extract_activity_blocks(ws):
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


def load_market_activity_names(yml_path: Path | None = None) -> dict[str, dict]:
    """Load the yaml written by this script.

    Args:
        yml_path: The yaml; defaults to ``cfg.MARKET_ACTIVITY_NAMES_YML``.

    Returns:
        The structure returned by ``extract_market_activity_names``.
    """
    yml_path = yml_path or cfg.MARKET_ACTIVITY_NAMES_YML
    with open(yml_path, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def flatten_functional_units(activity_names: dict[str, dict]) -> list[tuple[str, str]]:
    """List every distinct (name, reference_product) pair in the yaml's ``names`` lists.

    The pair, not the name alone, is the resolvable key, as some names are shared by two activities.

    Args:
        activity_names: Result of ``load_market_activity_names``.

    Returns:
        The pairs, sorted.
    """
    pairs = {
        (exchange["name"], exchange["reference_product"])
        for info in activity_names.values()
        for exchange in info["names"]
    }
    return sorted(pairs)


def check_functional_units(
    activity_names: dict[str, dict], functional_units: list[tuple[str, str]]
) -> list[tuple[str, str]]:
    """Find functional units that are not a global-market activity of the yaml.

    Args:
        activity_names: Result of ``load_market_activity_names``.
        functional_units: (name, reference product) pairs to check.

    Returns:
        The entries that match none of the top-level global-market activities.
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
