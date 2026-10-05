"""Parameter projections 2025-2050: technology diffusion rates, efficiency improvements, ore grades.

Reads the diffusion rates (``extract_diffusion_rates.py``), the efficiency assumptions and the ore-grade
tables of ``data/parameters`` and writes the overview figure ``cfg.OVERVIEW_FIG`` and the annual
efficiency table ``cfg.ANNUAL_EFFICIENCY_CSV``. Efficiency improvements accumulate linearly
from 0 % in 2025 (``improvement = rate_per_year * (year - START_YEAR)``); the mid rate is the central
line, the low and high rates the band.
"""

from __future__ import annotations

import sys
import textwrap
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.ticker import PercentFormatter, FuncFormatter, ScalarFormatter
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

# this file lives in <repo>/analysis/utils/; config.py sits one level up in <repo>/analysis/
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as cfg
from utils import plot_style as ps
from utils.extract_diffusion_rates import (
    CASES,
    END_YEAR,
    START_YEAR,
    load_diffusion_rates,
    rate_column,
)

EFFICIENCY_COLUMNS = [
    "parameter",
    "model_parameter",
    "stage",
    "low_pct_per_year",
    "mid_pct_per_year",
    "high_pct_per_year",
]

# Ore-grade decline: commodities plotted (from the scenario CSV).
ORE_GRADE_COMMODITIES = ["copper", "lead", "nickel", "zinc", "gold"]
ORE_PROJECTION_START = 2020  # ore-grade projection band starts here (overlaps the historic line)


def _group_colour(group: str) -> str:
    """Colour of one group in plot_style.CONTRIBUTION_GROUPS.

    Args:
        group: Group name.

    Returns:
        The colour as hex.
    """
    return next(colour for name, _, colour in ps.CONTRIBUTION_GROUPS if name == group)


# Overview figure only: each category uses one colour family of the other figures, its subplots
# tinted toward white -- navy (electricity) for diffusion, purple (materials) for efficiency,
# orange (fuels) for ore grade.
CATEGORY_HUE = {
    "diffusion": _group_colour("Electricity"),
    "efficiency": _group_colour("Chemicals"),
    "ore_grade": _group_colour("Diesel"),
}
MAX_TINT = 0.55  # lightest overview shade: this share blended toward white

# Overview figure canvas: Elsevier's generic house standard (the plotting skill's documented
# fallback when no specific journal is named) -- double-column width; the height follows from
# OVERVIEW_LAYOUT_MM and stays within Elsevier's 240 mm ceiling.
OVERVIEW_WIDTH_MM = 190
OVERVIEW_NCOLS = 5  # panels per row in every group
# Technologies left out of the overview's diffusion panels (still in the standalone figures).
OVERVIEW_EXCLUDED_TECHNOLOGIES = {
    "H2 plasma reduction FeNi",
    "Low consumable anode use",
}
# Vertical layout in mm, top to bottom. Every panel row has the same height; each gap leaves room
# for the titles and tick labels between two rows.
OVERVIEW_LAYOUT_MM = {
    "top": 10.5,  # canvas top -> first diffusion row
    "row": 28,  # height of every panel row
    "diffusion_gap": 9.6,  # between the two diffusion rows
    "a_to_b": 23,  # diffusion -> efficiency (x labels + three-line efficiency titles)
    "b_to_c": 17,  # efficiency -> ore grade (x labels + one-line titles)
    "bottom": 19,  # ore-grade row -> canvas bottom (x labels + legend)
}
OVERVIEW_STYLE = {
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
    "font.size": 7,
    "axes.labelsize": 8,
    "axes.titlesize": 8,
    "legend.fontsize": 8,
    "xtick.labelsize": 7,
    "ytick.labelsize": 7,
    "axes.linewidth": 0.6,
    "grid.linewidth": 0.3,
    "grid.color": "#b0b0b0",
    "xtick.major.width": 0.6,
    "ytick.major.width": 0.6,
    "figure.dpi": 600,
    "savefig.dpi": 600,
    "savefig.bbox": "standard",
    "figure.facecolor": "white",
    "savefig.facecolor": "white",
}


