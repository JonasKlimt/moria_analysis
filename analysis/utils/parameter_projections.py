"""Parameter projections 2025-2050: technology diffusion rates, efficiency improvements, ore grades.

Standalone module of the simplified-minerals pipeline. It reads the assumptions produced upstream
and writes:

    results/tables/efficiency_improvements/annual_efficiency_improvements.csv - cumulative improvements 2025-2050 (mid + bounds)
    results/figures/parameter_projections/diffusion_rates/annual_diffusion_rates.png            - fan chart, all technologies
    results/figures/parameter_projections/diffusion_rates/annual_diffusion_rates_subplots.png   - one subplot per technology
    results/figures/parameter_projections/efficiency_improvements/annual_efficiency_improvements.png          - all series combined
    results/figures/parameter_projections/efficiency_improvements/annual_efficiency_improvements_subplots.png - one subplot per parameter and stage
    results/figures/parameter_projections/overview_parameter_projections.png - combined diffusion + efficiency + ore-grade figure

Inputs:

    data/parameters/technology_diffusion_assumptions/technology_diffusion_rates.csv - annual
        low/med/high diffusion rates (fractions) per technology, taken verbatim from the SI excel
        by analysis/utils/extract_diffusion_rates.py (no diffusion model is fitted here)
    data/parameters/efficiency_assumptions/efficiency_parameter_assumption.csv - parameter,
        model_parameter, stage, low_pct_per_year, mid_pct_per_year, high_pct_per_year
    data/parameters/ore_grade_assumptions/scenario_production_ore_grade_average.csv - commodity,
        year, ore_grade_pct_min/mid/max (percent); current grade read from
        parameter_assumptions.xlsx ('default')
    data/parameters/ore_grade_assumptions/weighted_ore_grade_summary.csv - historic
        weighted-average ore grades (two-level header; weighted_avg_ore_grade_pct per
        commodity, 1991-2025)

Efficiency model: improvements accumulate linearly (added up, not compounded) from 0% in
START_YEAR, so a 1%/yr rate gives a 25% improvement by 2050:

    improvement(year) = rate_per_year * (year - START_YEAR)

The mid rate gives the central line, the low/high rates the band.

Run in the premise_bw25 conda environment (the one with matplotlib):

    python analysis/utils/parameter_projections.py
"""

from __future__ import annotations

import math
import sys
import textwrap
from pathlib import Path

import numpy as np
import pandas as pd
import openpyxl
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter, FuncFormatter, ScalarFormatter
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

# this file lives in <repo>/analysis/utils/; config.py sits one level up in <repo>/analysis/
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as cfg
from utils import plot_style as ps
from utils.extract_diffusion_rates import CASES, load_diffusion_rates, rate_column

START_YEAR = 2025
END_YEAR = 2050

EFFICIENCY_COLUMNS = [
    "parameter",
    "model_parameter",
    "stage",
    "low_pct_per_year",
    "mid_pct_per_year",
    "high_pct_per_year",
]

# Ore-grade decline: commodities plotted (from the scenario CSV) and the parameter_assumptions.xlsx
# row each maps to for its current-grade ("default") value. nickel sulfide and laterite share an
# identical default, so either row gives the same numbers.
ORE_GRADE_COMMODITIES = ["copper", "lead", "nickel", "zinc", "gold"]
ORE_PROJECTION_START = 2020  # ore-grade projection band starts here (overlaps the historic line)
COMMODITY_EXCEL_PARAM = {
    "copper": "ore grade copper",
    "lead": "ore grade lead",
    "nickel": "ore grade nickel sulfide",
    "zinc": "ore grade zinc",
    "gold": "ore grade gold",
}

# Series colours of the standalone figures: the 12 contribution-group colours of the other
# figures (plot_style.CONTRIBUTION_GROUPS, CVD-checked as a set), bound to series in file order.
PALETTE = [colour for _, _, colour in ps.CONTRIBUTION_GROUPS]


def _group_colour(group: str) -> str:
    """Colour of one group in plot_style.CONTRIBUTION_GROUPS."""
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
OVERVIEW_EXCLUDED_TECHNOLOGIES = {"H2 plasma reduction FeNi", "Low consumable anode use"}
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
    """Parameter name with a capital first letter, for titles and legends."""
    return name[:1].upper() + name[1:]


