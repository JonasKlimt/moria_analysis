"""Parameter projections 2025-2050: technology diffusion rates and efficiency improvements.

Standalone module of the simplified-minerals pipeline; not yet wired into the LCA
calculations. It reads the assumptions produced upstream and writes:

    data/parameters/technology_diffusion_assumptions/diffusion_assumptions_calculated_r.csv
        - diffusion assumptions + fitted r
    results/tables/diffusion_rates/annual_diffusion_rates.csv             - annual rates 2025-2050 (central + bounds)
    results/tables/efficiency_improvements/annual_efficiency_improvements.csv - cumulative improvements 2025-2050 (mid + bounds)
    results/figures/parameter_projections/diffusion_rates/annual_diffusion_rates.png            - fan chart, all technologies
    results/figures/parameter_projections/diffusion_rates/annual_diffusion_rates_subplots.png   - one subplot per technology
    results/figures/parameter_projections/efficiency_improvements/annual_efficiency_improvements.png          - all series combined
    results/figures/parameter_projections/efficiency_improvements/annual_efficiency_improvements_subplots.png - one subplot per parameter and stage
    results/figures/parameter_projections/overview_parameter_projections.png - combined diffusion + efficiency + ore-grade figure

Inputs (external, provided by the analysis notebook):

    data/parameters/technology_diffusion_assumptions/diffusion_assumptions.csv - technology,
        model_parameter, promotion_start_year, initial_diffusion_rate, target_diffusion_rate
        (fractions), quality_of_assumption (high/mid/low)
    data/parameters/efficiency_assumptions/efficiency_parameter_assumption.csv - parameter,
        model_parameter, stage, low_pct_per_year, mid_pct_per_year, high_pct_per_year
    data/parameters/ore_grade_assumptions/scenario_production_ore_grade_average.csv - commodity,
        year, ore_grade_pct_min/mid/max (percent); current grade read from
        parameter_assumptions.xlsx ('default')
    data/parameters/ore_grade_assumptions/weighted_ore_grade_summary.csv - historic
        weighted-average ore grades (two-level header; weighted_avg_ore_grade_pct per
        commodity, 1991-2025)

Diffusion model (reproduces Book1.xlsx):

    DR(T) = (target * begin * e^{rT}) / (target + begin * (e^{rT} - 1))

where T = max(0, year - start_year), begin is the initial rate (floored at ZERO_FLOOR where 0,
since a logistic cannot grow away from 0), target is the ceiling, and r the promotion speed.
The logistic only approaches its ceiling asymptotically, so r is fixed by requiring the central
curve to reach SATURATION_FRACTION of the target by END_YEAR:

    r = (1 / T) * ln( DR_end * (target - begin) / (begin * (target - DR_end)) )
    with DR_end = SATURATION_FRACTION * target,  T = END_YEAR - start_year

The lower/upper diffusion bounds combine two sources of uncertainty: r is varied by
-/+ BOUND_FRACTION, and the target is varied by the quality_of_assumption band in percentage
points (high/mid/low -> +/- 5/10/15, capped at 100%). The lower bound pairs r_lower with the
lower target, the upper bound pairs r_upper with the upper target.

Efficiency model: improvements accumulate linearly (added up, not compounded) from 0% in
START_YEAR, so a 1%/yr rate gives a 25% improvement by 2050:

    improvement(year) = rate_per_year * (year - START_YEAR)

The mid rate gives the central line, the low/high rates the band.

Run in the premise_bw25 conda environment (the one with matplotlib):

    python analysis/utils/parameter_projections.py
"""
from __future__ import annotations

import colorsys
import math
import os
import sys
import textwrap

import numpy as np
import pandas as pd
import openpyxl
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter, FuncFormatter, ScalarFormatter
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.gridspec import GridSpec
from matplotlib.colors import to_rgb

# this file lives in <repo>/analysis/utils/; config.py sits one level up in <repo>/analysis/
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config as cfg

START_YEAR = 2025
END_YEAR = 2050
SATURATION_FRACTION = 0.95
ZERO_FLOOR = 0.001            # proxy for a 0% initial rate (a logistic cannot grow away from 0)
BOUND_FRACTION = 0.15

ASSUMPTION_COLUMNS = [
    "technology", "model_parameter", "promotion_start_year",
    "initial_diffusion_rate", "target_diffusion_rate", "quality_of_assumption",
]