def _tints(hex_base: str, n: int) -> list[str]:
    """Shades of one colour, from the colour itself to MAX_TINT blended toward white.

    Args:
        hex_base: Base colour.
        n: Number of shades.

    Returns:
        Hex colours, darkest first.
    """
    return [ps.tint(hex_base, amount) for amount in np.linspace(0, MAX_TINT, n)]


def _display_name(name: str) -> str:
    """Parameter name with a capital first letter, for titles and legends.

    Args:
        name: Parameter name.

    Returns:
        The name with its first letter capitalised.
    """
    return name[:1].upper() + name[1:]


def _plot_band(
    ax: Axes,
    years: np.ndarray,
    low: np.ndarray,
    mid: np.ndarray,
    high: np.ndarray,
    colour: str,
    mid_lw: float = 2.2,
    alpha: float = 0.16,
    label: str | None = None,
) -> None:
    """Draw a low-high scenario band with its edges and the mid line.

    Args:
        ax: Axes to draw on.
        years: x values.
        low: Lower bound per year.
        mid: Mid assumption per year.
        high: Upper bound per year.
        colour: Colour of band and lines.
        mid_lw: Line width of the mid line.
        alpha: Opacity of the band.
        label: Legend label of the mid line.
    """
    ax.fill_between(years, low, high, color=colour, alpha=alpha, linewidth=0)
    ax.plot(years, low, color=colour, lw=0.9, alpha=0.6)
    ax.plot(years, high, color=colour, lw=0.9, alpha=0.6)
    ax.plot(years, mid, color=colour, lw=mid_lw, label=label)


# --------------------------------------------------------------------------------------------
# Technology diffusion rates
# --------------------------------------------------------------------------------------------
def load_annual_rates() -> pd.DataFrame:
    """Read the extracted diffusion rates in long form, one row per technology and year.

    Returns:
        Frame with columns technology, year, low, med, high (fractions), technologies in the
        order of ``config.DIFFUSION_TECHNOLOGIES``.
    """
    wide = load_diffusion_rates()
    frames = [
        pd.DataFrame(
            {
                "technology": tech,
                "year": wide["year"],
                **{c: wide[rate_column(tech, c)] for c in CASES},
            }
        )
        for tech, _ in cfg.DIFFUSION_TECHNOLOGIES.values()
    ]
    return pd.concat(frames, ignore_index=True)


def _technologies(annual: pd.DataFrame) -> list[str]:
    """Technologies of the long diffusion table, in table order.

    Args:
        annual: Frame as returned by ``load_annual_rates``.

    Returns:
        The distinct technology names.
    """
    return list(dict.fromkeys(annual["technology"]))


def _band_series(data: pd.DataFrame, columns: list[str]) -> tuple[np.ndarray, ...]:
    """Years and three bound columns of one series, as percent.

    Args:
        data: Frame of one series with a "year" column.
        columns: Low, mid and high columns, as fractions.

    Returns:
        Arrays years, low, mid, high.
    """
    series = data.sort_values("year")
    return (series["year"].to_numpy(), *(series[c].to_numpy() * 100.0 for c in columns))


def _rate_series(annual: pd.DataFrame, tech: str) -> tuple[np.ndarray, ...]:
    """Years and low/med/high diffusion rates (percent) of one technology.

    Args:
        annual: Frame as returned by ``load_annual_rates``.
        tech: Technology (parameter) name.

    Returns:
        Arrays years, low, mid, high.
    """
    return _band_series(annual[annual["technology"] == tech], CASES)


# --------------------------------------------------------------------------------------------
# Efficiency improvements
# --------------------------------------------------------------------------------------------
def load_efficiency_assumptions() -> pd.DataFrame:
    """Read the external efficiency-assumptions table (annual improvement rates in %/yr).

    Returns:
        The table with the columns of ``EFFICIENCY_COLUMNS``.

    Raises:
        ValueError: If a column is missing.
    """
    df = pd.read_csv(cfg.EFFICIENCY_ASSUMPTIONS_CSV)
    df.columns = df.columns.str.strip()
    missing = [c for c in EFFICIENCY_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"{cfg.EFFICIENCY_ASSUMPTIONS_CSV} is missing columns: {missing}")
    return df[EFFICIENCY_COLUMNS]


