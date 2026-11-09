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
from matplotlib.colors import Colormap, LinearSegmentedColormap, SymLogNorm, to_rgb
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import config as cfg
from utils.plotting import plot_style as ps
from utils.plotting.plotting import pa_background, resolve_contribution_fus, resolve_contribution_fus_all

CATEGORY_KEYS = list(ps.IMPACT_CATEGORY_ABBREV)  # impact categories in display order
CATEGORY_LABELS = list(ps.IMPACT_CATEGORY_ABBREV.values())  # their x-axis abbreviations
GWP_CATEGORY = cfg.METHODS[0][2]  # first impact category of the configured methods
TOTAL_LEVER = "all parameters"  # last heat-map column: every parameter at once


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


def _relative_change_pct(score: pd.Series, baseline: pd.Series) -> pd.Series:
    """Change of a score vs. its baseline in %, relative to the baseline's magnitude.

    Args:
        score: Scenario scores.
        baseline: Background-only scores, aligned with ``score``.

    Returns:
        (score - baseline) / |baseline| * 100.
    """
    return (score - baseline) / baseline.abs() * 100


def _change_pct_of_reference(score: pd.Series, subtract: pd.Series, reference: pd.Series) -> pd.Series:
    """Change of a score vs. ``subtract`` in %, relative to the magnitude of a different reference.

    Args:
        score: Scenario scores.
        subtract: Scores deducted from ``score``, aligned with it.
        reference: Scores whose magnitude the difference is expressed in, aligned with ``score``.

    Returns:
        (score - subtract) / |reference| * 100.
    """
    return (score - subtract) / reference.abs() * 100


def load_parameter_effects(
    year: int = 2050,
    csv_path: Path | None = None,
    threshold_pct: float | None = None,
    start_year: int = 2025,
    pathway: str | None = None,
) -> pd.DataFrame:
    """Relative change per route, parameter, case and impact category.

    Individual-parameter scenarios (not "all parameters") are measured against the background-only
    score of ``year``. The ``ps.BACKGROUND_PANEL`` rows hold the background-only score of ``year``
    against that of ``start_year`` (no foreground change, so no case). Routes with a zero baseline
    score (a handful of pairs, e.g. water use of two As/Tl recovery routes) are dropped silently.

    Args:
        year: Scenario year.
        csv_path: The results CSV; defaults to ``cfg.RESULTS_TOTAL_CSV``.
        threshold_pct: |change| in % from which a route counts as affected; defaults to
            ``ps.PARAMETER_EFFECTS_THRESHOLD_PCT``.
        start_year: Year the background change is measured from.
        pathway: Background pathway of the scenarios in the CSV; defaults to ``cfg.MAIN_BG_PATHWAY``.

    Returns:
        Frame with columns functional_unit, parameter, case, impact_category, category_abbrev, score,
        baseline, rel_change_pct, direction ("increase"/"decrease") and affected.

    Raises:
        ValueError: If a parameter-effect scenario is missing from the CSV.
    """
    csv_path = csv_path or cfg.RESULTS_TOTAL_CSV
    threshold_pct = ps.PARAMETER_EFFECTS_THRESHOLD_PCT if threshold_pct is None else threshold_pct
    routes = set(route_functional_units())
    scen = parameter_effects_scenarios(year)
    keys = ["functional_unit", "impact_category"]

    df = pd.read_csv(csv_path)
    df = df[df["functional_unit"].isin(routes) & df["impact_category"].isin(CATEGORY_KEYS)]

    def _background_only(bg_year: int) -> pd.Series:
        rows = df[(df["scenario_bg"] == pa_background(bg_year, pathway)) & df["scenario_fg"].isna()]
        return rows.set_index(keys)["score"]

    baseline, start_baseline = _background_only(year), _background_only(start_year)

    eff = df[(df["scenario_bg"] == pa_background(year, pathway)) & df["scenario_fg"].isin(scen)].copy()
    missing = set(scen) - set(eff["scenario_fg"].unique())
    if missing:
        raise ValueError(f"parameter-effect scenarios missing from {csv_path.name}: {sorted(missing)}")
    eff["parameter"] = eff["scenario_fg"].map(lambda s: scen[s][0])
    eff["case"] = eff["scenario_fg"].map(lambda s: scen[s][1])
    eff["baseline"] = eff.set_index(keys).index.map(baseline)

    background = baseline.rename("score").to_frame()
    background["baseline"] = start_baseline.reindex(background.index)
    background = background.reset_index().assign(parameter=ps.BACKGROUND_PANEL, case="-")

    eff = pd.concat([eff, background], ignore_index=True)
    eff = eff[eff["baseline"].notna() & (eff["baseline"] != 0)]

    eff["rel_change_pct"] = _relative_change_pct(eff["score"], eff["baseline"])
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


