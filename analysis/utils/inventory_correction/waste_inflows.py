"""Make waste, tailing, sludge and slag inputs of the foreground negative (ecoinvent waste convention).

Runs on the foreground database (``config.FG_DB``) with the keywords and exclusions of
``exchanges_to_check.yml``. Modifies the foreground database in place and writes a log of every
positive waste-like input (changed or kept) to ``config.WASTE_INFLOW_LOG_CSV``.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import bw2data as bd
import pandas as pd
from bw2data.backends.proxies import Activity, Exchange

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from utils.inventory_correction.fuel_rules import load_rules

LOG_COLUMNS = [
    "activity name",
    "reference product",
    "activity location",
    "input name",
    "input reference product",
    "input location",
    "unit",
    "amount before",
    "amount after",
    "action",
]

ACTION_CHANGED = "changed to negative"
ACTION_KEPT = "kept positive (excluded)"


def is_waste_product(product: str, keywords: list[str]) -> bool:
    """Check whether a reference product names a waste-like flow.

    Args:
        product: Reference product of the input.
        keywords: Lower-case keywords.

    Returns:
        True if the product contains one of the keywords (case-insensitive).
    """
    return any(keyword in product.lower() for keyword in keywords)


def log_row(act: Activity, exc: Exchange, amount_after: float, action: str) -> dict[str, Any]:
    """Build one row of the waste-inflow log.

    Args:
        act: Foreground activity holding the exchange.
        exc: Positive waste-like technosphere exchange (amount before the change).
        amount_after: Amount after the correction.
        action: What was done with the exchange.

    Returns:
        Row with the columns of ``LOG_COLUMNS``.
    """
    source = exc.input
    values = [  # same order as LOG_COLUMNS
        act["name"],
        act["reference product"],
        act["location"],
        source["name"],
        source["reference product"],
        source["location"],
        exc["unit"],
        exc["amount"],
        amount_after,
        action,
    ]
    return dict(zip(LOG_COLUMNS, values, strict=True))


def correct_activity(act: Activity, cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """Flip the positive waste-like technosphere inputs of one activity to negative.

    Args:
        act: Foreground activity (modified in place).
        cfg: YAML rules with ``waste_keywords`` and ``waste_inflow_exclusions``.

    Returns:
        One log row per positive waste-like input.

    Raises:
        ValueError: If an exchange to flip has a formula, which would override the new amount.
    """
    rows = []
    for exc in list(act.technosphere()):
        product = exc.input["reference product"]
        if exc["amount"] <= 0 or not is_waste_product(product, cfg["waste_keywords"]):
            continue
        if product in cfg["waste_inflow_exclusions"]:
            rows.append(log_row(act, exc, exc["amount"], ACTION_KEPT))
            continue
        if exc.get("formula"):
            raise ValueError(f"{act['name']!r}: cannot flip the sign of {product!r}, it has a formula")
        rows.append(log_row(act, exc, -exc["amount"], ACTION_CHANGED))
        exc["amount"] = -exc["amount"]
        exc.save()
    return rows


def run_waste_inflow_correction(fg_db: str, rules_path: Path, log_csv: Path) -> dict[str, int]:
    """Make positive waste-like inputs of the foreground database negative and write the log.

    Args:
        fg_db: Name of the foreground database (modified).
        rules_path: Path of ``exchanges_to_check.yml``.
        log_csv: Output path of the waste-inflow log.

    Returns:
        Counts of positive flows found, changed and kept.
    """
    cfg = load_rules(rules_path).cfg
    database = bd.Database(fg_db)
    log: list[dict[str, Any]] = []
    for act in list(database):
        log += correct_activity(act, cfg)
    database.process()
    pd.DataFrame(log, columns=LOG_COLUMNS).to_csv(log_csv, index=False)
    changed = sum(row["action"] == ACTION_CHANGED for row in log)
    counts = {"found": len(log), "changed": changed, "kept": len(log) - changed}
    print(
        f"Positive waste/tailing/sludge/slag flows found: {counts['found']}\n"
        f"Changed to negative: {counts['changed']} (kept positive, excluded: {counts['kept']})"
    )
    return counts