def _plot_band(
    ax, years, low, mid, high, colour, mid_lw: float = 2.2, alpha: float = 0.16, label=None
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
            {"technology": tech, "year": wide["year"], **{c: wide[rate_column(tech, c)] for c in CASES}}
        )
        for tech, _ in cfg.DIFFUSION_TECHNOLOGIES.values()
    ]
    return pd.concat(frames, ignore_index=True)


def _technologies(annual: pd.DataFrame) -> list[str]:
    """Technologies of the long diffusion table, in table order."""
    return list(dict.fromkeys(annual["technology"]))


def _rate_series(annual: pd.DataFrame, tech: str) -> tuple[np.ndarray, ...]:
    """Years and low/med/high diffusion rates (percent) of one technology.

    Args:
        annual: Frame as returned by ``load_annual_rates``.
        tech: Technology (parameter) name.

    Returns:
        Arrays years, low, mid, high.
    """
    d = annual[annual["technology"] == tech].sort_values("year")
    return (d["year"].to_numpy(), *(d[c].to_numpy() * 100.0 for c in CASES))


def _add_scenario_legend(fig) -> None:
    """Single figure-level legend explaining the mid line and the scenario band. Placed at the
    bottom; call before tight_layout(rect=...)."""
    handles = [
        Line2D([], [], color="0.15", lw=2.2, label="Mid assumption"),
        Patch(facecolor="0.5", alpha=0.35, label="Scenario space (low–high)"),
    ]
    fig.legend(handles=handles, loc="lower center", ncol=len(handles), frameon=False, fontsize=9)


def plot_annual_rates(annual: pd.DataFrame, out_path) -> None:
    """Fan chart of every technology's diffusion rate in one axes.

    Args:
        annual: Frame as returned by ``load_annual_rates``.
        out_path: Output PNG.
    """
    fig, ax = plt.subplots(figsize=(11, 6.5))

    for i, tech in enumerate(_technologies(annual)):
        _plot_band(ax, *_rate_series(annual, tech), PALETTE[i % len(PALETTE)], label=_display_name(tech))

    ax.set_xlim(START_YEAR, END_YEAR)
    ax.set_ylim(0, 100)
    ax.set_xlabel("Year")
    ax.set_ylabel("Technology diffusion rate")
    ax.yaxis.set_major_formatter(PercentFormatter())

    ax.grid(True, color="0.9", lw=0.6)
    ax.set_axisbelow(True)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    ax.legend(
        title="Parameter (technology)",
        fontsize=8,
        title_fontsize=9,
        frameon=False,
        loc="center left",
        bbox_to_anchor=(1.01, 0.5),
    )
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def plot_annual_rates_subplots(annual: pd.DataFrame, out_path) -> None:
    """One subplot per technology (same colours as the combined fan-chart); the technology
    name is the subplot title.

    Args:
        annual: Frame as returned by ``load_annual_rates``.
        out_path: Output PNG.
    """
    technologies = _technologies(annual)
    n = len(technologies)
    ncols = math.ceil(math.sqrt(n))
    nrows = math.ceil(n / ncols)

    fig, axes = plt.subplots(nrows, ncols, figsize=(3.3 * ncols, 2.8 * nrows), sharex=True, sharey=True)
    axes = np.atleast_1d(axes).ravel()

    for i, tech in enumerate(technologies):
        ax = axes[i]
        _plot_band(ax, *_rate_series(annual, tech), PALETTE[i % len(PALETTE)])

        ax.set_title(_display_name(tech), fontsize=9)
        ax.set_xlim(START_YEAR, END_YEAR)
        ax.set_ylim(0, 100)
        ax.yaxis.set_major_formatter(PercentFormatter())
        ax.grid(True, color="0.9", lw=0.6)
        ax.set_axisbelow(True)
        for spine in ("top", "right"):
            ax.spines[spine].set_visible(False)

    for ax in axes[n:]:
        ax.set_visible(False)

    # Last visible subplot in each column gets the x-axis ticks/label; the rest are hidden
    # (sharex only aligns limits, it doesn't manage label visibility on its own).
    for col in range(ncols):
        col_indices = [i for i in range(col, n, ncols)]
        if not col_indices:
            continue
        last_i = col_indices[-1]
        for i in col_indices:
            ax = axes[i]
            is_last = i == last_i
            ax.tick_params(axis="x", labelbottom=is_last)
            ax.set_xlabel("Year" if is_last else "")

    for i, tech in enumerate(technologies):
        if i % ncols == 0:
            axes[i].set_ylabel("Diffusion rate")

    _add_scenario_legend(fig)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)