EFFICIENCY_COLUMNS = [
    "parameter", "model_parameter", "stage",
    "low_pct_per_year", "mid_pct_per_year", "high_pct_per_year",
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

# quality_of_assumption -> target uncertainty in percentage points (fraction of the 0-1 rate).
QUALITY_TARGET_UNCERTAINTY = {"high": 0.05, "mid": 0.10, "low": 0.15}

# Paul Tol "muted" palette (reserved grey swapped for dark brown): colour-blind-safe, worst
# all-pairs CVD deltaE 15.6 under protanopia/deuteranopia. Bound to series in file order.
PALETTE = [
    "#332288", "#88CCEE", "#44AA99", "#117733", "#999933",
    "#DDCC77", "#CC6677", "#882255", "#AA4499", "#661100",
]

# Overview figure only: each category uses one hue, its subplots shaded slightly differently.
# Leiden University "Hoofdkleuren" -- medicine blue (diffusion) and science orange (ore grade)
# are the verified 2-group shade-family pair (worst-case CAM02-UCS deltaE 22.7 under simulated
# colour vision deficiency). Efficiency uses social purple: the three groups are separate,
# spatially distinct panel rows (each individually CVD-safe via its own lightness ramp), so
# strict pairwise hue separation between groups is a lower priority than within a group.
CATEGORY_HUE = {"diffusion": "#0E67B9", "efficiency": "#6433AB", "ore_grade": "#BE4500"}

# Overview figure canvas: Elsevier's generic house standard (the plotting skill's documented
# fallback when no specific journal is named) -- double-column width, capped height.
OVERVIEW_WIDTH_MM = 190
OVERVIEW_HEIGHT_MM = 210  # within Elsevier's 240 mm max-height ceiling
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


def _hue_shades(hex_base: str, n: int, l_lo: float = 0.38, l_hi: float = 0.62):
    """n colours of one hue, varied only in lightness (same hue/saturation as hex_base)."""
    h, _, s = colorsys.rgb_to_hls(*to_rgb(hex_base))
    lights = [(l_lo + l_hi) / 2] if n == 1 else np.linspace(l_lo, l_hi, n)
    return [colorsys.hls_to_rgb(h, li, s) for li in lights]


# --------------------------------------------------------------------------------------------
# Technology diffusion rates
# --------------------------------------------------------------------------------------------
def load_assumptions() -> pd.DataFrame:
    """Read the external diffusion-assumptions table."""
    df = pd.read_csv(cfg.DIFFUSION_ASSUMPTIONS_CSV)
    df.columns = df.columns.str.strip()
    missing = [c for c in ASSUMPTION_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"{cfg.DIFFUSION_ASSUMPTIONS_CSV} is missing columns: {missing}")
    return df[ASSUMPTION_COLUMNS]


def solve_r(start_year: int, begin_effective: float, target: float) -> float:
    T = END_YEAR - start_year
    dr_end = SATURATION_FRACTION * target
    return (1.0 / T) * np.log(dr_end * (target - begin_effective) / (begin_effective * (target - dr_end)))


def diffusion_rate(year, start_year, begin_effective, target, r):
    T = np.maximum(0, np.asarray(year) - start_year)
    exp_rt = np.exp(r * T)
    return target * begin_effective * exp_rt / (target + begin_effective * (exp_rt - 1.0))


def compute_r_table(assumptions: pd.DataFrame) -> pd.DataFrame:
    out = assumptions.copy()
    out["quality_of_assumption"] = out["quality_of_assumption"].str.strip().str.lower()
    unknown = sorted(set(out["quality_of_assumption"]) - set(QUALITY_TARGET_UNCERTAINTY))
    if unknown:
        raise ValueError(f"Unknown quality_of_assumption values {unknown}; expected {sorted(QUALITY_TARGET_UNCERTAINTY)}")

    out["initial_diffusion_rate_effective"] = out["initial_diffusion_rate"].clip(lower=ZERO_FLOOR)
    out["target_uncertainty"] = out["quality_of_assumption"].map(QUALITY_TARGET_UNCERTAINTY)
    out["target_diffusion_rate_lower"] = out["target_diffusion_rate"] - out["target_uncertainty"]
    out["target_diffusion_rate_upper"] = (out["target_diffusion_rate"] + out["target_uncertainty"]).clip(upper=1.0)
    out["saturation_fraction"] = SATURATION_FRACTION
    out["T_to_2050"] = END_YEAR - out["promotion_start_year"]
    out["r"] = [
        solve_r(s, b, t)
        for s, b, t in zip(
            out["promotion_start_year"],
            out["initial_diffusion_rate_effective"],
            out["target_diffusion_rate"],
        )
    ]
    out["r_lower"] = out["r"] * (1.0 - BOUND_FRACTION)
    out["r_upper"] = out["r"] * (1.0 + BOUND_FRACTION)
    return out[[
        "technology", "model_parameter", "promotion_start_year",
        "initial_diffusion_rate", "initial_diffusion_rate_effective",
        "target_diffusion_rate", "quality_of_assumption", "target_uncertainty",
        "target_diffusion_rate_lower", "target_diffusion_rate_upper",
        "saturation_fraction", "T_to_2050", "r", "r_lower", "r_upper",
    ]]


def compute_annual_rates(r_table: pd.DataFrame) -> pd.DataFrame:
    years = np.arange(START_YEAR, END_YEAR + 1)
    frames = []
    for row in r_table.itertuples(index=False):
        start, begin = row.promotion_start_year, row.initial_diffusion_rate_effective
        frames.append(pd.DataFrame({
            "technology": row.technology,
            "year": years,
            "diffusion_rate": diffusion_rate(years, start, begin, row.target_diffusion_rate, row.r),
            "diffusion_rate_lower": diffusion_rate(years, start, begin, row.target_diffusion_rate_lower, row.r_lower),
            "diffusion_rate_upper": diffusion_rate(years, start, begin, row.target_diffusion_rate_upper, row.r_upper),
        }))
    return pd.concat(frames, ignore_index=True)


def _add_scenario_legend(fig) -> None:
    """Single figure-level legend explaining the mid line and the scenario band. Placed at the
    bottom; call before tight_layout(rect=...)."""
    handles = [
        Line2D([], [], color="0.15", lw=2.2, label="Mid assumption"),
        Patch(facecolor="0.5", alpha=0.35, label="Scenario space (low–high)"),
    ]
    fig.legend(handles=handles, loc="lower center", ncol=len(handles), frameon=False, fontsize=9)


def plot_annual_rates(annual: pd.DataFrame, r_table: pd.DataFrame, out_path) -> None:
    technologies = list(r_table["technology"])
    fig, ax = plt.subplots(figsize=(11, 6.5))

    for i, tech in enumerate(technologies):
        colour = PALETTE[i % len(PALETTE)]
        d = annual[annual["technology"] == tech].sort_values("year")
        years = d["year"].to_numpy()
        low = d["diffusion_rate_lower"].to_numpy() * 100.0
        high = d["diffusion_rate_upper"].to_numpy() * 100.0
        central = d["diffusion_rate"].to_numpy() * 100.0
        ax.fill_between(years, low, high, color=colour, alpha=0.16, linewidth=0)
        ax.plot(years, low, color=colour, lw=0.9, alpha=0.6)
        ax.plot(years, high, color=colour, lw=0.9, alpha=0.6)
        ax.plot(years, central, color=colour, lw=2.2, label=tech)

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
        fontsize=8, title_fontsize=9, frameon=False,
        loc="center left", bbox_to_anchor=(1.01, 0.5),
    )
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def plot_annual_rates_subplots(annual: pd.DataFrame, r_table: pd.DataFrame, out_path) -> None:
    """One subplot per technology (same colours as the combined fan-chart); the technology
    name is the subplot title."""
    technologies = list(r_table["technology"])
    n = len(technologies)
    ncols = math.ceil(math.sqrt(n))
    nrows = math.ceil(n / ncols)

    fig, axes = plt.subplots(nrows, ncols, figsize=(3.3 * ncols, 2.8 * nrows), sharex=True, sharey=True)
    axes = np.atleast_1d(axes).ravel()

    for i, tech in enumerate(technologies):
        ax = axes[i]
        colour = PALETTE[i % len(PALETTE)]
        d = annual[annual["technology"] == tech].sort_values("year")
        years = d["year"].to_numpy()
        low = d["diffusion_rate_lower"].to_numpy() * 100.0
        high = d["diffusion_rate_upper"].to_numpy() * 100.0
        central = d["diffusion_rate"].to_numpy() * 100.0
        ax.fill_between(years, low, high, color=colour, alpha=0.16, linewidth=0)
        ax.plot(years, low, color=colour, lw=0.9, alpha=0.6)
        ax.plot(years, high, color=colour, lw=0.9, alpha=0.6)
        ax.plot(years, central, color=colour, lw=2.2)

        ax.set_title(tech, fontsize=9)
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