def _decade_ticks(limit: float) -> np.ndarray:
    """Symlog y ticks of one panel: zero and +-10^k from the linear threshold up to the limit.

    A panel whose limit lies below the linear threshold gets +-10^k of its own magnitude only
    (e.g. +-10^-1 for a limit of 0.86), instead of the auto-located limit values; its zero tick is
    dropped, as the labels would collide (the zero line is drawn anyway).

    Args:
        limit: Absolute y-limit of the panel.

    Returns:
        The tick positions, ascending.
    """
    k_top = int(np.floor(np.log10(limit)))
    k_low = min(int(round(np.log10(ps.PARAMETER_EFFECTS_LINTHRESH))), k_top)
    decades = 10.0 ** np.arange(k_low, k_top + 1)
    zero = [] if limit < ps.PARAMETER_EFFECTS_LINTHRESH else [0.0]
    return np.concatenate([-decades[::-1], zero, decades])


def _route_counts(effects: pd.DataFrame) -> dict[str, int]:
    """Number of routes a parameter applies to: |change| above float noise in any category or case.

    Noise is ``ps.ROUTE_HEATMAP_ZERO_TOL_PCT``, the heat map's true-zero tolerance; without it every
    parameter would count every route. The background panel gets the number of routes that any
    single parameter applies to.

    Args:
        effects: Result of ``load_parameter_effects``.

    Returns:
        The route count per parameter, including ``ps.BACKGROUND_PANEL``.
    """
    changed = effects[effects["rel_change_pct"].abs() > ps.ROUTE_HEATMAP_ZERO_TOL_PCT]
    counts = changed.groupby("parameter")["functional_unit"].nunique()
    counts = counts.reindex(ps.PARAMETER_PANEL_ORDER, fill_value=0).to_dict()
    params = changed[changed["parameter"] != ps.BACKGROUND_PANEL]
    counts[ps.BACKGROUND_PANEL] = params["functional_unit"].nunique()
    return counts


