"""Extract the annual technology diffusion rates from the supplementary-information excel.

The diffusion rates are not computed in this repository: they are taken verbatim from sheet
``config.DIFFUSION_SI_SHEET`` of ``config.DIFFUSION_SI_EXCEL``. That sheet holds one block per
technology, side by side: the technology name in row 12, and from row 22 downwards the year
followed (four columns further) by the low-, medium- and high-ambition diffusion rate.

Running this script:

    1. writes ``config.DIFFUSION_RATES_CSV`` -- one row per year, one column per
       "<parameter> (low|med|high)", headed by a comment line naming the source excel;
    2. writes the same numbers into ``config.PARAMETER_EXCEL`` (sheet "parameters"), the table the
       LCA reads: the "default" column (2025 value), the "all parameters <year> (<case>)" columns
       and the single-lever "<lever> 2050 (<case>)" columns, creating missing lever columns.

Technology names are mapped to the parameter rows and lever names of the parameter excel through
``config.DIFFUSION_TECHNOLOGIES``. Re-running is idempotent. Run in the premise_bw25 environment:

    python analysis/utils/extract_diffusion_rates.py
"""

from __future__ import annotations

import copy
import re
import sys
from pathlib import Path

import numpy as np
import openpyxl
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as cfg

# Layout of the SI sheet (1-based rows, column offsets relative to a block's first column).
NAME_ROW = 12
HEADER_ROW = 21
FIRST_DATA_ROW = 22
CASE_OFFSETS = {"low": 4, "med": 5, "high": 6}
CASE_HEADERS = {"low": "Low-ambition", "med": "Medium-ambition", "high": "High-ambition"}

START_YEAR = 2025
END_YEAR = 2050
DECIMALS = 6  # precision of the parameter excel
PARAMETER_SHEET = "parameters"
ALL_PARAMETERS_RE = re.compile(r"^all parameters (\d{4}) \((low|med|high)\)$")
CASES = list(CASE_OFFSETS)


def rate_column(parameter: str, case: str) -> str:
    """Column name of one diffusion-rate series in the CSV.

    Args:
        parameter: Parameter row name in the parameter excel.
        case: One of "low", "med", "high".

    Returns:
        The column name, e.g. "mine electrification (med)".
    """
    return f"{parameter} ({case})"


def _read_block(ws, col: int) -> pd.DataFrame:
    """Read the annual low/med/high diffusion rates of the technology block starting at ``col``.

    Args:
        ws: The SI worksheet.
        col: 1-based column of the block's first column (year column).

    Returns:
        Frame indexed by year with columns "low", "med", "high".

    Raises:
        ValueError: If the case headers are not where the layout expects them.
    """
    for case, offset in CASE_OFFSETS.items():
        header = ws.cell(HEADER_ROW, col + offset).value
        if header != CASE_HEADERS[case]:
            raise ValueError(
                f"column {col + offset}, row {HEADER_ROW}: expected {CASE_HEADERS[case]!r}, got {header!r}"
            )
    rows = {}
    row = FIRST_DATA_ROW
    while ws.cell(row, col).value is not None:
        rows[int(ws.cell(row, col).value)] = [ws.cell(row, col + o).value for o in CASE_OFFSETS.values()]
        row += 1
    return pd.DataFrame.from_dict(rows, orient="index", columns=CASES, dtype=float)


def read_si_rates(path: Path = cfg.DIFFUSION_SI_EXCEL, sheet: str = cfg.DIFFUSION_SI_SHEET) -> pd.DataFrame:
    """Read every technology block of the SI sheet into one wide table.

    Args:
        path: The SI excel.
        sheet: Name of the sheet with the parameter scenarios.

    Returns:
        Frame with a "year" column and one "<parameter> (<case>)" column per technology and case,
        technologies in sheet order, rounded to ``DECIMALS``.

    Raises:
        ValueError: If a technology name is not in ``config.DIFFUSION_TECHNOLOGIES`` (or vice
            versa), or a block does not cover ``START_YEAR``..``END_YEAR`` exactly.
    """
    ws = openpyxl.load_workbook(path, data_only=True, read_only=False)[sheet]
    blocks = {
        ws.cell(NAME_ROW, col).value.strip(): col
        for col in range(1, ws.max_column + 1)
        if ws.cell(NAME_ROW, col).value is not None
    }
    unmapped = set(blocks) - set(cfg.DIFFUSION_TECHNOLOGIES)
    missing = set(cfg.DIFFUSION_TECHNOLOGIES) - set(blocks)
    if unmapped or missing:
        raise ValueError(
            f"not in config.DIFFUSION_TECHNOLOGIES: {sorted(unmapped)}; not in {path.name}: {sorted(missing)}"
        )

    years = list(range(START_YEAR, END_YEAR + 1))
    wide = pd.DataFrame({"year": years})
    for name, col in blocks.items():
        block = _read_block(ws, col)
        if list(block.index) != years:
            raise ValueError(
                f"{name}: years {block.index.min()}-{block.index.max()} are not {START_YEAR}-{END_YEAR}"
            )
        parameter = cfg.DIFFUSION_TECHNOLOGIES[name][0]
        for case in CASES:
            wide[rate_column(parameter, case)] = block[case].to_numpy()
    return wide.round(DECIMALS)