def self_check(r_table: pd.DataFrame, annual: pd.DataFrame) -> None:
    for row in r_table.itertuples(index=False):
        args = (row.promotion_start_year, row.initial_diffusion_rate_effective, row.target_diffusion_rate)
        dr_end = diffusion_rate(END_YEAR, *args, row.r)
        assert abs(dr_end - SATURATION_FRACTION * row.target_diffusion_rate) < 1e-9, row.technology
        dr_start = diffusion_rate(row.promotion_start_year, *args, row.r)
        assert abs(dr_start - row.initial_diffusion_rate_effective) < 1e-12, row.technology
        assert row.target_diffusion_rate_upper <= 1.0 + 1e-12, row.technology
        assert row.target_diffusion_rate_lower > row.initial_diffusion_rate_effective, row.technology
        sub = annual[annual["technology"] == row.technology]
        for col in ("diffusion_rate_lower", "diffusion_rate", "diffusion_rate_upper"):
            assert np.all(np.diff(sub[col].to_numpy()) >= -1e-12), (row.technology, col)
        assert (sub["diffusion_rate_lower"] <= sub["diffusion_rate"] + 1e-12).all(), row.technology
        assert (sub["diffusion_rate"] <= sub["diffusion_rate_upper"] + 1e-12).all(), row.technology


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
    df = df[df["commodity"].isin(ORE_GRADE_COMMODITIES) & df["year"].between(ORE_PROJECTION_START, END_YEAR)].copy()

    ws = openpyxl.load_workbook(cfg.PARAMETER_EXCEL, data_only=True)["parameters"]
    header = [c.value for c in ws[1]]
    col = {name: i for i, name in enumerate(header)}
    excel = {row[col["parameters"]]: row[col["default"]]
             for row in ws.iter_rows(min_row=2, values_only=True)}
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
        frames.append(pd.DataFrame({
            "parameter": row.parameter,
            "model_parameter": row.model_parameter,
            "stage": row.stage,
            "year": years,
            "improvement": row.mid_pct_per_year / 100.0 * elapsed,
            "improvement_lower": row.low_pct_per_year / 100.0 * elapsed,
            "improvement_upper": row.high_pct_per_year / 100.0 * elapsed,
        }))
    return pd.concat(frames, ignore_index=True)