def plot_parameter_effects(
    effects: pd.DataFrame | None = None,
    year: int = 2050,
    out_path: Path | None = None,
    height_mm: float = 150,
) -> Figure:
    """One panel per parameter (``ps.PARAMETER_EFFECTS_GRID``) showing the relative change per category.

    The first panel is the background change (2025 -> 2050, no foreground change), the others the
    single parameters in ``ps.PARAMETER_EFFECTS_ORDER``. Each panel has its own symlog y-axis, so a
    barely-affected parameter is not squashed by another panel's outliers. Each impact category is
    one x position holding a sina-jittered scatter of every route with a non-zero change (low, med
    and high cases pooled). Hue marks the impact category; the legend sits in a strip below the grid.
    A grey "n=<routes>" between each panel and its title gives the number of routes drawn (``_route_counts``).
    Saves a 600 dpi PNG (ES&T double-column width).

    Args:
        effects: Result of ``load_parameter_effects``; read if omitted.
        year: Scenario year.
        out_path: Output PNG; defaults to ``cfg.PARAMETER_EFFECTS_FIG``.
        height_mm: Canvas height.

    Returns:
        The figure.

    Raises:
        ValueError: If the panels do not exactly fill ``ps.PARAMETER_EFFECTS_GRID``.
    """
    effects = load_parameter_effects(year) if effects is None else effects
    cat_keys, cat_labels = CATEGORY_KEYS, CATEGORY_LABELS
    params = ps.PARAMETER_PANEL_ORDER
    n_rows, n_cols = ps.PARAMETER_EFFECTS_GRID
    if len(params) != n_rows * n_cols:
        raise ValueError(f"{len(params)} panels do not fill a {n_rows} x {n_cols} grid")
    rng = np.random.default_rng(0)  # fixed seed: sina jitter is reproducible across runs
    route_counts = _route_counts(effects)

    ps.apply_style()
    fig = plt.figure(figsize=(ps.mm_to_inch(ps.EST_DOUBLE_MM), ps.mm_to_inch(height_mm)))
    # a separate, thin subfigure for the legend below the panel grid
    grid_fig, legend_fig = fig.subfigures(
        2, 1, height_ratios=[1, ps.PARAMETER_EFFECTS_LEGEND_RATIO], hspace=0
    )
    axes = grid_fig.subplots(n_rows, n_cols, sharex=True, sharey=False)
    grid_fig.get_layout_engine().set(wspace=0.08, hspace=0.08)
    axes_flat = axes.flatten()

    for ax, param in zip(axes_flat, params):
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
        panel_extreme = sub_param["rel_change_pct"].abs().max()
        panel_y_lim = (
            panel_extreme * 1.15
            if pd.notna(panel_extreme) and panel_extreme >= ps.PARAMETER_EFFECTS_THRESHOLD_PCT
            else 10.0
        )
        ax.set_yscale("symlog", linthresh=ps.PARAMETER_EFFECTS_LINTHRESH)  # own axis: set per panel
        ax.set_ylim(-panel_y_lim, panel_y_lim)
        # route count in the gap between the panel and its title (title pad leaves the room)
        ax.annotate(
            f"n={route_counts[param]}",
            xy=(0.5, 1.0),
            xycoords="axes fraction",
            xytext=(0, ps.PARAMETER_EFFECTS_N_PAD_PT),
            textcoords="offset points",
            ha="center",
            va="bottom",
            color=ps.PARAMETER_EFFECTS_N_COLOR,
            fontsize=ps.PARAMETER_EFFECTS_N_FONTSIZE,
        )
        # powers of ten only: the auto-located limits print as long numbers that widen the column
        ax.yaxis.set_major_locator(FixedLocator(_decade_ticks(panel_y_lim)))
        ax.yaxis.set_minor_locator(NullLocator())
        ax.axhline(0, **ps.PARAMETER_EFFECTS_ZERO_LINE)
        # wrapped to 2 lines: narrow panels leave no room for the longer parameter names on one
        # line, which otherwise overflows into the neighbouring panel's title
        title = textwrap.fill(
            ps.PARAMETER_EFFECTS_LABELS[param],
            18,
            break_on_hyphens=False,
            break_long_words=False,
        )
        ax.set_title(title, fontsize=7, pad=ps.PARAMETER_EFFECTS_TITLE_PAD_PT, linespacing=1.15)
        ax.set_xlim(-0.5, len(cat_keys) - 0.5)
        ax.set_xticks(range(len(cat_keys)))
        ax.xaxis.set_minor_locator(NullLocator())  # categorical x-axis: no minor ticks between them
        ax.set_xticklabels(cat_labels, rotation=90, ha="center", va="top", fontsize=7)
        ax.grid(False, axis="x")

    grid_fig.supylabel("Change of impact category results (%)", fontsize=8)

    def _dot(color: str) -> Line2D:
        return Line2D(
            [], [], marker="o", linestyle="", markersize=4, markerfacecolor=color, markeredgewidth=0
        )

    # "n" drawn as a grey text marker, so the entry reads "n routes"
    n_handle = Line2D([], [], marker="$n$", linestyle="", markersize=5, color=ps.PARAMETER_EFFECTS_N_COLOR)

    # Legend strip: category colours in x-axis order, then the route count, centred below the grid
    legend_ax = legend_fig.subplots()
    legend_ax.axis("off")
    legend_ax.legend(
        [_dot(ps.PARAMETER_EFFECTS_CATEGORY_HUES[cat]) for cat in cat_labels] + [n_handle],
        cat_labels + ["routes"],
        loc="center",
        bbox_to_anchor=(0.5, 0.5),
        fontsize=8,
        ncol=len(cat_labels) + 1,
        title="Impact category",
        title_fontsize=8,
        frameon=False,
        handlelength=1.0,
        columnspacing=0.8,
    )

    out_path = out_path or cfg.PARAMETER_EFFECTS_FIG
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path)
    return fig


