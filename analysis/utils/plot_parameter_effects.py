"""Parameter-effects figures: 2050 relative change per parameter, impact category and ambition case.

Used by ``analysis/05b_plot_route_contributions.ipynb``. Style, parameter grouping, labels and
thresholds live in ``utils/plot_style.py``; shared functional-unit helpers in ``utils/plotting.py``.

``plot_parameter_effects``: one panel per parameter, the five impact categories on the x-axis and the
2050 relative change vs. the background-only baseline on the y-axis, one sina-jittered dot per
affected production route and ambition case. ``plot_parameter_effects_tornado``: the same medians as
one compact grouped-bar chart.
"""

from __future__ import annotations

import sys
import textwrap
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from matplotlib.ticker import NullLocator

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as cfg
from utils import plot_style as ps
from utils.plotting import pa_background, resolve_contribution_fus_all


def route_functional_units(yml_path: Path | None = None) -> list[str]:
    """CSV ``functional_unit`` labels of the 217 production routes in the yaml.

    Excludes the 49 "<commodity> global market" entries: a market is the weighted average of its
    own routes, so counting it alongside them would count each route's effect twice.
    """
    return sorted(resolve_contribution_fus_all(yml_path=yml_path)["csv_label"])


def parameter_effects_scenarios(year: int = 2050) -> dict[str, tuple[str, str]]:
    """Map "{parameter} {year} ({case})" foreground scenario names to (parameter, case), for the
    13 single-lever parameters (``config.SINGLE_LEVER_TECHS``, 2050 only) plus "ore grade" (part
    of the pathway-of-ambition scenarios, defined at every year)."""
    return {
        f"{p} {year} ({case})": (p, case)
        for p in ps.PARAMETER_EFFECTS_ORDER
        for case in ps.PARAMETER_EFFECTS_CASE_ORDER
    }


def load_parameter_effects(
    year: int = 2050, csv_path: Path | None = None, threshold_pct: float | None = None
) -> pd.DataFrame:
    """2050 relative change vs. the background-only baseline, per production route, parameter,
    case and impact category (individual-parameter application only, not "all parameters").

    Routes with a zero baseline score for an impact category (division by zero) are dropped
    silently -- this only affects a handful of (route, impact category) pairs where the baseline
    LCA score itself is exactly zero (e.g. water use for two As/Tl recovery routes).

    Columns: functional_unit, parameter, case, impact_category, category_abbrev, score, baseline,
    rel_change_pct, direction ("increase"/"decrease"), affected (|rel_change_pct| >= threshold_pct).
    """
    csv_path = csv_path or cfg.RESULTS_TOTAL_CSV
    threshold_pct = ps.PARAMETER_EFFECTS_THRESHOLD_PCT if threshold_pct is None else threshold_pct
    background = pa_background(year)
    routes = set(route_functional_units())
    categories = list(ps.IMPACT_CATEGORY_ABBREV)
    scen = parameter_effects_scenarios(year)

    df = pd.read_csv(csv_path)
    df = df[
        (df["scenario_bg"] == background)
        & df["functional_unit"].isin(routes)
        & df["impact_category"].isin(categories)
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
    affected_frac: float, max_halfwidth: float = ps.PARAMETER_EFFECTS_STRIP_MAX_HALFWIDTH
) -> float:
    """Max sina-jitter half-width for a case whose ``affected_frac`` share of routes moved by at
    least ``ps.PARAMETER_EFFECTS_THRESHOLD_PCT``, linearly between the floor (0 % affected) and
    ``max_halfwidth`` (100 % affected). See the constant's comment in ``plot_style.py`` for why
    this replaces a plain per-column density normalization."""
    floor = ps.PARAMETER_EFFECTS_STRIP_WIDTH_FLOOR
    return max_halfwidth * (floor + (1 - floor) * affected_frac)


def _symlog_transform(y: np.ndarray, linthresh: float) -> np.ndarray:
    """Approximate a matplotlib symlog transform: linear within +-linthresh, log10 beyond. Used
    only to space sina-plot jitter consistently with the axis the points are drawn on, not for
    the axis itself (``ax.set_yscale("symlog", ...)`` does that)."""
    y = np.asarray(y, dtype=float)
    abs_y = np.abs(y)
    return np.sign(y) * np.where(abs_y <= linthresh, abs_y / linthresh, 1 + np.log10(abs_y / linthresh))