def _efficiency_series(annual_eff: pd.DataFrame, parameter: str, stage: str):
    d = annual_eff[(annual_eff["parameter"] == parameter) & (annual_eff["stage"] == stage)].sort_values("year")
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
        fontsize=8, title_fontsize=9, frameon=False,
        loc="center left", bbox_to_anchor=(1.01, 0.5),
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

    fig, axes = plt.subplots(
        nrows, ncols, figsize=(4.2 * ncols, 3.2 * nrows), sharex=True, squeeze=False
    )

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
        assert abs(last["improvement"] - row.mid_pct_per_year / 100.0 * span) < 1e-12, (row.parameter, row.stage)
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


def plot_overview(annual, r_table, annual_eff, eff_assumptions,
                  ore_df, ore_meta, ore_historic, out_path) -> None:
    """One overview figure stacking three parameter groups, each with its own shared x-axis:
    a) diffusion rates (2x5, 2025-2050), b) efficiency improvements (1x5, 2025-2050, material
    stages merged, shared 0-40% y-axis), c) ore-grade decline (1x5, 1990-2050, with
    the historic weighted-average grade as a black line). Every category is coloured within one
    hue. Year tick labels appear on the bottom row of each category.

    Sized to Elsevier's double-column width with capped height (OVERVIEW_WIDTH_MM /
    OVERVIEW_HEIGHT_MM), the generic house-standard fallback when no specific journal is named.
    figure.dpi and savefig.dpi are kept equal and bbox_inches is left at 'standard' (never
    'tight'), so the exported canvas matches the specified size exactly."""
    ncols = 5
    with plt.rc_context(OVERVIEW_STYLE):
        fig = plt.figure(figsize=(OVERVIEW_WIDTH_MM / 25.4, OVERVIEW_HEIGHT_MM / 25.4))
        # a) and c) keep their own height/position; b) is sized to match one a)-row exactly and
        # centred in the gap between a)'s bottom and c)'s top (measured empirically -- with two
        # rows sharing group a)'s block plus internal hspace, each a)-row is shorter than a
        # standalone single-row block of the same height_ratio, so b) needs an explicit,
        # smaller span rather than relying on height_ratios alone).
        A_TOP, A_BOTTOM = 0.95, 0.6356      # matches the previous single-GridSpec a) block
        C_TOP, C_BOTTOM = 0.2472, 0.09      # matches the previous single-GridSpec c) block
        B_HEIGHT = 0.1344                    # == one a)-row's height
        b_centre = (A_BOTTOM + C_TOP) / 2
        B_TOP, B_BOTTOM = b_centre + B_HEIGHT / 2, b_centre - B_HEIGHT / 2

        gs_diff = fig.add_gridspec(2, ncols, left=0.085, right=0.96, top=A_TOP, bottom=A_BOTTOM,
                                   hspace=0.34, wspace=0.30)
        gs_eff = fig.add_gridspec(1, ncols, left=0.085, right=0.96, top=B_TOP, bottom=B_BOTTOM,
                                  wspace=0.30)
        gs_ore = fig.add_gridspec(1, ncols, left=0.085, right=0.96,
                                  top=C_TOP, bottom=C_BOTTOM, wspace=0.30)

        # a) diffusion rates -- 2x5, shared x (2025-2050) and shared y (0-105%), one hue (blue).
        diff_colours = _hue_shades(CATEGORY_HUE["diffusion"], len(r_table))
        technologies = list(r_table["technology"])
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
            colour = diff_colours[i]
            d = annual[annual["technology"] == tech].sort_values("year")
            years = d["year"].to_numpy()
            low, mid, high = (d[col].to_numpy() * 100.0 for col in
                              ("diffusion_rate_lower", "diffusion_rate", "diffusion_rate_upper"))
            ax.fill_between(years, low, high, color=colour, alpha=0.18, linewidth=0)
            ax.plot(years, low, color=colour, lw=0.9, alpha=0.6)
            ax.plot(years, high, color=colour, lw=0.9, alpha=0.6)
            ax.plot(years, mid, color=colour, lw=1.6)
            ax.set_title(textwrap.fill(tech, 18), fontsize=7)
            _style_panel(ax)
            if i % ncols != 0:
                ax.tick_params(labelleft=False)
        anchor.set_ylim(0, 105)
        anchor.set_xlim(START_YEAR, END_YEAR)
        anchor.set_xticks(range(START_YEAR, END_YEAR + 1, 5))
        diff_axes[0][0].set_ylabel("Diffusion rate")
        diff_axes[1][0].set_ylabel("Diffusion rate")
        for c in range(ncols):                       # x labels on the lower diffusion row only
            diff_axes[0][c].tick_params(labelbottom=False)
            diff_axes[1][c].tick_params(labelbottom=True)
            diff_axes[1][c].set_xlabel("Year")
            diff_axes[1][c].xaxis.set_major_formatter(_sparse_year_formatter({START_YEAR, END_YEAR}))

        # b) efficiency improvements -- 1x5, shared x (2025-2050) and shared y (0-40%), one hue (teal).
        eff_colours = _hue_shades(CATEGORY_HUE["efficiency"], 5)
        eff_panels = [
            ("Energy efficiency\n(Mining/Concentration)", "Energy efficiency", "Mining/Concentration"),
            ("Energy efficiency\n(Purification/Refining)", "Energy efficiency", "Purification/Refining"),
            ("Material efficiency\n(Mining/Concentration &\nPurification/Refining)", "Material efficiency", "Mining/Concentration"),
            ("Recovery efficiency\n(Mining/Concentration)", "Recovery efficiency", "Mining/Concentration"),
            ("Recovery efficiency\n(Purification/Refining)", "Recovery efficiency", "Purification/Refining"),
        ]
        eff_axes, eff_anchor = [], None
        for c in range(ncols):
            ax = fig.add_subplot(gs_eff[0, c], sharex=eff_anchor, sharey=eff_anchor)
            eff_anchor = eff_anchor or ax
            eff_axes.append(ax)
        for c, (title, param, stage) in enumerate(eff_panels):
            ax = eff_axes[c]
            colour = eff_colours[c]
            years, low, mid, high = _efficiency_series(annual_eff, param, stage)
            ax.fill_between(years, low, high, color=colour, alpha=0.18, linewidth=0)
            ax.plot(years, low, color=colour, lw=0.9, alpha=0.6)
            ax.plot(years, high, color=colour, lw=0.9, alpha=0.6)
            ax.plot(years, mid, color=colour, lw=1.6)
            ax.set_title(title, fontsize=7)
            ax.set_xlabel("Year")
            _style_panel(ax)
            ax.xaxis.set_major_formatter(_sparse_year_formatter({START_YEAR, END_YEAR}))
            if c != 0:
                ax.tick_params(labelleft=False)
        eff_anchor.set_ylim(0, 40)
        eff_anchor.set_xlim(START_YEAR, END_YEAR)
        eff_anchor.set_xticks(range(START_YEAR, END_YEAR + 1, 5))
        eff_axes[0].set_ylabel("Cumulative efficiency improvement")

        # c) ore-grade decline -- 1x5 aligned with a)/b), shared x (1990-2050), one colour (orange) + black historic.
        ore_colour = _hue_shades(CATEGORY_HUE["ore_grade"], len(ORE_GRADE_COMMODITIES))[0]  # copper shade for every panel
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
            sci = ScalarFormatter(useMathText=True)      # scientific notation, per-panel exponent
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
        fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False,
                   bbox_to_anchor=(0.5, 0.005))

        # Group labels a) b) c) at the top-left of each group's first row. b)'s y-offset is
        # larger than a)/c)'s so the label clears the "Cumulative efficiency improvement"
        # y-axis label instead of running into it.
        fig.canvas.draw()
        label_y_offset = {"a)": 0.010, "b)": 0.026, "c)": 0.010}
        for label, ax in (("a)", diff_axes[0][0]), ("b)", eff_axes[0]), ("c)", ore_axes[0])):
            pos = ax.get_position()
            fig.text(pos.x0 - 0.058, pos.y1 + label_y_offset[label], label,
                     fontsize=9, fontweight="bold", ha="left", va="bottom")

        fig.savefig(out_path)
        plt.close(fig)