# --------------------------------------------------------------------------------------------
# Route x parameter heat map
# --------------------------------------------------------------------------------------------
def heatmap_routes(fus: list[dict[str, str]] | None = None) -> pd.DataFrame:
    """The heat-map routes in row order: markets as ``cfg.CONTRIBUTION_COMMODITY_GRID`` reads row-wise.

    Args:
        fus: Route entries; defaults to ``cfg.FUS_CONTRIBUTION``.

    Returns:
        The ``resolve_contribution_fus`` frame, sorted by market (grid order), then route.
    """
    market_order = [market for row in cfg.CONTRIBUTION_COMMODITY_GRID for market in row]
    fu_df = resolve_contribution_fus(fus)
    fu_df["market_pos"] = fu_df["market"].map(market_order.index)
    return fu_df.sort_values(["market_pos", "route"]).drop(columns="market_pos").reset_index(drop=True)


def load_route_parameter_matrix(
    year: int = 2050,
    case: str = "med",
    impact_category: str = GWP_CATEGORY,
    csv_path: Path | None = None,
    fu_df: pd.DataFrame | None = None,
    start_year: int = 2025,
    pathway: str | None = None,
) -> pd.DataFrame:
    """Relative change per route (rows) for the background change, each parameter and all parameters.

    Columns are ``ps.ROUTE_HEATMAP_BG_COLUMN``, ``ps.PARAMETER_EFFECTS_ORDER`` and "all parameters".
    Every column is expressed in the background-only score of ``start_year``. The background column is
    the background-only score of ``year`` relative to that of ``start_year``; each parameter column is
    the score of the "{parameter} {year} ({case})" scenario minus the background-only score of
    ``year``, i.e. its change on top of the background change (in percentage points). The "all
    parameters" column is that scenario's score relative to the background-only score of
    ``start_year``, i.e. the total change since ``start_year``.

    Args:
        year: Scenario year.
        case: Ambition case, one of ``ps.PARAMETER_EFFECTS_CASE_ORDER``.
        impact_category: Category as in the ``impact_category`` column.
        csv_path: The results CSV; defaults to ``cfg.RESULTS_TOTAL_CSV``.
        fu_df: Result of ``heatmap_routes``; resolved if omitted.
        start_year: Year the background change is measured from.
        pathway: Background pathway of the scenarios in the CSV; defaults to ``cfg.MAIN_BG_PATHWAY``.

    Returns:
        Frame of relative changes in %, indexed by the routes' ``csv_label`` in row order.

    Raises:
        ValueError: If a scenario is missing, a baseline is missing or zero, or a cell is empty.
    """
    csv_path = csv_path or cfg.RESULTS_TOTAL_CSV
    fu_df = heatmap_routes() if fu_df is None else fu_df
    levers = ps.PARAMETER_EFFECTS_ORDER + [TOTAL_LEVER]
    scen = {f"{lever} {year} ({case})": lever for lever in levers}

    df = pd.read_csv(csv_path)
    df = df[(df["impact_category"] == impact_category) & df["functional_unit"].isin(fu_df["csv_label"])]
    background_only = df[df["scenario_fg"].isna()]

    def _baseline(bg_year: int) -> pd.Series:
        scores = background_only[background_only["scenario_bg"] == pa_background(bg_year, pathway)]
        scores = scores.set_index("functional_unit")["score"]
        bad = [fu for fu in fu_df["csv_label"] if scores.get(fu, 0) == 0]
        if bad:
            raise ValueError(f"missing or zero background-only score in {bg_year} for: {bad}")
        return scores

    baseline, start_baseline = _baseline(year), _baseline(start_year)

    eff = df[(df["scenario_bg"] == pa_background(year, pathway)) & df["scenario_fg"].isin(scen)].copy()
    missing = set(scen) - set(eff["scenario_fg"])
    if missing:
        raise ValueError(f"scenarios missing from {csv_path.name}: {sorted(missing)}")
    eff["lever"] = eff["scenario_fg"].map(scen)
    # the total column is the whole change since start_year; a parameter column is its change on top of
    # the background change, so both are expressed in the start_year baseline
    eff["start_baseline"] = eff["functional_unit"].map(start_baseline)
    subtract = np.where(
        eff["lever"] == TOTAL_LEVER, eff["start_baseline"], eff["functional_unit"].map(baseline)
    )
    eff["rel_change_pct"] = _change_pct_of_reference(
        eff["score"], pd.Series(subtract, index=eff.index), eff["start_baseline"]
    )

    matrix = eff.pivot(index="functional_unit", columns="lever", values="rel_change_pct")
    matrix = matrix.reindex(index=fu_df["csv_label"], columns=levers)
    matrix.insert(0, ps.ROUTE_HEATMAP_BG_COLUMN, _relative_change_pct(baseline, start_baseline))
    if matrix.isna().any().any():
        raise ValueError("route x parameter matrix has empty cells")
    return matrix