# --------------------------------------------------------------------------------------------
# Efficiency improvements
# --------------------------------------------------------------------------------------------
def load_efficiency_assumptions() -> pd.DataFrame:
    """Read the external efficiency-assumptions table (annual improvement rates in %/yr)."""
    df = pd.read_csv(cfg.EFFICIENCY_ASSUMPTIONS_CSV)
    df.columns = df.columns.str.strip()
    missing = [c for c in EFFICIENCY_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"{cfg.EFFICIENCY_ASSUMPTIONS_CSV} is missing columns: {missing}")
    return df[EFFICIENCY_COLUMNS]


def load_ore_grade():
    """Return (ore_df, meta, historic):
    ore_df   - ore-grade scenario rows for the plotted commodities over ORE_PROJECTION_START..END_YEAR (percent)
    meta     - meta[commodity] = {default_pct} from parameter_assumptions.xlsx
               ('default' = current 2025 grade), fraction->percent
    historic - historic[commodity] = (years, grades_pct) weighted-average grades (1991-2025)."""
    df = pd.read_csv(cfg.ORE_GRADE_CSV)
    df.columns = df.columns.str.strip()
    df = df[
        df["commodity"].isin(ORE_GRADE_COMMODITIES) & df["year"].between(ORE_PROJECTION_START, END_YEAR)
    ].copy()

    ws = openpyxl.load_workbook(cfg.PARAMETER_EXCEL, data_only=True)["parameters"]
    header = [c.value for c in ws[1]]
    col = {name: i for i, name in enumerate(header)}
    excel = {row[col["parameters"]]: row[col["default"]] for row in ws.iter_rows(min_row=2, values_only=True)}
    meta = {}
    for commodity in ORE_GRADE_COMMODITIES:
        default = excel[COMMODITY_EXCEL_PARAM[commodity]]
        meta[commodity] = {"default_pct": default * 100.0}

    hist = pd.read_csv(cfg.ORE_GRADE_HISTORIC_CSV, header=[0, 1], index_col=0)
    hist = hist[hist.index.astype(str).str.isdigit()]
    years = hist.index.astype(int).to_numpy()
    historic = {}
    for commodity in ORE_GRADE_COMMODITIES:
        grades = pd.to_numeric(hist[(commodity, "weighted_avg_ore_grade_pct")], errors="coerce").to_numpy()
        mask = ~np.isnan(grades)
        historic[commodity] = (years[mask], grades[mask])
    return df, meta, historic


def efficiency_colours(assumptions: pd.DataFrame) -> dict:
    """Colour per (parameter, stage) series, fixed by file order and shared across both figures."""
    return {
        (row.parameter, row.stage): PALETTE[i % len(PALETTE)]
        for i, row in enumerate(assumptions.itertuples(index=False))
    }


def compute_annual_efficiency(assumptions: pd.DataFrame) -> pd.DataFrame:
    """Cumulative improvement, accumulated linearly from 0% in START_YEAR."""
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


def _efficiency_series(annual_eff: pd.DataFrame, parameter: str, stage: str):
    d = annual_eff[(annual_eff["parameter"] == parameter) & (annual_eff["stage"] == stage)].sort_values(
        "year"
    )
    return (
        d["year"].to_numpy(),
        d["improvement_lower"].to_numpy() * 100.0,
        d["improvement"].to_numpy() * 100.0,
        d["improvement_upper"].to_numpy() * 100.0,
    )