def _sina_offsets(
    values: np.ndarray, rng: np.random.Generator, max_halfwidth: float, linthresh: float | None = None
) -> np.ndarray:
    """Horizontal jitter for a sina-style strip plot: each point is placed uniformly at random
    within a half-width proportional to the local point density at its (symlog-transformed) y
    value, so a column fills out like a violin plot where points are dense and stays narrow
    where they are sparse. ``max_halfwidth`` is reached only by the single densest point in
    ``values`` -- see ``_affected_halfwidth`` for scaling it so columns stay comparable."""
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
    """Drop non-finite values and changes that are exactly zero (the route was not touched at all
    by this scenario, as opposed to changed by less than the affected threshold)."""
    values = values[np.isfinite(values)]
    return values[values != 0.0]


def _draw_context_dots(
    ax,
    values: np.ndarray,
    pos: float,
    color: str,
    max_halfwidth: float,
    rng: np.random.Generator,
    vertical: bool = True,
) -> None:
    """Faint, sina-jittered scatter of every non-zero-change route in ``values`` (all three cases
    pooled -- ambition is carried by the range bar drawn on top, not by dot colour), at position
    ``pos``, in ``color`` and ``ps.PARAMETER_EFFECTS_CONTEXT_DOT_ALPHA``. ``vertical=True`` jitters
    sideways around x=``pos`` (Figure 1); ``vertical=False`` jitters up/down around y=``pos``
    (Figure 2's tornado rows), with the route values themselves plotted on x."""
    values = _drop_zero(values)
    if len(values) == 0:
        return
    jitter = _sina_offsets(values, rng, max_halfwidth)
    xy = (pos + jitter, values) if vertical else (values, pos + jitter)
    ax.scatter(
        *xy,
        s=ps.PARAMETER_EFFECTS_DOT_SIZE,
        c=color,
        alpha=ps.PARAMETER_EFFECTS_CONTEXT_DOT_ALPHA,
        linewidths=0,
        zorder=2,
    )


def _case_medians(sub_cat: pd.DataFrame) -> dict[str, float]:
    """Median ``rel_change_pct`` per ambition case, over affected routes only
    (|change| >= ps.PARAMETER_EFFECTS_THRESHOLD_PCT) -- routes touched by less than that are
    mostly solver noise and would otherwise pull a rarely-affected case's median back to ~0."""
    affected = sub_cat[sub_cat["affected"]]
    return {
        case: affected.loc[affected["case"] == case, "rel_change_pct"].median()
        for case in ps.PARAMETER_EFFECTS_CASE_ORDER
    }


def _draw_range_bar(
    ax,
    low: float,
    high: float,
    med: float,
    pos: float,
    color: str,
    width: float = ps.PARAMETER_EFFECTS_RANGE_BAR_WIDTH,
    vertical: bool = True,
) -> bool:
    """Floating bar from ``low`` to ``high`` (order-independent -- drawn between whichever is
    smaller/larger) centred at ``pos``, with a tick at ``med``. ``vertical=True`` draws a vertical
    bar at x=``pos`` (Figure 1: one impact-category column); ``vertical=False`` draws a horizontal
    bar at y=``pos`` (Figure 2's tornado rows). Returns False (drawing nothing) if either end is
    undefined -- that case never reached the affected threshold for this parameter/category.

    A low and high that round to the same value would otherwise be an invisible, zero-area
    rectangle (or, worse, render as just its own two edge strokes); that case is drawn as a single
    thick line instead.
    """
    if pd.isna(low) or pd.isna(high):
        return False
    v0, v1 = sorted((low, high))
    half = width / 2
    # A gap this small is sub-pixel on a symlog axis spanning multiple orders of magnitude anyway
    # (a 0.1-percentage-point difference is invisible once the axis also has to show a 1000%
    # outlier elsewhere), so it is drawn as a single line rather than an unreadably thin rectangle.
    degenerate = np.isclose(v0, v1, rtol=0.03, atol=1e-2)
    span = (
        ((pos - half, pos + half), (v0, v0))
        if degenerate and vertical
        else ((v0, v0), (pos - half, pos + half)) if degenerate else None
    )
    if degenerate:
        ax.plot(*span, color=color, linewidth=2.2, solid_capstyle="butt", zorder=4)
    elif vertical:
        ax.add_patch(
            Rectangle(
                (pos - half, v0),
                width,
                v1 - v0,
                facecolor=color,
                alpha=ps.PARAMETER_EFFECTS_RANGE_BAR_ALPHA,
                **ps.PARAMETER_EFFECTS_RANGE_BAR_EDGE,
            )
        )
    else:
        ax.add_patch(
            Rectangle(
                (v0, pos - half),
                v1 - v0,
                width,
                facecolor=color,
                alpha=ps.PARAMETER_EFFECTS_RANGE_BAR_ALPHA,
                **ps.PARAMETER_EFFECTS_RANGE_BAR_EDGE,
            )
        )
    if pd.notna(med):
        tick = ([pos - half, pos + half], [med, med]) if vertical else ([med, med], [pos - half, pos + half])
        ax.plot(*tick, **ps.PARAMETER_EFFECTS_RANGE_TICK_STYLE)
    return True


