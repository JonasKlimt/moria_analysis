"""Parameter-effects figures: 2050 relative change per parameter, impact category and ambition case.

Reads ``config.RESULTS_TOTAL_CSV`` (notebook 04) and writes the sina-dot panel figure of
notebook 05b to ``cfg.PARAMETER_EFFECTS_FIG``. Style, parameter grouping, labels and thresholds come from ``plot_style``.
"""

from __future__ import annotations

import sys
import textwrap
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.ticker import NullLocator

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as cfg
from utils import plot_style as ps
from utils.plotting import pa_background, resolve_contribution_fus_all

CATEGORY_KEYS = list(ps.IMPACT_CATEGORY_ABBREV)  # impact categories in display order
CATEGORY_LABELS = list(ps.IMPACT_CATEGORY_ABBREV.values())  # their x-axis abbreviations


def route_functional_units(yml_path: Path | None = None) -> list[str]:
    """CSV ``functional_unit`` labels of all production routes in the yaml.

    The "<commodity> global market" entries are excluded: a market is the weighted average of its
    routes, so counting it would count each route's effect twice.

    Args:
        yml_path: The market-activity yaml; defaults to ``cfg.MARKET_ACTIVITY_NAMES_YML``.

    Returns:
        The sorted labels.
    """
    return sorted(resolve_contribution_fus_all(yml_path=yml_path)["csv_label"])


def parameter_effects_scenarios(year: int = 2050) -> dict[str, tuple[str, str]]:
    """Map "{parameter} {year} ({case})" foreground scenario names to (parameter, case).

    Args:
        year: Scenario year; the single-lever parameters exist at 2050 only.

    Returns:
        (parameter, case) per scenario name, for ``ps.PARAMETER_EFFECTS_ORDER``.
    """
    return {
        f"{p} {year} ({case})": (p, case)
        for p in ps.PARAMETER_EFFECTS_ORDER
        for case in ps.PARAMETER_EFFECTS_CASE_ORDER
    }


def load_parameter_effects(
    year: int = 2050, csv_path: Path | None = None, threshold_pct: float | None = None
) -> pd.DataFrame:
    """Relative change vs. the background-only baseline per route, parameter, case and impact category.

    Only individual-parameter scenarios are used, not "all parameters". Routes with a zero baseline
    score (a handful of pairs, e.g. water use of two As/Tl recovery routes) are dropped silently.

    Args:
        year: Scenario year.
        csv_path: The results CSV; defaults to ``cfg.RESULTS_TOTAL_CSV``.
        threshold_pct: |change| in % from which a route counts as affected; defaults to
            ``ps.PARAMETER_EFFECTS_THRESHOLD_PCT``.

    Returns:
        Frame with columns functional_unit, parameter, case, impact_category, category_abbrev, score,
        baseline, rel_change_pct, direction ("increase"/"decrease") and affected.

    Raises:
        ValueError: If a parameter-effect scenario is missing from the CSV.
    """
    csv_path = csv_path or cfg.RESULTS_TOTAL_CSV
    threshold_pct = ps.PARAMETER_EFFECTS_THRESHOLD_PCT if threshold_pct is None else threshold_pct
    background = pa_background(year)
    routes = set(route_functional_units())
    scen = parameter_effects_scenarios(year)

    df = pd.read_csv(csv_path)
    df = df[
        (df["scenario_bg"] == background)
        & df["functional_unit"].isin(routes)
        & df["impact_category"].isin(CATEGORY_KEYS)
    ]

    baseline = df[df["scenario_fg"].isna()].set_index(["functional_unit", "impact_category"])["score"]

    eff = df[df["scenario_fg"].isin(scen)].copy()
    missing = set(scen) - set(eff["scenario_fg"].unique())
    if missing:
        raise ValueError(f"parameter-effect scenarios missing from {csv_path.name}: {sorted(missing)}")
    eff["parameter"] = eff["scenario_fg"].map(lambda s: scen[s][0])
    eff["case"] = eff["scenario_fg"].map(lambda s: scen[s][1])
    eff["baseline"] = eff.set_index(["functional_unit", "impact_category"]).index.map(baseline)
    eff = eff[eff["baseline"].notna() & (eff["baseline"] != 0)]

    eff["rel_change_pct"] = (eff["score"] - eff["baseline"]) / eff["baseline"].abs() * 100
    eff["direction"] = np.where(eff["rel_change_pct"] >= 0, "increase", "decrease")
    eff["affected"] = eff["rel_change_pct"].abs() >= threshold_pct
    eff["category_abbrev"] = eff["impact_category"].map(ps.IMPACT_CATEGORY_ABBREV)

    cols = [
        "functional_unit",
        "parameter",
        "case",
        "impact_category",
        "category_abbrev",
        "score",
        "baseline",
        "rel_change_pct",
        "direction",
        "affected",
    ]
    return eff[cols].reset_index(drop=True)


