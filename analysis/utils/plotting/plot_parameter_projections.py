"""Parameter projections 2025-2050 as two figures: efficiency improvements and the other parameters.

The efficiency figure (single column, 2 rows x 3 columns) reads the 5-year points of
``config.PARAMETER_EXCEL`` and interpolates them linearly to yearly values. The parameter figure
(double column, 2 x 7 panels, last slot the legend) shows the yearly diffusion rates of the SI excel
``config.DIFFUSION_SI_EXCEL``, in the order of the result figures. Both are saved to
``config.PROJECTIONS_FIG_DIR``; no intermediate table is written.
"""

from __future__ import annotations

import sys
import textwrap
from pathlib import Path
from typing import NamedTuple

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import FuncFormatter, MultipleLocator, NullLocator, PercentFormatter

# this file lives in <repo>/analysis/utils/plotting/; config.py sits two levels up in <repo>/analysis/
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import config as cfg
from utils.parameters.extract_diffusion_rates import (
    ALL_PARAMETERS_RE,
    CASES,
    END_YEAR,
    PARAMETER_SHEET,
    START_YEAR,
    check_diffusion_rates,
    rate_column,
    read_si_rates,
)
from utils.plotting import plot_style as ps

YEARS = np.arange(START_YEAR, END_YEAR + 1)


class Series(NamedTuple):
    """Yearly low, mid and high values of one parameter, in percent."""

    low: np.ndarray
    mid: np.ndarray
    high: np.ndarray


# --------------------------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------------------------
def _group_members(group: str) -> list[str]:
    """Parameters of one group of ``plot_style.PARAMETER_EFFECTS_GROUPS``.

    Args:
        group: Group name.

    Returns:
        The member parameters in display order.

    Raises:
        KeyError: If the group does not exist.
    """
    return dict(ps.PARAMETER_EFFECTS_GROUPS)[group]


def _diffusion_parameters() -> list[str]:
    """Levers of the parameter figure: result-figure order without ore grade and efficiencies.

    Returns:
        The lever names, e.g. "mine electrification".
    """
    excluded = {p for g in ps.PROJECTION_PARAMETER_EXCLUDED_GROUPS for p in _group_members(g)}
    return [p for p in ps.PARAMETER_EFFECTS_ORDER if p not in excluded]


def _interpolate_years(years: list[int], values: np.ndarray) -> np.ndarray:
    """Linear interpolation of the given points onto every year of ``YEARS``.

    Args:
        years: Years of the points, ascending.
        values: Value per point.

    Returns:
        One value per year of ``YEARS``.
    """
    return np.interp(YEARS, years, values)


def load_efficiency_series() -> dict[tuple[str, str], Series]:
    """Read the efficiency rows of the parameter excel and interpolate their 5-year points.

    Returns:
        Yearly low/mid/high improvement in percent per (parameter, stage suffix), e.g.
        ("energy efficiency", "M/C").

    Raises:
        ValueError: If a row, a case or the first or last year is missing.
    """
    table = pd.read_excel(cfg.PARAMETER_EXCEL, sheet_name=PARAMETER_SHEET, index_col="parameters")
    matches = [(c, ALL_PARAMETERS_RE.match(str(c))) for c in table.columns]
    years = sorted({int(m.group(1)) for _, m in matches if m})
    if years[0] != START_YEAR or years[-1] != END_YEAR:
        raise ValueError(f"'all parameters' columns span {years[0]}-{years[-1]}, not {START_YEAR}-{END_YEAR}")

    series = {}
    for parameter in _group_members(ps.PROJECTION_EFFICIENCY_GROUP):
        for suffix, _ in ps.PROJECTION_EFFICIENCY_STAGES:
            row = f"{parameter} {suffix}"
            if row not in table.index:
                raise ValueError(f"parameter row {row!r} missing in {cfg.PARAMETER_EXCEL.name}")
            by_case = (
                [f"all parameters {year} ({case})" for year in years] for case in CASES
            )  # columns of low, med, high
            series[(parameter, suffix)] = Series(
                *(
                    _interpolate_years(years, table.loc[row, columns].to_numpy(dtype=float)) * 100.0
                    for columns in by_case
                )
            )
    return series