def plot_efficiency(annual_eff: pd.DataFrame, assumptions: pd.DataFrame, out_path) -> None:
    colours = efficiency_colours(assumptions)
    fig, ax = plt.subplots(figsize=(11, 6.5))

    for row in assumptions.itertuples(index=False):
        colour = colours[(row.parameter, row.stage)]
        years, low, central, high = _efficiency_series(annual_eff, row.parameter, row.stage)
        ax.fill_between(years, low, high, color=colour, alpha=0.16, linewidth=0)
        ax.plot(years, low, color=colour, lw=0.9, alpha=0.6)
        ax.plot(years, high, color=colour, lw=0.9, alpha=0.6)
        ax.plot(years, central, color=colour, lw=2.2, label=f"{row.parameter} ({row.stage})")

    ax.set_xlim(START_YEAR, END_YEAR)
    ax.set_ylim(bottom=0)
    ax.set_xlabel("Year")
    ax.set_ylabel("Cumulative efficiency improvement")
    ax.yaxis.set_major_formatter(PercentFormatter())
    ax.grid(True, color="0.9", lw=0.6)
    ax.set_axisbelow(True)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    ax.legend(
        title="Parameter (stage)",
        fontsize=8,
        title_fontsize=9,
        frameon=False,
        loc="center left",
        bbox_to_anchor=(1.01, 0.5),
    )
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def plot_efficiency_subplots(annual_eff: pd.DataFrame, assumptions: pd.DataFrame, out_path) -> None:
    """One subplot per parameter and stage, parameters across columns and stages down rows.
    Each panel is scaled to its own data, since the series span very different magnitudes."""
    colours = efficiency_colours(assumptions)
    parameters = list(dict.fromkeys(assumptions["parameter"]))
    stages = list(dict.fromkeys(assumptions["stage"]))
    nrows, ncols = len(stages), len(parameters)

    fig, axes = plt.subplots(nrows, ncols, figsize=(4.2 * ncols, 3.2 * nrows), sharex=True, squeeze=False)

    used = set()
    for row in assumptions.itertuples(index=False):
        r, c = stages.index(row.stage), parameters.index(row.parameter)
        used.add((r, c))
        ax = axes[r][c]
        colour = colours[(row.parameter, row.stage)]
        years, low, central, high = _efficiency_series(annual_eff, row.parameter, row.stage)
        ax.fill_between(years, low, high, color=colour, alpha=0.16, linewidth=0)
        ax.plot(years, low, color=colour, lw=0.9, alpha=0.6)
        ax.plot(years, high, color=colour, lw=0.9, alpha=0.6)
        ax.plot(years, central, color=colour, lw=2.2)
        ax.set_ylim(bottom=0)

        ax.set_title(f"{row.parameter}\n({row.stage})", fontsize=9)
        ax.set_xlim(START_YEAR, END_YEAR)
        ax.yaxis.set_major_formatter(PercentFormatter())
        ax.grid(True, color="0.9", lw=0.6)
        ax.set_axisbelow(True)
        for spine in ("top", "right"):
            ax.spines[spine].set_visible(False)
        if r == nrows - 1:
            ax.set_xlabel("Year")
        if c == 0:
            ax.set_ylabel("Cumulative efficiency improvement", fontsize=9)

    for r in range(nrows):
        for c in range(ncols):
            if (r, c) not in used:
                axes[r][c].set_visible(False)

    _add_scenario_legend(fig)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def self_check_efficiency(assumptions: pd.DataFrame, annual_eff: pd.DataFrame) -> None:
    span = END_YEAR - START_YEAR
    for row in assumptions.itertuples(index=False):
        sub = annual_eff[
            (annual_eff["parameter"] == row.parameter) & (annual_eff["stage"] == row.stage)
        ].sort_values("year")
        assert len(sub) == span + 1, (row.parameter, row.stage)
        first = sub.iloc[0]
        assert first["year"] == START_YEAR and first["improvement"] == 0.0, (row.parameter, row.stage)
        last = sub.iloc[-1]
        assert abs(last["improvement"] - row.mid_pct_per_year / 100.0 * span) < 1e-12, (
            row.parameter,
            row.stage,
        )
        for col in ("improvement_lower", "improvement", "improvement_upper"):
            assert np.all(np.diff(sub[col].to_numpy()) >= -1e-12), (row.parameter, row.stage, col)
        assert (sub["improvement_lower"] <= sub["improvement"] + 1e-12).all(), (row.parameter, row.stage)
        assert (sub["improvement"] <= sub["improvement_upper"] + 1e-12).all(), (row.parameter, row.stage)


# --------------------------------------------------------------------------------------------
# Combined overview figure
# --------------------------------------------------------------------------------------------
def _sparse_year_formatter(keep):
    """Label only the given years; other major ticks/gridlines stay but render blank."""
    keep = {int(y) for y in keep}
    return FuncFormatter(lambda x, pos: f"{int(round(x))}" if int(round(x)) in keep else "")


def _style_panel(ax) -> None:
    """Grid, spines and percent y-formatter shared by every overview panel (x-axis set per group)."""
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