def check_diffusion_rates(wide: pd.DataFrame) -> None:
    """Check that the diffusion rates are plausible fractions ordered by case and year.

    Args:
        wide: Frame as returned by ``read_si_rates``.

    Raises:
        ValueError: If a rate lies outside [0, 1], low > med or med > high in any year, or a
            series decreases over time.
    """
    for parameter, _ in cfg.DIFFUSION_TECHNOLOGIES.values():
        rates = wide[[rate_column(parameter, case) for case in CASES]].to_numpy()
        if ((rates < 0) | (rates > 1)).any():
            raise ValueError(f"{parameter}: diffusion rate outside [0, 1]")
        if (np.diff(rates, axis=1) < 0).any():
            raise ValueError(f"{parameter}: low <= med <= high violated")
        if (np.diff(rates, axis=0) < 0).any():
            raise ValueError(f"{parameter}: diffusion rate decreases over time")


def write_csv(wide: pd.DataFrame, path: Path = cfg.DIFFUSION_RATES_CSV) -> None:
    """Write the wide table, preceded by a comment line naming its source.

    Args:
        wide: Frame as returned by ``read_si_rates``.
        path: Output CSV.
    """
    source = (
        f"# Source: {cfg.DIFFUSION_SI_EXCEL.name}, sheet '{cfg.DIFFUSION_SI_SHEET}'. "
        "Generated by analysis/utils/extract_diffusion_rates.py -- do not edit by hand.\n"
    )
    with open(path, "w", newline="", encoding="utf-8") as f:
        f.write(source)
        wide.to_csv(f, index=False, lineterminator="\n")


def load_diffusion_rates(path: Path = cfg.DIFFUSION_RATES_CSV) -> pd.DataFrame:
    """Read the extracted diffusion-rate CSV back and check it.

    Args:
        path: The CSV written by ``write_csv``.

    Returns:
        The wide table (a "year" column plus one column per parameter and case).
    """
    wide = pd.read_csv(path, comment="#")
    check_diffusion_rates(wide)
    return wide


def _header_map(ws) -> dict[str, int]:
    """Map each header of row 1 to its 1-based column."""
    return {cell.value: cell.column for cell in ws[1] if cell.value is not None}


def _row_map(ws, headers: dict[str, int]) -> dict[str, int]:
    """Map each parameter name to its 1-based row."""
    col = headers["parameters"]
    return {ws.cell(r, col).value: r for r in range(2, ws.max_row + 1) if ws.cell(r, col).value is not None}


def _add_lever_columns(ws, lever: str) -> None:
    """Insert the three "<lever> 2050 (<case>)" columns before the first "ore grade" scenario
    column, if they do not exist yet. Header styles are copied from the neighbouring header.

    Args:
        ws: The "parameters" worksheet.
        lever: Lever name.
    """
    headers = _header_map(ws)
    if f"{lever} {END_YEAR} (low)" in headers:
        return
    at = min(c for h, c in headers.items() if str(h).startswith("ore grade "))
    ws.insert_cols(at, len(CASES))
    template = ws.cell(1, at - 1)
    for i, case in enumerate(CASES):
        cell = ws.cell(1, at + i, f"{lever} {END_YEAR} ({case})")
        cell._style = copy.copy(template._style)


def update_parameter_excel(wide: pd.DataFrame, path: Path = cfg.PARAMETER_EXCEL) -> None:
    """Write the diffusion rates into the parameter excel the LCA reads.

    Per technology row this sets "default" to the 2025 rate, every "all parameters <year> (<case>)"
    column to the rate of that year, and the row's own "<lever> 2050 (<case>)" columns to the
    2050 rates. Other rows and columns are left untouched.

    Args:
        wide: Frame as returned by ``read_si_rates``.
        path: The parameter excel.

    Raises:
        ValueError: If a parameter row is missing, or low, med and high differ in 2025 (the
            single "default" value would be ambiguous).
    """
    wb = openpyxl.load_workbook(path)
    ws = wb[PARAMETER_SHEET]
    for _, lever in cfg.DIFFUSION_TECHNOLOGIES.values():
        _add_lever_columns(ws, lever)

    headers = _header_map(ws)
    rows = _row_map(ws, headers)
    by_year = wide.set_index("year")
    pa_columns = {h: ALL_PARAMETERS_RE.match(str(h)) for h in headers}
    for parameter, lever in cfg.DIFFUSION_TECHNOLOGIES.values():
        if parameter not in rows:
            raise ValueError(f"parameter row {parameter!r} missing in {path.name}")
        row = rows[parameter]
        start = {by_year.loc[START_YEAR, rate_column(parameter, case)] for case in CASES}
        if len(start) != 1:
            raise ValueError(f"{parameter}: low/med/high differ in {START_YEAR}, 'default' is ambiguous")
        ws.cell(row, headers["default"], start.pop())
        for header, match in pa_columns.items():
            if match:
                year, case = int(match.group(1)), match.group(2)
                ws.cell(row, headers[header], float(by_year.loc[year, rate_column(parameter, case)]))
        for case in CASES:
            value = float(by_year.loc[END_YEAR, rate_column(parameter, case)])
            ws.cell(row, headers[f"{lever} {END_YEAR} ({case})"], value)
    wb.save(path)


def main() -> None:
    """Extract, check and write the diffusion rates (CSV and parameter excel)."""
    wide = read_si_rates()
    check_diffusion_rates(wide)
    write_csv(wide)
    update_parameter_excel(wide)
    print(f"Read:  {cfg.DIFFUSION_SI_EXCEL} (sheet '{cfg.DIFFUSION_SI_SHEET}')")
    print(f"Wrote: {cfg.DIFFUSION_RATES_CSV}")
    print(f"       {cfg.PARAMETER_EXCEL} (sheet '{PARAMETER_SHEET}')")


if __name__ == "__main__":
    main()