def _one_line(label: str) -> str:
    """Join a two-line route label of ``cfg.FUS_CONTRIBUTION`` into one line.

    A line break inside a phrase becomes a space, one between phrases a comma.

    Args:
        label: The label, lines separated by a newline.

    Returns:
        The one-line label.
    """
    first, *rest = label.split("\n")
    for line in rest:
        joint = " " if first.endswith(",") or line[:1].islower() else ", "
        first = first + joint + line
    return first


def _heatmap_cmap() -> Colormap:
    """Diverging colour map: dark yellow (decrease) through white (0) to dark purple (increase).

    Returns:
        The colour map.
    """
    colors = ps.ROUTE_HEATMAP_DECREASE[::-1] + ["#FFFFFF"] + ps.ROUTE_HEATMAP_INCREASE
    return LinearSegmentedColormap.from_list("route_heatmap", colors)


def _heatmap_norm() -> SymLogNorm:
    """Symmetric log norm centred on 0, fixed to +-``ps.ROUTE_HEATMAP_LIMIT_PCT`` for every figure.

    Changes beyond the limit are clipped, so they all take the colour of the ramp's end.

    Returns:
        The norm.
    """
    limit = ps.ROUTE_HEATMAP_LIMIT_PCT
    return SymLogNorm(linthresh=ps.PARAMETER_EFFECTS_LINTHRESH, vmin=-limit, vmax=limit, base=10, clip=True)


def _cell_text(value: float) -> str:
    """Annotation of one cell: integer from |10| %, one decimal below, thousands as "<n>k".

    The text carries a true minus sign.

    A true zero reads "0.0"; a nonzero change smaller than 0.1 is shown as +-0.1, so that it stays
    visible as a (tiny) change.

    Args:
        value: Relative change in %.

    Returns:
        The text.
    """
    magnitude = abs(value)
    if magnitude <= ps.ROUTE_HEATMAP_ZERO_TOL_PCT:
        return "0.0"
    shown = max(magnitude, ps.ROUTE_HEATMAP_MIN_SHOWN_PCT)
    if round(shown) >= ps.ROUTE_HEATMAP_THOUSANDS_FROM_PCT:
        text = f"{shown / 1000:.0f}k"  # keeps four-digit values inside the cell
    else:
        text = f"{shown:.0f}" if round(shown, 1) >= 10 else f"{shown:.1f}"
    return ("−" if value < 0 else "") + text


def _draw_heatmap_block(ax: Axes, values: np.ndarray, cmap: Colormap, norm: SymLogNorm) -> None:
    """Colour cells, annotate each one and separate the commodities (pairs of rows).

    The column labels sit above ``ps.ROUTE_HEATMAP_BLANK_ROWS`` blank rows; the block's outline is
    drawn around the cells only, so the blank band stays white.

    Args:
        ax: Axes to draw on; row 0 is drawn at the top.
        values: Relative changes, rows x columns.
        cmap: Colour map.
        norm: Colour norm.
    """
    n_rows, n_cols = values.shape
    ax.pcolormesh(values, cmap=cmap, norm=norm, **ps.ROUTE_HEATMAP_CELL_EDGE)
    for r in range(n_rows):
        for c in range(n_cols):
            ax.text(
                c + 0.5,
                r + 0.5,
                _cell_text(values[r, c]),
                ha="center",
                va="center",
                fontsize=ps.ROUTE_HEATMAP_ANNOT_FONTSIZE,
                color="white" if abs(values[r, c]) >= ps.ROUTE_HEATMAP_WHITE_TEXT_FROM_PCT else "black",
            )
    for y in range(2, n_rows, 2):  # two routes per commodity
        ax.axhline(y, **ps.ROUTE_HEATMAP_COMMODITY_SEPARATOR)
    ax.set_xlim(0, n_cols)
    ax.set_ylim(n_rows, -ps.ROUTE_HEATMAP_BLANK_ROWS)
    ax.set_frame_on(False)
    ax.add_patch(
        Rectangle(
            (0, 0),
            n_cols,
            n_rows,
            fill=False,
            edgecolor="black",
            linewidth=ps.STYLE_RC["axes.linewidth"],
            clip_on=False,
            zorder=3,
        )
    )
    ax.grid(False)
    ax.xaxis.tick_top()
    ax.xaxis.set_minor_locator(NullLocator())
    ax.yaxis.set_minor_locator(NullLocator())
    ax.set_xticks(np.arange(n_cols) + 0.5)
    ax.set_yticks(np.arange(n_rows) + 0.5)
    ax.tick_params(length=0)