def plot_parameter_effects(
    effects: pd.DataFrame | None = None,
    year: int = 2050,
    out_path: Path | None = None,
    height_mm: float = 150,
) -> plt.Figure:
    """One panel per parameter (``ps.PARAMETER_EFFECTS_GROUPS`` order, a 7x2 grid) with the five
    impact category abbreviations on the x-axis, and the ``year`` relative change vs. the
    background-only baseline on its own symlog y-axis (independent per panel, so a barely-affected
    parameter isn't squashed flat by another panel's outliers). Each impact category is one x
    position with two layers:

    - a faint scatter of every route whose change is not exactly zero, all three ambition cases
      pooled (context: how routes actually behave, jittered sideways by local point density like
      a sina/violin plot);
    - a bold floating bar in front of it, spanning the low-ambition median to the high-ambition
      median (both over affected routes only), with a tick at the med-ambition median -- the
      headline "what does this lever do" summary, replacing the previous per-panel boxplot.

    Hue marks the impact category (matching its x-axis label); ambition is a position (the bar's
    span and tick), not a colour. Sign is read from position relative to the zero line. The legend
    (category colours plus a "how to read" demo of the bar) sits in its own thin strip below the
    panel grid, not in a reserved grid cell.

    ``effects`` can be passed to skip re-reading the CSV (output of ``load_parameter_effects``).
    Saves a 600 dpi PNG (ES&T double-column width) and returns the figure.
    """
    effects = load_parameter_effects(year) if effects is None else effects
    cat_keys = list(ps.IMPACT_CATEGORY_ABBREV)
    cat_labels = list(ps.IMPACT_CATEGORY_ABBREV.values())
    params = ps.PARAMETER_EFFECTS_ORDER
    n_cols, n_rows = 7, 2  # 14 params exactly
    rng = np.random.default_rng(0)  # fixed seed: sina jitter is reproducible across runs

    ps.apply_style()
    fig = plt.figure(figsize=(ps.mm_to_inch(ps.EST_DOUBLE_MM), ps.mm_to_inch(height_mm)))
    # A separate, thin subfigure for the legend -- rather than a reserved grid cell -- so it can be
    # sized to the minimum height its own content needs instead of one full panel's height, and so
    # it never shares (and cannot accidentally clobber) the panel grid's x-axis.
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
            _draw_context_dots(ax, sub_cat["rel_change_pct"].to_numpy(), c_idx, color, max_halfwidth, rng)
            low, med, high = _case_medians(sub_cat).values()
            _draw_range_bar(ax, low, high, med, c_idx, color)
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
            ps.PARAMETER_EFFECTS_LABELS[param], 14, break_on_hyphens=False, break_long_words=False
        )
        ax.set_title(title, fontsize=7, pad=6, linespacing=1.15)
        ax.set_xlim(-0.5, len(cat_keys) - 0.5)
        ax.set_xticks(range(len(cat_keys)))
        ax.xaxis.set_minor_locator(NullLocator())  # categorical x-axis: no minor ticks between them
        ax.set_xticklabels(cat_labels, rotation=90, ha="center", va="top", fontsize=7)
        ax.grid(False, axis="x")

    # x labels only on each column's bottom-most populated panel (every column is fully populated
    # in this 7x2 grid, so that is always the bottom row -- unlike the previous 5x3 layout, where
    # the reserved legend cell left some columns one row short).
    for i, ax in enumerate(axes_flat[: len(params)]):
        ax.tick_params(axis="x", labelbottom=(i // n_cols == n_rows - 1))

    fig.supylabel("Change of impact category results (%)", fontsize=8)

    def _dot(color, alpha=1.0):
        return Line2D(
            [],
            [],
            marker="o",
            linestyle="",
            markersize=4,
            markerfacecolor=color,
            markeredgewidth=0,
            alpha=alpha,
        )

    # Legend strip: category colours (left, in the same order as the x-axis) and a compact "how to
    # read" demo of the range bar (right), both in one row so the strip stays as short as possible.
    legend_ax = legend_fig.subplots()
    legend_ax.axis("off")
    legend_ax.set_xlim(0, 1)
    legend_ax.set_ylim(0, 1)

    legend_ax.legend(
        [_dot(ps.PARAMETER_EFFECTS_CATEGORY_HUES[cat]) for cat in cat_labels],
        cat_labels,
        loc="center left",
        bbox_to_anchor=(0.0, 0.5),
        fontsize=8,
        ncol=len(cat_labels),
        title="Impact category",
        frameon=False,
        handlelength=1.0,
        columnspacing=0.8,
    )

    # "How to read" demo, drawn with real artists rather than described in words: a neutral-grey
    # worked example of one category column, since a floating bar with a tick needs showing once
    # to read at a glance.
    demo_x, neutral = 0.52, "#6B6B6B"
    rng_demo = np.random.default_rng(1)
    demo_y = np.concatenate(
        [rng_demo.normal(0.28, 0.05, 14), rng_demo.normal(0.72, 0.05, 14), rng_demo.uniform(0.08, 0.92, 6)]
    )
    jitter = _sina_offsets(demo_y, rng_demo, max_halfwidth=0.045, linthresh=1.0)
    legend_ax.scatter(
        demo_x + jitter,
        demo_y,
        s=ps.PARAMETER_EFFECTS_DOT_SIZE,
        c=neutral,
        alpha=ps.PARAMETER_EFFECTS_CONTEXT_DOT_ALPHA,
        linewidths=0,
        zorder=2,
    )
    _draw_range_bar(legend_ax, 0.28, 0.72, 0.50, demo_x, neutral, width=0.05)
    label_style = dict(fontsize=7, color="#666666", va="center")
    legend_ax.text(demo_x + 0.05, 0.72, "high-case median", ha="left", **label_style)
    legend_ax.text(demo_x + 0.05, 0.50, "med-case median (tick)", ha="left", **label_style)
    legend_ax.text(demo_x + 0.05, 0.28, "low-case median", ha="left", **label_style)

    out_path = out_path or cfg.PARAMETER_EFFECTS_FIG
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path)
    return fig


# --------------------------------------------------------------------------------------------
# Parameter effects, tornado view: same underlying medians as the range bars in Figure 1, but as
# one compact grouped-bar chart (all 14 parameters, no per-route detail) so the trade-off across
# categories reads directly off a single row.
# --------------------------------------------------------------------------------------------
def plot_parameter_effects_tornado(
    effects: pd.DataFrame | None = None, year: int = 2050, out_path: Path | None = None
) -> plt.Figure:
    """One row per parameter (theme order, no group headers), five faint dot clouds (one per
    impact category, every non-zero-change route, all cases pooled -- the same context layer as
    Figure 1) with a bold horizontal floating bar in front of each, diverging from zero on a
    shared symlog x-axis. Each bar spans the low-ambition median to the high-ambition median
    (affected routes only, see ``_case_medians``), with a tick at the med-ambition median. A light
    grey line separates each parameter's row from the next across the full plot width.

    ``effects`` can be passed to skip re-reading the CSV (output of ``load_parameter_effects``).
    Saves a 600 dpi PNG (ES&T double-column width) and returns the figure.
    """
    effects = load_parameter_effects(year) if effects is None else effects
    cat_keys = list(ps.IMPACT_CATEGORY_ABBREV)
    cat_labels = list(ps.IMPACT_CATEGORY_ABBREV.values())
    n_cat = len(cat_keys)
    rng = np.random.default_rng(0)  # fixed seed: sina jitter is reproducible across runs

    params = ps.PARAMETER_EFFECTS_ORDER
    param_h = 1.0
    total_h = param_h * len(params)
    y_centers = [total_h - param_h * (i + 0.5) for i in range(len(params))]

    bar_height = param_h * 0.15
    cat_offsets = np.linspace(-param_h * 0.36, param_h * 0.36, n_cat)

    # First pass: gather each row's dots and bar extent, and the shared x-range they all need,
    # before drawing (the x-range now has to cover the dots' outliers too, not just the medians).
    row_specs, param_has_bar = [], {}
    x_extreme = 0.0
    for param, y in zip(params, y_centers):
        sub_param = effects[effects["parameter"] == param]
        param_has_bar[param] = False
        for cat, off in zip(cat_keys, cat_offsets):
            cat_abbrev = ps.IMPACT_CATEGORY_ABBREV[cat]
            color = ps.PARAMETER_EFFECTS_CATEGORY_HUES[cat_abbrev]
            sub_cat = sub_param[sub_param["impact_category"] == cat]
            values = sub_cat["rel_change_pct"].to_numpy()
            nonzero = _drop_zero(values)
            if len(nonzero):
                x_extreme = max(x_extreme, np.abs(nonzero).max())
            affected_frac = sub_cat["affected"].mean() if len(sub_cat) else 0.0
            max_halfwidth = _affected_halfwidth(affected_frac, ps.PARAMETER_EFFECTS_TORNADO_DOT_MAX_HALFWIDTH)
            low, med, high = _case_medians(sub_cat).values()
            if pd.notna(low) and pd.notna(high):
                param_has_bar[param] = True
            row_specs.append((y + off, values, max_halfwidth, low, high, med, color))
    x_lim = x_extreme * 1.15 if x_extreme > 0 else 10.0

    ps.apply_style()
    # layout="none" overrides the style's constrained-layout default: the left-margin row labels
    # sit outside the axes proper, which constrained layout doesn't reserve space for, so the
    # margins below are set by hand instead.
    fig, ax = plt.subplots(
        figsize=(ps.mm_to_inch(ps.EST_DOUBLE_MM), ps.mm_to_inch(min(233, 45 + total_h * 11))), layout="none"
    )
    fig.subplots_adjust(left=0.30, right=0.98, top=0.85, bottom=0.08)

    for y, values, max_halfwidth, low, high, med, color in row_specs:
        _draw_context_dots(ax, values, y, color, max_halfwidth, rng, vertical=False)
        _draw_range_bar(ax, low, high, med, y, color, width=bar_height, vertical=False)

    # A light separator between consecutive parameter rows, spanning the full axis width -- the
    # replacement for the bold group-header rows this figure used to carry.
    for i in range(1, len(params)):
        ax.axhline(total_h - param_h * i, color="#D9D9D9", linewidth=0.5, zorder=1)

    ax.axvline(0, color="black", linewidth=0.6, zorder=3)
    ax.set_xscale("symlog", linthresh=ps.PARAMETER_EFFECTS_LINTHRESH)
    ax.set_xlim(-x_lim, x_lim)
    ax.set_ylim(0, total_h)
    ax.set_yticks([])
    ax.grid(True, axis="x", which="major")
    ax.grid(False, axis="y")
    ax.set_xlabel("Change in impact score vs. no parameter applied, 2050 (%)", fontsize=8)

    label_transform = ax.get_yaxis_transform()  # x in axes fraction, y in data -- for the row labels
    for param, y in zip(params, y_centers):
        ax.text(
            -0.02,
            y,
            ps.PARAMETER_EFFECTS_LABELS[param],
            transform=label_transform,
            ha="right",
            va="center",
            fontsize=7,
            clip_on=False,
        )
        if not param_has_bar[param]:
            ax.text(
                0.02,
                y,
                f"no route affected by ≥{ps.PARAMETER_EFFECTS_THRESHOLD_PCT:g}%",
                transform=label_transform,
                ha="left",
                va="center",
                fontsize=6,
                style="italic",
                color="#666666",
                clip_on=False,
            )

    handles = [
        Line2D(
            [],
            [],
            marker="s",
            linestyle="",
            markersize=6,
            markerfacecolor=ps.PARAMETER_EFFECTS_CATEGORY_HUES[c],
            markeredgewidth=0,
        )
        for c in cat_labels
    ]
    ax.legend(
        handles,
        cat_labels,
        loc="lower center",
        bbox_to_anchor=(0.5, 1.0),
        ncol=n_cat,
        fontsize=7,
        frameon=False,
        title="Impact category (colour)",
        handletextpad=0.4,
        columnspacing=1.0,
    )
    # Figure-fraction, not axes-fraction: the legend above the axes already claims most of the
    # margin subplots_adjust reserved, so a caption placed via ax.transAxes risks landing above
    # the canvas edge and being clipped: fig.text is anchored to the whole canvas instead.
    fig.text(
        0.5,
        0.975,
        "Bar: low- to high-ambition median (affected routes only)   —   " "Tick: med-ambition median",
        ha="center",
        va="top",
        fontsize=6,
        color="#666666",
    )

    out_path = out_path or cfg.PARAMETER_EFFECTS_TORNADO_FIG
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path)
    return fig