def load_diffusion_series() -> dict[str, Series]:
    """Read the yearly diffusion rates of the SI excel.

    Returns:
        Yearly low/mid/high rate in percent per lever name, for every lever of
        ``_diffusion_parameters``.

    Raises:
        ValueError: If a lever has no SI block, or the rates are not plausible
            (see ``check_diffusion_rates``).
    """
    wide = read_si_rates()
    check_diffusion_rates(wide)
    parameter_of = {lever: parameter for parameter, lever in cfg.DIFFUSION_TECHNOLOGIES.values()}
    levers = _diffusion_parameters()
    missing = [lever for lever in levers if lever not in parameter_of]
    if missing:
        raise ValueError(f"no SI block in config.DIFFUSION_TECHNOLOGIES for: {missing}")
    return {
        lever: Series(*(wide[rate_column(parameter_of[lever], case)].to_numpy() * 100.0 for case in CASES))
        for lever in levers
    }


# --------------------------------------------------------------------------------------------
# Drawing
# --------------------------------------------------------------------------------------------
def _plot_band(ax: Axes, series: Series, colour: str) -> None:
    """Draw low, mid and high as equally wide lines with the band in between.

    Args:
        ax: Axes to draw on.
        series: Yearly low/mid/high values.
        colour: Colour of lines and band.
    """
    ax.fill_between(YEARS, series.low, series.high, color=colour, alpha=ps.PROJECTION_BAND_ALPHA, lw=0)
    for values in series:
        ax.plot(YEARS, values, color=colour, lw=ps.PROJECTION_LINE_PT)


def _format_axes(axes: np.ndarray, ylim: tuple[float, float], ytick: float) -> None:
    """Shared limits, major-only 5-year ticks with the end years labelled inwards, percent y axis.

    Args:
        axes: All panels of a figure created with shared x and y.
        ylim: y limits in percent.
        ytick: Major y tick spacing in percent.
    """
    keep = set(ps.PROJECTION_X_LABELLED_YEARS)
    year_label = FuncFormatter(lambda x, _: f"{int(round(x))}" if int(round(x)) in keep else "")
    first = axes.flat[0]
    first.set_xlim(START_YEAR, END_YEAR)
    first.set_ylim(*ylim)
    first.set_xticks(range(START_YEAR, END_YEAR + 1, ps.PROJECTION_X_TICK_YEARS))
    for ax in axes.flat:
        ax.xaxis.set_major_formatter(year_label)
        ax.yaxis.set_major_locator(MultipleLocator(ytick))
        ax.yaxis.set_major_formatter(PercentFormatter(decimals=0))
        for axis in (ax.xaxis, ax.yaxis):
            axis.set_minor_locator(NullLocator())
        # first/last year label aligned inwards, so neither overhangs the panel edge
        labels = ax.get_xticklabels()  # empty on panels whose x labels are hidden (shared x)
        if labels:
            labels[0].set_horizontalalignment("left")
            labels[-1].set_horizontalalignment("right")


def _pack_columns(fig: Figure) -> None:
    """Pack the panel columns closer; the end-year labels sit inside the panels, so little pad is needed.

    Args:
        fig: Figure with constrained layout.
    """
    fig.get_layout_engine().set(w_pad=ps.mm_to_inch(ps.PROJECTION_W_PAD_MM), wspace=0.0)


def _wrap_title(label: str) -> str:
    """Break a panel title into lines that fit a narrow panel, never inside a word.

    Args:
        label: Panel title.

    Returns:
        The title with line breaks.
    """
    return textwrap.fill(label, ps.PROJECTION_TITLE_WRAP_CHARS, break_long_words=False)


def _legend_handles(colour: str, wrap: bool = False) -> list:
    """Legend entries for the line style and the band.

    Args:
        colour: Colour of the figure.
        wrap: Whether to break the labels in two lines (for a narrow slot).

    Returns:
        The line and patch handles.
    """
    sep = "\n" if wrap else " "
    return [
        Line2D([], [], color=colour, lw=ps.PROJECTION_LINE_PT, label=f"Low, mid{sep}and high{sep}scenario"),
        Patch(
            facecolor=colour, alpha=ps.PROJECTION_BAND_ALPHA, linewidth=0, label=f"Range{sep}low to{sep}high"
        ),
    ]