def plot_overview(annual, annual_eff, eff_assumptions, ore_df, ore_meta, ore_historic, out_path) -> None:
    """One overview figure stacking three parameter groups, each with its own shared x-axis:
    a) diffusion rates (2x5, 2025-2050, without OVERVIEW_EXCLUDED_TECHNOLOGIES), b) efficiency improvements (1x5, 2025-2050, material
    stages merged, shared 0-40% y-axis), c) ore-grade decline (1x5, 1990-2050, with
    the historic weighted-average grade as a black line). Every panel row has the same height;
    each category is coloured within one colour family of the other figures. Year tick labels
    appear on the bottom row of each category.

    Sized to Elsevier's double-column width (OVERVIEW_WIDTH_MM), the generic house-standard
    fallback when no specific journal is named; the height follows from OVERVIEW_LAYOUT_MM.
    figure.dpi and savefig.dpi are kept equal and bbox_inches is left at 'standard' (never
    'tight'), so the exported canvas matches the specified size exactly."""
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
            ("Energy efficiency\n(Mining/Concentration)", "Energy efficiency", "Mining/Concentration"),
            ("Energy efficiency\n(Purification/Refining)", "Energy efficiency", "Purification/Refining"),
            (
                "Material efficiency\n(Mining/Concentration &\nPurification/Refining)",
                "Material efficiency",
                "Mining/Concentration",
            ),
            ("Recovery efficiency\n(Mining/Concentration)", "Recovery efficiency", "Mining/Concentration"),
            ("Recovery efficiency\n(Purification/Refining)", "Recovery efficiency", "Purification/Refining"),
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
                ax, *_efficiency_series(annual_eff, param, stage), eff_colours[c], mid_lw=1.6, alpha=0.18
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
            colour = ore_colour
            d = ore_df[ore_df["commodity"] == commodity].sort_values("year")
            years = d["year"].to_numpy()
            low = d["ore_grade_pct_min"].to_numpy()
            mid = d["ore_grade_pct_mid"].to_numpy()
            high = d["ore_grade_pct_max"].to_numpy()
            hist_years, hist_grades = ore_historic[commodity]
            ax.plot(hist_years, hist_grades, color="black", lw=1.2)
            ax.fill_between(years, low, high, color=colour, alpha=0.20, linewidth=0)
            ax.plot(years, low, color=colour, lw=0.9, alpha=0.6)
            ax.plot(years, high, color=colour, lw=0.9, alpha=0.6)
            ax.plot(years, mid, color=colour, lw=1.6)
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
        fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False, bbox_to_anchor=(0.5, 0.005))

        # Group labels a) b) c) at the top-left of each group's first row.
        fig.canvas.draw()
        for label, ax in (("a)", diff_axes[0][0]), ("b)", eff_axes[0]), ("c)", ore_axes[0])):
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
    for directory in (
        cfg.EFFICIENCY_TABLE_DIR,
        cfg.PROJECTIONS_FIG_DIR,
        cfg.DIFFUSION_FIG_DIR,
        cfg.EFFICIENCY_FIG_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)

    annual = load_annual_rates()  # checked on load (check_diffusion_rates)
    plot_annual_rates(annual, cfg.DIFFUSION_FIG)
    plot_annual_rates_subplots(annual, cfg.DIFFUSION_FIG_SUBPLOTS)

    eff_assumptions = load_efficiency_assumptions()
    annual_eff = compute_annual_efficiency(eff_assumptions)
    annual_eff.round({"improvement": 6, "improvement_lower": 6, "improvement_upper": 6}).to_csv(
        cfg.ANNUAL_EFFICIENCY_CSV, index=False
    )

    self_check_efficiency(eff_assumptions, annual_eff)
    plot_efficiency(annual_eff, eff_assumptions, cfg.EFFICIENCY_FIG)
    plot_efficiency_subplots(annual_eff, eff_assumptions, cfg.EFFICIENCY_FIG_SUBPLOTS)

    ore_df, ore_meta, ore_historic = load_ore_grade()
    plot_overview(annual, annual_eff, eff_assumptions, ore_df, ore_meta, ore_historic, cfg.OVERVIEW_FIG)

    print("Read:")
    for path in (
        cfg.DIFFUSION_RATES_CSV,
        cfg.EFFICIENCY_ASSUMPTIONS_CSV,
        cfg.ORE_GRADE_CSV,
        cfg.ORE_GRADE_HISTORIC_CSV,
        cfg.PARAMETER_EXCEL,
    ):
        print(f"  {path}")
    print("Wrote:")
    for path in (
        cfg.ANNUAL_EFFICIENCY_CSV,
        cfg.DIFFUSION_FIG,
        cfg.DIFFUSION_FIG_SUBPLOTS,
        cfg.EFFICIENCY_FIG,
        cfg.EFFICIENCY_FIG_SUBPLOTS,
        cfg.OVERVIEW_FIG,
    ):
        print(f"  {path}")


if __name__ == "__main__":
    main()