# --------------------------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------------------------
def main() -> None:
    for directory in (cfg.DIFFUSION_TABLE_DIR, cfg.EFFICIENCY_TABLE_DIR,
                      cfg.PROJECTIONS_FIG_DIR, cfg.DIFFUSION_FIG_DIR, cfg.EFFICIENCY_FIG_DIR):
        directory.mkdir(parents=True, exist_ok=True)

    assumptions = load_assumptions()
    r_table = compute_r_table(assumptions)
    r_table.round({
        "target_diffusion_rate_lower": 6, "target_diffusion_rate_upper": 6,
        "r": 6, "r_lower": 6, "r_upper": 6,
    }).to_csv(cfg.DIFFUSION_R_CSV, index=False)

    annual = compute_annual_rates(r_table)
    annual.round({"diffusion_rate": 6, "diffusion_rate_lower": 6, "diffusion_rate_upper": 6}).to_csv(
        cfg.ANNUAL_DIFFUSION_CSV, index=False
    )

    self_check(r_table, annual)
    plot_annual_rates(annual, r_table, cfg.DIFFUSION_FIG)
    plot_annual_rates_subplots(annual, r_table, cfg.DIFFUSION_FIG_SUBPLOTS)

    eff_assumptions = load_efficiency_assumptions()
    annual_eff = compute_annual_efficiency(eff_assumptions)
    annual_eff.round({"improvement": 6, "improvement_lower": 6, "improvement_upper": 6}).to_csv(
        cfg.ANNUAL_EFFICIENCY_CSV, index=False
    )

    self_check_efficiency(eff_assumptions, annual_eff)
    plot_efficiency(annual_eff, eff_assumptions, cfg.EFFICIENCY_FIG)
    plot_efficiency_subplots(annual_eff, eff_assumptions, cfg.EFFICIENCY_FIG_SUBPLOTS)

    ore_df, ore_meta, ore_historic = load_ore_grade()
    plot_overview(annual, r_table, annual_eff, eff_assumptions,
                  ore_df, ore_meta, ore_historic, cfg.OVERVIEW_FIG)

    print("Read:")
    for path in (cfg.DIFFUSION_ASSUMPTIONS_CSV, cfg.EFFICIENCY_ASSUMPTIONS_CSV,
                 cfg.ORE_GRADE_CSV, cfg.ORE_GRADE_HISTORIC_CSV, cfg.PARAMETER_EXCEL):
        print(f"  {path}")
    print("Wrote:")
    for path in (
        cfg.DIFFUSION_R_CSV, cfg.ANNUAL_DIFFUSION_CSV, cfg.ANNUAL_EFFICIENCY_CSV,
        cfg.DIFFUSION_FIG, cfg.DIFFUSION_FIG_SUBPLOTS,
        cfg.EFFICIENCY_FIG, cfg.EFFICIENCY_FIG_SUBPLOTS,
        cfg.OVERVIEW_FIG,
    ):
        print(f"  {path}")


if __name__ == "__main__":
    main()