def plot_efficiency_figure(series: dict[tuple[str, str], Series]) -> Figure:
    """Efficiency improvements: columns are the efficiency types, rows the process stages.

    Args:
        series: Result of ``load_efficiency_series``.

    Returns:
        The figure (single column, shared axes).
    """
    parameters = _group_members(ps.PROJECTION_EFFICIENCY_GROUP)
    stages = ps.PROJECTION_EFFICIENCY_STAGES
    fig, axes = plt.subplots(
        len(stages),
        len(parameters),
        sharex=True,
        sharey=True,
        figsize=(ps.mm_to_inch(ps.EST_SINGLE_MM), ps.mm_to_inch(ps.PROJECTION_EFFICIENCY_HEIGHT_MM)),
    )
    _pack_columns(fig)
    colour = ps.PROJECTION_EFFICIENCY_COLOR
    for r, (suffix, stage_label) in enumerate(stages):
        for c, parameter in enumerate(parameters):
            _plot_band(axes[r, c], series[(parameter, suffix)], colour)
            if r == 0:
                label = ps.PARAMETER_EFFECTS_LABELS[parameter]
                axes[r, c].set_title(_wrap_title(label))
        # stage names on the right, so they do not collide with the figure's y label
        right = axes[r, -1]
        right.yaxis.set_label_position("right")
        right.set_ylabel(stage_label.replace("/", "/\n"), rotation=270, va="bottom")
    _format_axes(axes, ps.PROJECTION_EFFICIENCY_YLIM_PCT, ps.PROJECTION_EFFICIENCY_YTICK_PCT)
    fig.supylabel("Cumulative improvement")
    axes[-1, len(parameters) // 2].set_xlabel("Year")
    fig.legend(handles=_legend_handles(colour), loc="outside lower center", ncol=2)
    return fig


def plot_parameter_figure(series: dict[str, Series]) -> Figure:
    """Diffusion rates of every other parameter, legend in the slot after the last panel.

    Args:
        series: Result of ``load_diffusion_series``, in panel order.

    Returns:
        The figure (double column, shared axes).

    Raises:
        ValueError: If the panels do not fit the grid with one slot left for the legend.
    """
    nrows, ncols = ps.PROJECTION_PARAMETER_GRID
    if len(series) != nrows * ncols - 1:
        raise ValueError(f"{len(series)} parameters do not fill a {nrows}x{ncols} grid with a legend slot")
    fig, axes = plt.subplots(
        nrows,
        ncols,
        sharex=True,
        sharey=True,
        figsize=(ps.mm_to_inch(ps.EST_DOUBLE_MM), ps.mm_to_inch(ps.PROJECTION_PARAMETER_HEIGHT_MM)),
    )
    _pack_columns(fig)
    colour = ps.PROJECTION_PARAMETER_COLOR
    for ax, (lever, values) in zip(axes.flat, series.items()):
        _plot_band(ax, values, colour)
        ax.set_title(_wrap_title(ps.PARAMETER_EFFECTS_LABELS[lever]))
    _format_axes(axes, ps.PROJECTION_PARAMETER_YLIM_PCT, ps.PROJECTION_PARAMETER_YTICK_PCT)
    # legend sits in the last slot but is a figure legend, so it does not widen that column
    legend_ax = axes.flat[-1]
    legend_ax.axis("off")
    fig.legend(
        handles=_legend_handles(colour, wrap=True),
        loc="center left",
        bbox_to_anchor=(0.15, 0.5),
        bbox_transform=legend_ax.transAxes,
        borderaxespad=0,
        borderpad=0,
        handlelength=0.8,
        handletextpad=0.3,
    )
    fig.supylabel("Diffusion rate")
    fig.supxlabel("Year")
    return fig


# --------------------------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------------------------
def main() -> None:
    """Draw both projection figures into ``config.PROJECTIONS_FIG_DIR``."""
    ps.apply_style()
    cfg.PROJECTIONS_FIG_DIR.mkdir(parents=True, exist_ok=True)
    figures = [
        (plot_efficiency_figure(load_efficiency_series()), cfg.EFFICIENCY_PROJECTIONS_FIG),
        (plot_parameter_figure(load_diffusion_series()), cfg.PARAMETER_PROJECTIONS_FIG),
    ]
    print(f"Read:  {cfg.PARAMETER_EXCEL}\n       {cfg.DIFFUSION_SI_EXCEL}")
    print("Wrote:")
    for fig, path in figures:
        fig.savefig(path)
        plt.close(fig)
        print(f"  {path}")


if __name__ == "__main__":
    main()