def load_ore_grade() -> tuple[pd.DataFrame, dict[str, tuple[np.ndarray, np.ndarray]]]:
    """Read the ore-grade scenarios and the historic weighted-average grades.

    Returns:
        The scenario rows of the plotted commodities over ``ORE_PROJECTION_START``..``END_YEAR``
        (percent), and per commodity the (years, grades in percent) of the historic line (1991-2025).
    """
    df = pd.read_csv(cfg.ORE_GRADE_CSV)
    df.columns = df.columns.str.strip()
    df = df[
        df["commodity"].isin(ORE_GRADE_COMMODITIES) & df["year"].between(ORE_PROJECTION_START, END_YEAR)
    ].copy()

    hist = pd.read_csv(cfg.ORE_GRADE_HISTORIC_CSV, header=[0, 1], index_col=0)
    hist = hist[hist.index.astype(str).str.isdigit()]
    years = hist.index.astype(int).to_numpy()
    historic = {}
    for commodity in ORE_GRADE_COMMODITIES:
        grades = pd.to_numeric(hist[(commodity, "weighted_avg_ore_grade_pct")], errors="coerce").to_numpy()
        mask = ~np.isnan(grades)
        historic[commodity] = (years[mask], grades[mask])
    return df, historic


def compute_annual_efficiency(assumptions: pd.DataFrame) -> pd.DataFrame:
    """Cumulative improvement, accumulated linearly from 0% in START_YEAR.

    Args:
        assumptions: Frame as returned by ``load_efficiency_assumptions``.

    Returns:
        Long frame with parameter, model_parameter, stage, year, improvement and its lower/upper bound
        (fractions).
    """
    years = np.arange(START_YEAR, END_YEAR + 1)
    elapsed = years - START_YEAR
    frames = []
    for row in assumptions.itertuples(index=False):
        frames.append(
            pd.DataFrame(
                {
                    "parameter": row.parameter,
                    "model_parameter": row.model_parameter,
                    "stage": row.stage,
                    "year": years,
                    "improvement": row.mid_pct_per_year / 100.0 * elapsed,
                    "improvement_lower": row.low_pct_per_year / 100.0 * elapsed,
                    "improvement_upper": row.high_pct_per_year / 100.0 * elapsed,
                }
            )
        )
    return pd.concat(frames, ignore_index=True)


def _efficiency_series(annual_eff: pd.DataFrame, parameter: str, stage: str) -> tuple[np.ndarray, ...]:
    """Years and low/mid/high cumulative improvement (percent) of one parameter and stage.

    Args:
        annual_eff: Frame as returned by ``compute_annual_efficiency``.
        parameter: Parameter name.
        stage: Stage name.

    Returns:
        Arrays years, low, mid, high.
    """
    series = annual_eff[(annual_eff["parameter"] == parameter) & (annual_eff["stage"] == stage)]
    return _band_series(series, ["improvement_lower", "improvement", "improvement_upper"])


def self_check_efficiency(assumptions: pd.DataFrame, annual_eff: pd.DataFrame) -> None:
    """Assert that the annual efficiency table is complete, starts at 0 and is ordered low <= mid <= high.

    Args:
        assumptions: Frame as returned by ``load_efficiency_assumptions``.
        annual_eff: Frame as returned by ``compute_annual_efficiency``.
    """
    span = END_YEAR - START_YEAR
    for row in assumptions.itertuples(index=False):
        sub = annual_eff[
            (annual_eff["parameter"] == row.parameter) & (annual_eff["stage"] == row.stage)
        ].sort_values("year")
        assert len(sub) == span + 1, (row.parameter, row.stage)
        first = sub.iloc[0]
        assert first["year"] == START_YEAR and first["improvement"] == 0.0, (
            row.parameter,
            row.stage,
        )
        last = sub.iloc[-1]
        assert abs(last["improvement"] - row.mid_pct_per_year / 100.0 * span) < 1e-12, (
            row.parameter,
            row.stage,
        )
        for col in ("improvement_lower", "improvement", "improvement_upper"):
            assert np.all(np.diff(sub[col].to_numpy()) >= -1e-12), (
                row.parameter,
                row.stage,
                col,
            )
        assert (sub["improvement_lower"] <= sub["improvement"] + 1e-12).all(), (
            row.parameter,
            row.stage,
        )
        assert (sub["improvement"] <= sub["improvement_upper"] + 1e-12).all(), (
            row.parameter,
            row.stage,
        )