def _affected_halfwidth(
    affected_frac: float,
    max_halfwidth: float = ps.PARAMETER_EFFECTS_STRIP_MAX_HALFWIDTH,
) -> float:
    """Max sina-jitter half-width of a column, linear in the share of affected routes.

    It runs from the floor (0 % affected) to ``max_halfwidth`` (100 %); see ``plot_style.py`` for why
    this replaces a per-column density normalisation.

    Args:
        affected_frac: Share of routes moved by at least ``ps.PARAMETER_EFFECTS_THRESHOLD_PCT``.
        max_halfwidth: Half-width at 100 % affected.

    Returns:
        The half-width.
    """
    floor = ps.PARAMETER_EFFECTS_STRIP_WIDTH_FLOOR
    return max_halfwidth * (floor + (1 - floor) * affected_frac)


def _symlog_transform(y: np.ndarray, linthresh: float) -> np.ndarray:
    """Approximate a matplotlib symlog transform: linear within +-linthresh, log10 beyond.

    It only spaces the sina jitter consistently with the axis; the axis itself is a real symlog scale.

    Args:
        y: Values.
        linthresh: Half-width of the linear region.

    Returns:
        The transformed values.
    """
    y = np.asarray(y, dtype=float)
    abs_y = np.abs(y)
    return np.sign(y) * np.where(abs_y <= linthresh, abs_y / linthresh, 1 + np.log10(abs_y / linthresh))


def _sina_offsets(
    values: np.ndarray,
    rng: np.random.Generator,
    max_halfwidth: float,
    linthresh: float | None = None,
) -> np.ndarray:
    """Horizontal jitter for a sina-style strip plot.

    Each point is placed uniformly at random within a half-width proportional to the local density at
    its symlog-transformed value, so a column fills out like a violin where points are dense.

    Args:
        values: Values on the dense axis.
        rng: Random generator.
        max_halfwidth: Half-width reached by the densest point; see ``_affected_halfwidth``.
        linthresh: Linear threshold; defaults to ``ps.PARAMETER_EFFECTS_LINTHRESH``.

    Returns:
        One offset per value.
    """
    n = len(values)
    if n == 0:
        return np.array([])
    if n == 1:
        return np.zeros(1)
    linthresh = ps.PARAMETER_EFFECTS_LINTHRESH if linthresh is None else linthresh
    t = _symlog_transform(values, linthresh)
    std = t.std()
    bandwidth = max(0.9 * std * n ** (-1 / 5), 1e-3) if std > 0 else 0.1
    density = np.exp(-0.5 * ((t[:, None] - t[None, :]) / bandwidth) ** 2).mean(axis=1)
    density = density / density.max()
    return max_halfwidth * density * rng.uniform(-1.0, 1.0, size=n)


def _drop_zero(values: np.ndarray) -> np.ndarray:
    """Drop non-finite values and exact zeros (routes this scenario did not touch at all).

    Args:
        values: Relative changes.

    Returns:
        The remaining values.
    """
    values = values[np.isfinite(values)]
    return values[values != 0.0]


def _draw_context_dots(
    ax: Axes,
    values: np.ndarray,
    pos: float,
    color: str,
    max_halfwidth: float,
    rng: np.random.Generator,
) -> None:
    """Faint, sina-jittered scatter of every route with a non-zero change (all cases pooled).

    Args:
        ax: Axes to draw on.
        values: Relative changes of the routes.
        pos: x position of the column.
        color: Dot colour.
        max_halfwidth: Maximum jitter half-width.
        rng: Random generator.
    """
    values = _drop_zero(values)
    if len(values) == 0:
        return
    jitter = _sina_offsets(values, rng, max_halfwidth)
    ax.scatter(
        pos + jitter,
        values,
        s=ps.PARAMETER_EFFECTS_DOT_SIZE,
        c=color,
        alpha=ps.PARAMETER_EFFECTS_CONTEXT_DOT_ALPHA,
        linewidths=0,
        zorder=2,
    )


def _pooled_median(sub_cat: pd.DataFrame) -> float:
    """Median ``rel_change_pct`` over affected routes, all ambition cases pooled.

    Routes below the threshold are mostly solver noise and would pull the median back to ~0.

    Args:
        sub_cat: Frame of one parameter and impact category.

    Returns:
        The median; NaN if no route is affected.
    """
    return sub_cat.loc[sub_cat["affected"], "rel_change_pct"].median()


def _median_marker_style(color: str) -> dict:
    """Diamond marker: outline in the category colour, fill a very light tint of it.

    Args:
        color: Category colour.

    Returns:
        Keyword arguments for ``Axes.plot`` / ``Line2D``.
    """
    return dict(
        marker="D",
        linestyle="",
        markersize=ps.PARAMETER_EFFECTS_MEDIAN_SIZE,
        markeredgecolor=color,
        markerfacecolor=ps.tint(color, ps.PARAMETER_EFFECTS_MEDIAN_TINT),
        markeredgewidth=ps.PARAMETER_EFFECTS_MEDIAN_EDGE_WIDTH,
    )