def _add_commodity_labels(fig: Figure, ax: Axes, fu_df: pd.DataFrame) -> None:
    """Bold commodity names left of the route labels, one per pair of rows.

    The secondary axis' tick pad is set from the widest route label, measured after a draw.

    Args:
        fig: The figure.
        ax: The parameter block, carrying the route labels.
        fu_df: Result of ``heatmap_routes``, in row order.
    """
    commodities = fu_df["commodity"].iloc[::2].tolist()
    sec = ax.secondary_yaxis("left")
    sec.set_yticks(np.arange(len(commodities)) * 2 + 1.0, commodities, fontweight="bold")
    sec.yaxis.set_minor_locator(NullLocator())
    sec.tick_params(length=0)
    sec.spines["left"].set_visible(False)

    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    width_px = max(t.get_window_extent(renderer).width for t in ax.get_yticklabels())
    pad_pt = width_px * 72 / fig.dpi + ax.yaxis.get_tick_padding() + ps.ROUTE_HEATMAP_COMMODITY_GAP_PT
    sec.tick_params(pad=pad_pt)


def _add_heatmap_colorbar(
    fig: Figure, axes: list[Axes], cmap: Colormap, norm: SymLogNorm, label: str
) -> None:
    """Horizontal colour bar below the map, ticks at 0 and every decade from the linear threshold.

    Both ends carry an arrow: the end colours stand for every change beyond the limit.

    Args:
        fig: The figure.
        axes: The heat-map axes the bar spans.
        cmap: Colour map.
        norm: Colour norm.
        label: Bar label.
    """
    mappable = plt.cm.ScalarMappable(norm=norm, cmap=cmap)
    cbar = fig.colorbar(mappable, ax=axes, location="bottom", shrink=0.6, aspect=40, pad=0.02, extend="both")
    decades = 10 ** np.arange(np.log10(norm.linthresh), np.floor(np.log10(norm.vmax)) + 1)
    cbar.ax.xaxis.set_major_locator(FixedLocator(np.concatenate([-decades[::-1], [0], decades])))
    cbar.ax.xaxis.set_minor_locator(NullLocator())
    cbar.ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:g}".replace("-", "−")))
    cbar.outline.set_linewidth(ps.STYLE_RC["axes.linewidth"])
    cbar.set_label(label)