# --------------------------------------------------------------------------------------------
# Combined overview figure
# --------------------------------------------------------------------------------------------
def _sparse_year_formatter(keep: set[int]) -> FuncFormatter:
    """Label only the given years; other major ticks/gridlines stay but render blank.

    Args:
        keep: Years to label.

    Returns:
        The formatter.
    """
    keep = {int(y) for y in keep}
    return FuncFormatter(lambda x, pos: f"{int(round(x))}" if int(round(x)) in keep else "")


def _style_panel(ax: Axes) -> None:
    """Grid, spines and percent y-formatter shared by every overview panel (x-axis set per group).

    Args:
        ax: The panel.
    """
    ax.yaxis.set_major_formatter(PercentFormatter())
    ax.grid(True, color="#b0b0b0", lw=0.3)
    ax.set_axisbelow(True)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)


def _overview_rows() -> tuple[float, dict[str, tuple[float, float]]]:
    """Canvas height and the vertical extent of each overview panel block, from OVERVIEW_LAYOUT_MM.

    Returns:
        Canvas height in mm, and per block ("diffusion", "efficiency", "ore_grade") its
        (top, bottom) as fractions of the canvas height.
    """
    mm = OVERVIEW_LAYOUT_MM
    blocks = [
        ("diffusion", 2 * mm["row"] + mm["diffusion_gap"], mm["top"]),
        ("efficiency", mm["row"], mm["a_to_b"]),
        ("ore_grade", mm["row"], mm["b_to_c"]),
    ]
    height = sum(size + gap for _, size, gap in blocks) + mm["bottom"]
    extents, y = {}, height
    for name, size, gap in blocks:
        y -= gap
        extents[name] = (y / height, (y - size) / height)
        y -= size
    return height, extents