def plot_parameter_effects(
    effects: pd.DataFrame | None = None,
    year: int = 2050,
    out_path: Path | None = None,
    height_mm: float = 150,
) -> Figure:
    """One panel per parameter (7x2 grid) showing the relative change per impact category.

    Each panel has its own symlog y-axis, so a barely-affected parameter is not squashed by another
    panel's outliers. Each impact category is one x position with two layers: a faint sina-jittered
    scatter of every route with a non-zero change, and one diamond at the median of all affected
    routes (low, med and high cases pooled). Hue marks the impact category. The legend sits centred in a
    thin strip below the grid. Saves a 600 dpi PNG (ES&T double-column width).

    Args:
        effects: Result of ``load_parameter_effects``; read if omitted.
        year: Scenario year.
        out_path: Output PNG; defaults to ``cfg.PARAMETER_EFFECTS_FIG``.
        height_mm: Canvas height.

    Returns:
        The figure.
    """
    effects = load_parameter_effects(year) if effects is None else effects
    cat_keys, cat_labels = CATEGORY_KEYS, CATEGORY_LABELS
    params = ps.PARAMETER_EFFECTS_ORDER
    n_cols, n_rows = 7, 2  # 14 params exactly
    rng = np.random.default_rng(0)  # fixed seed: sina jitter is reproducible across runs

    ps.apply_style()
    fig = plt.figure(figsize=(ps.mm_to_inch(ps.EST_DOUBLE_MM), ps.mm_to_inch(height_mm)))
    # A separate, thin subfigure for the legend
    grid_fig, legend_fig = fig.subfigures(2, 1, height_ratios=[1, 0.11], hspace=0)
    axes = grid_fig.subplots(n_rows, n_cols, sharex=True, sharey=False)
    grid_fig.get_layout_engine().set(wspace=0.08, hspace=0.08)
    axes_flat = axes.flatten()

    for i, param in enumerate(params):
        ax = axes_flat[i]
        sub_param = effects[effects["parameter"] == param]
        for c_idx, cat in enumerate(cat_keys):
            cat_abbrev = ps.IMPACT_CATEGORY_ABBREV[cat]
            color = ps.PARAMETER_EFFECTS_CATEGORY_HUES[cat_abbrev]
            sub_cat = sub_param[sub_param["impact_category"] == cat]
            affected_frac = sub_cat["affected"].mean() if len(sub_cat) else 0.0
            max_halfwidth = _affected_halfwidth(affected_frac)
            _draw_context_dots(
                ax,
                sub_cat["rel_change_pct"].to_numpy(),
                c_idx,
                color,
                max_halfwidth,
                rng,
            )
            median = _pooled_median(sub_cat)
            if pd.notna(median):
                ax.plot(c_idx, median, zorder=4, **_median_marker_style(color))
        panel_extreme = sub_param["rel_change_pct"].abs().max()
        panel_y_lim = (
            panel_extreme * 1.15
            if pd.notna(panel_extreme) and panel_extreme >= ps.PARAMETER_EFFECTS_THRESHOLD_PCT
            else 10.0
        )
        ax.set_yscale("symlog", linthresh=ps.PARAMETER_EFFECTS_LINTHRESH)  # own axis: set per panel
        ax.set_ylim(-panel_y_lim, panel_y_lim)
        ax.axhline(0, **ps.PARAMETER_EFFECTS_ZERO_LINE)
        # wrapped to 2 lines: narrow panels leave no room for the longer parameter names on one
        # line, which otherwise overflows into the neighbouring panel's title
        title = textwrap.fill(
            ps.PARAMETER_EFFECTS_LABELS[param],
            14,
            break_on_hyphens=False,
            break_long_words=False,
        )
        ax.set_title(title, fontsize=7, pad=6, linespacing=1.15)
        ax.set_xlim(-0.5, len(cat_keys) - 0.5)
        ax.set_xticks(range(len(cat_keys)))
        ax.xaxis.set_minor_locator(NullLocator())  # categorical x-axis: no minor ticks between them
        ax.set_xticklabels(cat_labels, rotation=90, ha="center", va="top", fontsize=7)
        ax.grid(False, axis="x")

    # x labels only on each column's bottom-most populated panel
    for i, ax in enumerate(axes_flat[: len(params)]):
        ax.tick_params(axis="x", labelbottom=(i // n_cols == n_rows - 1))

    fig.supylabel("Change of impact category results (%)", fontsize=8)

    def _dot(color: str) -> Line2D:
        return Line2D(
            [], [], marker="o", linestyle="", markersize=4, markerfacecolor=color, markeredgewidth=0
        )

    # Legend strip: category colours in x-axis order, then the median diamond, centred below the grid
    legend_ax = legend_fig.subplots()
    legend_ax.axis("off")
    neutral = "#6B6B6B"
    legend_ax.legend(
        [_dot(ps.PARAMETER_EFFECTS_CATEGORY_HUES[cat]) for cat in cat_labels]
        + [Line2D([], [], **_median_marker_style(neutral))],
        cat_labels + ["Median"],
        loc="center",
        bbox_to_anchor=(0.5, 0.5),
        fontsize=8,
        ncol=len(cat_labels) + 1,
        title="Impact category",
        frameon=False,
        handlelength=1.0,
        columnspacing=0.8,
    )

    out_path = out_path or cfg.PARAMETER_EFFECTS_FIG
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path)
    return fig