def plot_route_parameter_heatmap(
    matrix: pd.DataFrame | None = None,
    fu_df: pd.DataFrame | None = None,
    out_path: Path | None = None,
    height_mm: float = ps.ROUTE_HEATMAP_HEIGHT_MM,
    impact_category: str = GWP_CATEGORY,
) -> Figure:
    """Heat map of the 2050 change per production route (rows) and parameter (columns).

    From left to right: the "Background change" column (background-only 2025 -> 2050), the block of
    single parameters (ore grade first; the change on top of the background change, relative to the
    2025 score) and the "all parameters" total change since 2025 (background and every parameter),
    each separated by a gap. A
    blank band sits between the column labels and the first row. Colours follow a symlog diverging
    scale centred on zero change (yellow: decrease, purple: increase) that is capped at
    +-``ps.ROUTE_HEATMAP_LIMIT_PCT``, and every cell carries its actual value. Saves a 600 dpi PNG
    (ES&T double-column).

    Args:
        matrix: Result of ``load_route_parameter_matrix``; read if omitted.
        fu_df: Result of ``heatmap_routes``, matching the rows of ``matrix``; resolved if omitted.
        out_path: Output PNG; defaults to ``cfg.heatmap_fig_path`` of the category.
        height_mm: Canvas height.
        impact_category: Category as in the ``impact_category`` column; names the file and the colour bar.

    Returns:
        The figure.
    """
    fu_df = heatmap_routes() if fu_df is None else fu_df
    if matrix is None:
        matrix = load_route_parameter_matrix(impact_category=impact_category, fu_df=fu_df)
    params = ps.PARAMETER_EFFECTS_ORDER
    bg_column = ps.ROUTE_HEATMAP_BG_COLUMN
    outer = ps.ROUTE_HEATMAP_OUTER_WIDTH
    cmap, norm = _heatmap_cmap(), _heatmap_norm()

    ps.apply_style()
    fig = plt.figure(figsize=(ps.mm_to_inch(ps.EST_DOUBLE_MM), ps.mm_to_inch(height_mm)))
    ax_bg, ax_params, ax_total = fig.subplots(
        1, 3, sharey=True, gridspec_kw={"width_ratios": [outer, len(params), outer]}
    )
    fig.get_layout_engine().set(wspace=ps.ROUTE_HEATMAP_TOTAL_GAP)

    _draw_heatmap_block(ax_bg, matrix[[bg_column]].to_numpy(), cmap, norm)
    _draw_heatmap_block(ax_params, matrix[params].to_numpy(), cmap, norm)
    _draw_heatmap_block(ax_total, matrix[[TOTAL_LEVER]].to_numpy(), cmap, norm)

    ax_bg.set_xticklabels([ps.ROUTE_HEATMAP_BG_LABEL], rotation=90, fontweight="bold")
    ax_params.set_xticklabels([ps.PARAMETER_EFFECTS_LABELS[p] for p in params], rotation=90)
    ax_total.set_xticklabels(["All parameters"], rotation=90, fontweight="bold")
    ax_bg.set_yticklabels(fu_df["label"].map(_one_line))
    ax_params.tick_params(labelleft=False)
    ax_total.tick_params(labelleft=False)

    short = ps.IMPACT_CATEGORY_PLOT_LABELS[impact_category]["short"]
    _add_heatmap_colorbar(fig, [ax_bg, ax_params, ax_total], cmap, norm, f"Change in {short} impacts (%)")
    _add_commodity_labels(fig, ax_bg, fu_df)

    out_path = out_path or cfg.heatmap_fig_path(ps.IMPACT_CATEGORY_ABBREV[impact_category])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path)
    return fig


def plot_route_parameter_heatmaps(
    impact_categories: list[str] | None = None,
    year: int = 2050,
    cases: list[str] | None = None,
    fu_df: pd.DataFrame | None = None,
) -> dict[str, Path]:
    """One route x parameter heat map per impact category and ambition case, all on the same colour scale.

    The scale is fixed at +-``ps.ROUTE_HEATMAP_LIMIT_PCT``, so a colour means the same change in
    each figure. Each case is saved in its own subfolder (see ``cfg.heatmap_fig_path``).

    Args:
        impact_categories: Categories as in the ``impact_category`` column; defaults to all of
            ``ps.IMPACT_CATEGORY_ABBREV``.
        year: Scenario year.
        cases: Ambition cases; defaults to all of ``ps.PARAMETER_EFFECTS_CASE_ORDER``.
        fu_df: Result of ``heatmap_routes``; resolved if omitted.

    Returns:
        The saved PNG path per figure, keyed "<abbrev>_<case>" (e.g. "CC_low").
    """
    categories = CATEGORY_KEYS if impact_categories is None else impact_categories
    cases = ps.PARAMETER_EFFECTS_CASE_ORDER if cases is None else cases
    fu_df = heatmap_routes() if fu_df is None else fu_df

    paths = {}
    for case in cases:
        for category in categories:
            abbrev = ps.IMPACT_CATEGORY_ABBREV[category]
            path = paths[f"{abbrev}_{case}"] = cfg.heatmap_fig_path(abbrev, case=case)
            matrix = load_route_parameter_matrix(year, case, category, fu_df=fu_df)
            fig = plot_route_parameter_heatmap(matrix, fu_df, path, impact_category=category)
            plt.close(fig)  # 600 dpi canvases are not kept alive
    return paths