def plot_overview(
    annual: pd.DataFrame,
    annual_eff: pd.DataFrame,
    ore_df: pd.DataFrame,
    ore_historic: dict[str, tuple[np.ndarray, np.ndarray]],
    out_path: Path,
) -> None:
    """One overview figure stacking three parameter groups, each with its own shared x-axis.

    a) diffusion rates (2x5, 2025-2050, without ``OVERVIEW_EXCLUDED_TECHNOLOGIES``), b) efficiency
    improvements (1x5, 2025-2050, shared 0-40% y-axis), c) ore-grade decline (1x5, 1990-2050, with the
    historic grade as a black line). Every panel row has the same height and each group one colour
    family. The canvas is ``OVERVIEW_WIDTH_MM`` wide and exported with ``bbox`` standard, so it matches
    the specified size exactly.

    Args:
        annual: Frame as returned by ``load_annual_rates``.
        annual_eff: Frame as returned by ``compute_annual_efficiency``.
        ore_df: Scenario frame from ``load_ore_grade``.
        ore_historic: Historic grades from ``load_ore_grade``.
        out_path: Output PNG.
    """
    ncols = OVERVIEW_NCOLS
    height_mm, extents = _overview_rows()
    diffusion_hspace = OVERVIEW_LAYOUT_MM["diffusion_gap"] / OVERVIEW_LAYOUT_MM["row"]
    with plt.rc_context(OVERVIEW_STYLE):
        fig = plt.figure(figsize=(OVERVIEW_WIDTH_MM / 25.4, height_mm / 25.4))
        grid = {"left": 0.10, "right": 0.96, "wspace": 0.30}
        top, bottom = extents["diffusion"]
        gs_diff = fig.add_gridspec(2, ncols, top=top, bottom=bottom, hspace=diffusion_hspace, **grid)
        top, bottom = extents["efficiency"]
        gs_eff = fig.add_gridspec(1, ncols, top=top, bottom=bottom, **grid)
        top, bottom = extents["ore_grade"]
        gs_ore = fig.add_gridspec(1, ncols, top=top, bottom=bottom, **grid)

        # a) diffusion rates -- 2x5, shared x (2025-2050) and shared y (0-105%), navy family.
        technologies = [t for t in _technologies(annual) if t not in OVERVIEW_EXCLUDED_TECHNOLOGIES]
        diff_colours = _tints(CATEGORY_HUE["diffusion"], len(technologies))
        diff_axes, anchor = [], None
        for r in range(2):
            rowaxes = []
            for c in range(ncols):
                ax = fig.add_subplot(gs_diff[r, c], sharex=anchor, sharey=anchor)
                anchor = anchor or ax
                rowaxes.append(ax)
            diff_axes.append(rowaxes)
        for i, tech in enumerate(technologies):
            ax = diff_axes[i // ncols][i % ncols]
            _plot_band(ax, *_rate_series(annual, tech), diff_colours[i], mid_lw=1.6, alpha=0.18)
            ax.set_title(textwrap.fill(_display_name(tech), 18), fontsize=7)
            _style_panel(ax)
            if i % ncols != 0:
                ax.tick_params(labelleft=False)
        anchor.set_ylim(0, 105)
        anchor.set_xlim(START_YEAR, END_YEAR)
        anchor.set_xticks(range(START_YEAR, END_YEAR + 1, 5))
        diff_axes[0][0].set_ylabel("Diffusion rate")
        diff_axes[1][0].set_ylabel("Diffusion rate")
        for c in range(ncols):  # x labels on the lower diffusion row only
            diff_axes[0][c].tick_params(labelbottom=False)
            diff_axes[1][c].tick_params(labelbottom=True)
            diff_axes[1][c].set_xlabel("Year")
            diff_axes[1][c].xaxis.set_major_formatter(_sparse_year_formatter({START_YEAR, END_YEAR}))

        # b) efficiency improvements -- 1x5, shared x (2025-2050) and shared y (0-40%), purple family.
        eff_panels = [
            (
                "Energy efficiency\n(Mining/Concentration)",
                "Energy efficiency",
                "Mining/Concentration",
            ),
            (
                "Energy efficiency\n(Purification/Refining)",
                "Energy efficiency",
                "Purification/Refining",
            ),
            (
                "Material efficiency\n(Mining/Concentration &\nPurification/Refining)",
                "Material efficiency",
                "Mining/Concentration",
            ),
            (
                "Recovery efficiency\n(Mining/Concentration)",
                "Recovery efficiency",
                "Mining/Concentration",
            ),
            (
                "Recovery efficiency\n(Purification/Refining)",
                "Recovery efficiency",
                "Purification/Refining",
            ),
        ]
        eff_colours = _tints(CATEGORY_HUE["efficiency"], len(eff_panels))
        eff_axes, eff_anchor = [], None
        for c in range(len(eff_panels)):
            ax = fig.add_subplot(gs_eff[0, c], sharex=eff_anchor, sharey=eff_anchor)
            eff_anchor = eff_anchor or ax
            eff_axes.append(ax)
        for c, (title, param, stage) in enumerate(eff_panels):
            ax = eff_axes[c]
            _plot_band(
                ax,
                *_efficiency_series(annual_eff, param, stage),
                eff_colours[c],
                mid_lw=1.6,
                alpha=0.18,
            )
            ax.set_title(title, fontsize=7)
            ax.set_xlabel("Year")
            _style_panel(ax)
            ax.xaxis.set_major_formatter(_sparse_year_formatter({START_YEAR, END_YEAR}))
            if c != 0:
                ax.tick_params(labelleft=False)
        eff_anchor.set_ylim(0, 40)
        eff_anchor.set_xlim(START_YEAR, END_YEAR)
        eff_anchor.set_xticks(range(START_YEAR, END_YEAR + 1, 5))
        eff_axes[0].set_ylabel("Cumulative efficiency\nimprovement")  # two lines: fits the row height

        # c) ore-grade decline -- 1x5 aligned with a)/b), shared x (1990-2050), one colour (orange) + black historic.
        ore_colour = CATEGORY_HUE["ore_grade"]
        ore_axes, ore_anchor = [], None
        for c in range(len(ORE_GRADE_COMMODITIES)):
            ax = fig.add_subplot(gs_ore[0, c], sharex=ore_anchor)
            ore_anchor = ore_anchor or ax
            ore_axes.append(ax)
        for c, commodity in enumerate(ORE_GRADE_COMMODITIES):
            ax = ore_axes[c]
            series = ore_df[ore_df["commodity"] == commodity].sort_values("year")
            years = series["year"].to_numpy()
            low = series["ore_grade_pct_min"].to_numpy()
            mid = series["ore_grade_pct_mid"].to_numpy()
            high = series["ore_grade_pct_max"].to_numpy()
            hist_years, hist_grades = ore_historic[commodity]
            ax.plot(hist_years, hist_grades, color="black", lw=1.2)
            _plot_band(ax, years, low, mid, high, ore_colour, mid_lw=1.6, alpha=0.20)
            lo = min(low.min(), hist_grades.min())
            hi = max(high.max(), hist_grades.max())
            pad = (hi - lo) * 0.10
            ax.set_ylim(0 if commodity == "gold" else lo - pad, hi + pad)  # gold axis starts at zero
            ax.set_title(commodity.capitalize(), fontsize=7)
            ax.set_xlabel("Year")
            _style_panel(ax)
            ax.xaxis.set_major_formatter(_sparse_year_formatter({1990, 2020, END_YEAR}))
            sci = ScalarFormatter(useMathText=True)  # scientific notation, per-panel exponent
            sci.set_powerlimits((0, 0))
            ax.yaxis.set_major_formatter(sci)
        ore_anchor.set_xlim(1990, END_YEAR)
        ore_anchor.set_xticks(range(1990, END_YEAR + 1, 10))
        ore_axes[0].set_ylabel("Ore grade")

        handles = [
            Line2D([], [], color="0.15", lw=1.6, label="Mid assumption"),
            Patch(facecolor="0.5", alpha=0.35, label="Scenario space (low–high)"),
            Line2D([], [], color="black", lw=1.2, label="Historic ore grade"),
        ]
        fig.legend(
            handles=handles,
            loc="lower center",
            ncol=3,
            frameon=False,
            bbox_to_anchor=(0.5, 0.005),
        )

        # Group labels a) b) c) at the top-left of each group's first row.
        fig.canvas.draw()
        for label, ax in (
            ("a)", diff_axes[0][0]),
            ("b)", eff_axes[0]),
            ("c)", ore_axes[0]),
        ):
            pos = ax.get_position()
            fig.text(
                pos.x0 - 0.058,
                pos.y1 + 0.010,
                label,
                fontsize=9,
                fontweight="bold",
                ha="left",
                va="bottom",
            )

        fig.savefig(out_path)
        plt.close(fig)


# --------------------------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------------------------
def main() -> None:
    """Draw the overview figure and write the annual efficiency table."""
    for directory in (cfg.EFFICIENCY_TABLE_DIR, cfg.PROJECTIONS_FIG_DIR):
        directory.mkdir(parents=True, exist_ok=True)

    annual = load_annual_rates()  # checked on load (check_diffusion_rates)

    eff_assumptions = load_efficiency_assumptions()
    annual_eff = compute_annual_efficiency(eff_assumptions)
    annual_eff.round({"improvement": 6, "improvement_lower": 6, "improvement_upper": 6}).to_csv(
        cfg.ANNUAL_EFFICIENCY_CSV, index=False
    )

    self_check_efficiency(eff_assumptions, annual_eff)

    ore_df, ore_historic = load_ore_grade()
    plot_overview(annual, annual_eff, ore_df, ore_historic, cfg.OVERVIEW_FIG)

    print("Read:")
    for path in (
        cfg.DIFFUSION_RATES_CSV,
        cfg.EFFICIENCY_ASSUMPTIONS_CSV,
        cfg.ORE_GRADE_CSV,
        cfg.ORE_GRADE_HISTORIC_CSV,
    ):
        print(f"  {path}")
    print("Wrote:")
    for path in (
        cfg.ANNUAL_EFFICIENCY_CSV,
        cfg.OVERVIEW_FIG,
    ):
        print(f"  {path}")


if __name__ == "__main__":
    main()
