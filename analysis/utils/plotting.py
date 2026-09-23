"""Data helpers and plotting functions for the LCA result figures.

Used by ``analysis/05b_plot_route_contributions.ipynb``. Style, canvas sizes and contribution-group
colours live in ``utils/plot_style.py``; functional-unit selections in ``config.py``.

Route-level contribution timeseries (``plot_route_contribution_timeseries``): for every production
route in ``cfg.FUS_CONTRIBUTION`` (two per commodity), the "all parameters" (med) contribution
score 2025-2050 stacked by reference-product group, with the total score of the "ore grade" (med)
scenario (background + ore-grade change only) drawn as a dashed line.

Per-market contribution timeseries (``plot_all_contribution_timeseries``): the same panels, but
one figure per commodity market holding *every* production route of that market (six panels per
row), titled with the full activity name instead of a hand-written short label.

Parameter effects (``plot_parameter_effects``): one panel per parameter, the five impact
categories on the x-axis and the 2050 relative change vs. the background-only baseline on the
y-axis, one sina-jittered dot per affected production route and ambition case.
"""

# TODO: separate plotting functions into 1 script per plot type

from __future__ import annotations

import math
import re
import sys
import textwrap
import warnings
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle
from matplotlib.transforms import Bbox
from matplotlib.ticker import (AutoMinorLocator, FixedLocator, FuncFormatter, MultipleLocator,
                               NullLocator, ScalarFormatter)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as cfg
from utils import plot_style as ps
from utils.extract_market_activity_names import flatten_functional_units, load_market_activity_names
from utils.superstructure_lca import _build_fu_labels

GWP_CATEGORY = "GWP 100a, incl. H and bio CO2"
GWP_AXIS_LABEL = "GWP$_{100}$ (kg CO$_2$-eq per kg)"   # mathtext superscripts misplace with Arial metrics
PA_VARIANT = "med"                 # pathway-of-ambition variant shown (stack and line)
STACK_LEVER = "all parameters"     # stacked contributions
LINE_LEVER = "ore grade"           # dashed total-score line
LINE_LABEL = "net GWP \n(only bg + ore grade change)"
NET_LABEL = "net GWP \n(all parameters)"
LEGEND_STRIP_RATIO = 0.18          # height of the legend strip relative to the panel grid
EDGE_CLEARANCE_MM = 2.0            # minimum space between any text and the canvas edge
HEADER_GAP_PT = 2.0                # space between commodity header and route titles

# Geometry of the per-market figures (plot_all_contribution_timeseries): every commodity gets its
# own canvas, so the grid is a plain n_rows x ALL_N_COLS block whose height follows the row count.
ALL_N_COLS = 6                     # panels per row, as in the route figure (3 commodities x 2 routes)
ALL_TITLE_WRAP = 18                # characters per title line at ALL_TITLE_FONTSIZE in a ~25 mm panel
ALL_TITLE_MAX_LINES = 4            # longer activity names are cut here and get an ellipsis
ALL_TITLE_FONTSIZE = 6
ALL_ROW_HEIGHT_MM = 42             # panel + its (up to 4-line) title
ALL_SUPTITLE_MM = 6                # commodity header strip above the grid
ALL_LEGEND_STRIP_MM = 28           # legend strip below the grid


# --------------------------------------------------------------------------------------------
# Functional units and scenarios
# --------------------------------------------------------------------------------------------
def resolve_contribution_fus(fus: list[dict] | None = None, yml_path: Path | None = None) -> pd.DataFrame:
    """Check each FU against the market-activity yaml and return one row per FU with its CSV label.

    Every entry must name a top-level market that lists the exact (name, reference_product) pair.
    Columns: market, commodity, name, reference_product, label, route (0/1 within the commodity),
    csv_label.
    """
    fus = fus if fus is not None else cfg.FUS_CONTRIBUTION
    yml = load_market_activity_names(yml_path)
    # notebook 4 runs every (name, reference product) pair in the yaml, labelled like this
    csv_labels = _build_fu_labels(flatten_functional_units(yml))

    rows, errors = [], []
    for fu in fus:
        market = yml.get(fu["market"])
        pair = {"name": fu["name"], "reference_product": fu["reference_product"]}
        if market is None:
            errors.append(f"market {fu['market']!r} not in yaml")
        elif pair not in market["names"]:
            errors.append(f"({fu['name']!r}, {fu['reference_product']!r}) not listed under {fu['market']!r}")
        else:
            rows.append({**fu, "csv_label": csv_labels[(fu["name"], fu["reference_product"])]})
    if errors:
        raise ValueError("FUS_CONTRIBUTION entries not found in the yaml:\n  " + "\n  ".join(errors))

    df = pd.DataFrame(rows)
    df["commodity"] = df["market"].str.replace(" global market", "", regex=False)
    df["route"] = df.groupby("market").cumcount()
    if (df.groupby("market").size() != 2).any():
        raise ValueError("FUS_CONTRIBUTION must hold exactly two routes per market")
    return df


def resolve_contribution_fus_all(markets: list[str] | None = None,
                                 yml_path: Path | None = None) -> pd.DataFrame:
    """Every production route of the requested markets, one row per route, in yaml order.

    Same columns as ``resolve_contribution_fus`` (market, commodity, name, reference_product,
    label, route, csv_label), so both frames feed the same figure helpers. ``label`` is the full
    activity name -- unlike ``cfg.FUS_CONTRIBUTION`` these routes carry no hand-written short label.

    The "<commodity> global market" activity is left out of its own market: it is the weighted
    average of the routes listed below it, not a route (same rule as ``route_functional_units``).
    Only pairs that notebook 4 actually ran (``flatten_functional_units``) are kept. ``markets``
    defaults to every market in the yaml.
    """
    yml = load_market_activity_names(yml_path)
    markets = list(yml) if markets is None else list(markets)
    unknown = [m for m in markets if m not in yml]
    if unknown:
        raise ValueError(f"markets not found in the yaml: {unknown}")
    # notebook 4 runs every (name, reference product) pair in the yaml, labelled like this
    csv_labels = _build_fu_labels(flatten_functional_units(yml))

    rows = []
    for market in markets:
        info = yml[market]
        market_key = (market, info["reference_product"])
        for entry in info["names"]:
            key = (entry["name"], entry["reference_product"])
            if key == market_key or key not in csv_labels:
                continue
            rows.append({"market": market,
                         "commodity": market.replace(" global market", ""),
                         "name": entry["name"],
                         "reference_product": entry["reference_product"],
                         "label": entry["name"],
                         "csv_label": csv_labels[key]})
    df = pd.DataFrame(rows)
    df["route"] = df.groupby("market").cumcount()
    return df


def pa_scenarios(levers: list[str], variant: str = PA_VARIANT) -> dict[str, tuple[int, str]]:
    """Map "{lever} {year} ({variant})" foreground scenario names to (year, lever)."""
    return {
        f"{lever} {year} ({variant})": (year, lever)
        for year in sorted(cfg.FG_SCENARIOS_PA_BY_YEAR) for lever in levers
    }


def pa_background(year: int) -> str:
    return f"remind - SSP2-NDC - {year}"


# --------------------------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------------------------
def load_contributions(csv_labels: list[str], impact_category: str = GWP_CATEGORY,
                       levers: list[str] | None = None, variant: str = PA_VARIANT,
                       csv_path: Path | None = None, chunksize: int = 2_000_000,
                       on_missing: str = "raise") -> pd.DataFrame:
    """Read the contribution CSV in chunks, keeping only the requested FUs and impact category,
    for the "{lever} {year} ({variant})" scenarios on the SSP2-NDC background of the same year
    (default: the stacked lever and the line lever, both (med)).

    Adds ``year`` and ``lever`` columns. Functional units with no matching row abort the read
    (``on_missing="raise"``) or are warned about and dropped (``on_missing="warn"``, for bulk reads
    where one route missing from the results should not stop the rest).
    """
    if on_missing not in {"raise", "warn"}:
        raise ValueError(f'on_missing must be "raise" or "warn", not {on_missing!r}')
    csv_path = csv_path or cfg.RESULTS_CONTRIB_CSV
    scen = pa_scenarios(levers or [STACK_LEVER, LINE_LEVER], variant)
    years = sorted({y for y, _ in scen.values()})
    backgrounds = {pa_background(y): y for y in years}
    wanted = set(csv_labels)

    parts = []
    for chunk in pd.read_csv(csv_path, chunksize=chunksize):
        chunk = chunk[chunk["functional_unit"].isin(wanted)
                      & (chunk["impact_category"] == impact_category)
                      & chunk["scenario_bg"].isin(backgrounds)
                      & chunk["scenario_fg"].isin(scen)]
        if len(chunk):
            parts.append(chunk)
    df = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()

    missing = wanted - set(df.get("functional_unit", []))
    if missing:
        msg = f"no {impact_category!r} contribution rows in {csv_path.name} for: {sorted(missing)}"
        if on_missing == "raise":
            raise ValueError(msg)
        warnings.warn(f"{len(missing)} functional unit(s) dropped -- {msg}", stacklevel=2)

    df["year"] = df["scenario_bg"].map(backgrounds)
    df["lever"] = df["scenario_fg"].map(lambda s: scen[s][1])
    # PA scenarios are only defined on the background of their own year.
    df = df[df["scenario_fg"].map(lambda s: scen[s][0]) == df["year"]]
    return df.reset_index(drop=True)


_DIRECT_EMISSIONS_PATTERN = re.compile(r"(?:^|\b)(co|cu|au|pb|zn|ni|mn|li)(?=\b|[0-9])")


def classify_product(product_name: str, keywords=None) -> str:
    """Contribution group of a contributing activity's reference product (first keyword match
    wins; see plot_style.CONTRIBUTION_GROUP_KEYWORDS). Element symbols for "direct_emissions" are
    matched as whole words so e.g. "co" does not hit "coke" or "container".
    """
    keywords = keywords or ps.CONTRIBUTION_GROUP_KEYWORDS
    if product_name == "other":
        return "others"
    name = str(product_name).lower()
    for group, words in keywords:
        if group == "direct_emissions":
            if _DIRECT_EMISSIONS_PATTERN.search(name):
                return group
            if any(re.search(r"\b" + re.escape(w) + r"\b", name) for w in words if len(w) > 2):
                return group
            continue
        if any(w in name for w in words):
            return group
    return "others"


def contribution_tables(contrib: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (group scores of the stacked lever, totals per lever), both indexed by
    (functional_unit, year).

    Totals are the sum over all contribution rows (including the "other" remainder row), i.e. the
    total LCA score.
    """
    contrib = contrib.assign(group=contrib["reference_product"].map(classify_product))
    stack = contrib[contrib["lever"] == STACK_LEVER]
    groups = stack.pivot_table(index=["functional_unit", "year"], columns="group",
                               values="contribution_score", aggfunc="sum").fillna(0.0)
    totals = contrib.pivot_table(index=["functional_unit", "year"], columns="lever",
                                 values="contribution_score", aggfunc="sum")
    return groups, totals


# --------------------------------------------------------------------------------------------
# Plotting
# --------------------------------------------------------------------------------------------
def _diverging_stack(ax, years: np.ndarray, groups: pd.DataFrame) -> None:
    """Stack positive group values upward from zero and negative values downward from zero, so
    no layer overlaps another (a plain stackplot paints positive layers over negative ones)."""
    pos_base = np.zeros(len(years))
    neg_base = np.zeros(len(years))
    for g in ps.CONTRIBUTION_GROUP_ORDER:
        if g not in groups.columns:
            continue
        values = groups[g].to_numpy(dtype=float)
        style = {"facecolor": ps.CONTRIBUTION_GROUP_COLORS[g], "zorder": 2}
        if g in ps.CONTRIBUTION_GROUP_HATCHES:
            style.update(hatch=ps.CONTRIBUTION_GROUP_HATCHES[g], edgecolor=ps.HATCH_COLOR, linewidth=0)
        else:
            # Edge in the face colour closes antialiasing seams between adjacent layers.
            style.update(edgecolor=ps.CONTRIBUTION_GROUP_COLORS[g], linewidth=ps.MIN_LINE_PT)
        pos, neg = np.clip(values, 0, None), np.clip(values, None, 0)
        if pos.any():
            ax.fill_between(years, pos_base, pos_base + pos, **style)
            pos_base = pos_base + pos
        if neg.any():
            ax.fill_between(years, neg_base + neg, neg_base, **style)
            neg_base = neg_base + neg


def _legend_handles(groups_present: set[str], include_line_lever: bool = True) -> tuple[list, list]:
    """Legend grouped by family: one column per family with a bold header, plus a column for the
    total-score lines (no header; aligned with the first family members). Returns (handles, labels)
    ordered column-wise for ``ncol`` columns. ``include_line_lever`` drops the dashed ore-grade
    entry for figures in which no panel could draw that line."""
    blank = Patch(visible=False)
    columns = []
    for family, members in ps.CONTRIBUTION_FAMILIES:
        members = [m for m in members if m in groups_present]
        if not members:
            continue
        col = [(blank, family)]
        for m in members:
            col.append((Patch(facecolor=ps.CONTRIBUTION_GROUP_COLORS[m],
                              hatch=ps.CONTRIBUTION_GROUP_HATCHES.get(m),
                              edgecolor=ps.HATCH_COLOR if m in ps.CONTRIBUTION_GROUP_HATCHES
                              else ps.CONTRIBUTION_GROUP_COLORS[m],
                              linewidth=0 if m in ps.CONTRIBUTION_GROUP_HATCHES else ps.MIN_LINE_PT),
                        ps.CONTRIBUTION_GROUP_LABELS[m]))
        columns.append(col)
    line_column = [(blank, ""), (Line2D([], [], **ps.NET_LINE), NET_LABEL)]
    if include_line_lever:
        line_column.append((Line2D([], [], **ps.TOTAL_LINE), LINE_LABEL))
    columns.append(line_column)
    n_rows = max(len(c) for c in columns)
    handles, labels = [], []
    for col in columns:
        col = col + [(blank, "")] * (n_rows - len(col))
        handles += [h for h, _ in col]
        labels += [lab for _, lab in col]
    return handles, labels


def _wrap_label(text: str, width: int) -> str:
    """Wrap ``text`` to ``width`` characters, breaking on spaces and after slashes but never inside
    a word.

    ``textwrap.fill`` splits an over-long word mid-word ("Cu production in C / hina/Anhui"), which
    these activity names ("Cu ore mining in Sweden/Aitik", "China/Anhui/Jiangxi") hit often. A word
    longer than ``width`` is left overhanging instead; the longest one in the yaml is 20 characters.
    """
    pieces = []   # (piece, whether a space precedes it)
    for i, word in enumerate(text.split()):
        for j, part in enumerate(re.findall(r"[^/]*/|[^/]+", word)):
            pieces.append((part, i > 0 and j == 0))
    lines, line = [], ""
    for part, space in pieces:
        joined = f"{line} {part}" if line and space else line + part
        if line and len(joined) > width:
            lines.append(line)
            line = part
        else:
            line = joined
    if line:
        lines.append(line)
    return "\n".join(lines)


def _truncate_lines(text: str, max_lines: int, width: int) -> str:
    """Cut a wrapped title after ``max_lines`` lines, marking the cut with an ellipsis that still
    fits the line width."""
    lines = text.split("\n")
    if len(lines) <= max_lines:
        return text
    last = lines[max_lines - 1]
    if len(last) + 1 > width:
        last = last[:max(0, width - 1)].rstrip()
    return "\n".join(lines[:max_lines - 1] + [last + "\u2026"])


def _panel_titles(fu_df: pd.DataFrame, width: int = 20, max_lines: int | None = None,
                  extra_lines: int = 2) -> dict[str, str]:
    """Panel title per ``csv_label``: an explicit line break in the label is kept, otherwise the
    label is wrapped at ``width`` characters and, with ``max_lines``, cut there with an ellipsis.

    Two panels of one figure reading alike is worse than one extra title line, so a cut that leaves
    two titles identical (e.g. Heap Leaching vs Heap Agitation Leaching, which differ only past the
    cut) is retried with up to ``extra_lines`` more lines.

    All titles are padded to the same number of lines (non-breaking-space lines on top, so they are
    not trimmed) to keep the axes of a grid row aligned.
    """
    titles = {
        row["csv_label"]: row["label"] if "\n" in row["label"]
        else _wrap_label(row["label"], width)
        for _, row in fu_df.iterrows()
    }
    if max_lines is not None:
        for extra in range(extra_lines + 1):
            cut = {k: _truncate_lines(t, max_lines + extra, width) for k, t in titles.items()}
            if len(set(cut.values())) == len(cut):
                break
        titles = cut
    n_lines = max(t.count("\n") + 1 for t in titles.values())
    return {k: "\u00a0\n" * (n_lines - t.count("\n") - 1) + t for k, t in titles.items()}


def _draw_panel(ax, years: np.ndarray, g: pd.DataFrame, t: pd.DataFrame, title: str,
                show_x_labels: bool, title_fontsize: float = 7) -> bool:
    """Draw one contribution panel and return whether the dashed ore-grade line could be drawn.

    ``g`` and ``t`` are this functional unit's slices of the ``contribution_tables`` group and
    total frames, reindexed on ``years``. ``show_x_labels`` puts the first/last year labels under
    this panel (aligned inwards, so neither overhangs the panel edge).
    """
    _diverging_stack(ax, years, g)
    # net GWP of the stacked scenario: positive minus negative contributions
    ax.plot(years, t[STACK_LEVER], zorder=4, **ps.NET_LINE)
    drew_line = LINE_LEVER in t.columns and bool(t[LINE_LEVER].notna().any())
    if drew_line:
        ax.plot(years, t[LINE_LEVER], zorder=4, **ps.TOTAL_LINE)
    ax.axhline(0, zorder=3, **ps.ZERO_LINE)

    ax.set_title(title, fontsize=title_fontsize, pad=2, linespacing=1.1)
    ax.set_xlim(years[0], years[-1])
    ax.xaxis.set_major_locator(FixedLocator([years[0], years[-1]]))   # label first/last year only
    ax.xaxis.set_minor_locator(MultipleLocator(5))
    # Grid drawn over the (opaque) stacks as semi-transparent grey, so it stays visible on
    # coloured areas without changing their colours; vertical lines every 5 years.
    ax.set_axisbelow(False)
    ax.grid(True, axis="y", which="major", **ps.GRID_OVERLAY)
    ax.grid(True, axis="x", which="both", **ps.GRID_OVERLAY)
    ax.yaxis.set_minor_locator(AutoMinorLocator(2))
    fmt = ScalarFormatter(useMathText=True)
    fmt.set_powerlimits((-2, 5))   # no offset text up to 99,999 (gold)
    ax.yaxis.set_major_formatter(fmt)
    ax.yaxis.get_offset_text().set_fontsize(7)
    if not show_x_labels:
        ax.tick_params(axis="x", labelbottom=False)
    else:
        # first/last year label aligned inwards, so neither overhangs the panel edge
        first, last = ax.get_xticklabels()
        first.set_horizontalalignment("left")
        last.set_horizontalalignment("right")
    ymin, ymax = ax.get_ylim()
    ax.set_ylim(min(ymin, 0), ymax)
    if max(abs(ymin), abs(ymax)) >= 1e3:
        # thousands ("40k") keep wide tick labels from squeezing the panel (gold)
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v / 1e3:g}k" if v else "0"))
    return drew_line


def _add_contribution_legend(legend_fig, groups_present: set[str], strip_mm: float,
                             include_line_lever: bool = True):
    """Grouped contribution legend at the bottom of its strip, family headers in bold, leaving
    free space between it and the panel grid."""
    handles, labels = _legend_handles(groups_present, include_line_lever)
    legend = legend_fig.legend(handles, labels, loc="lower center",
                               bbox_to_anchor=(0.5, EDGE_CLEARANCE_MM / strip_mm),
                               ncol=len(ps.CONTRIBUTION_FAMILIES) + 1, handlelength=1.4,
                               handletextpad=0.4, columnspacing=1.0, borderaxespad=0)
    headers = {family for family, _ in ps.CONTRIBUTION_FAMILIES}
    for text in legend.get_texts():
        if text.get_text() in headers:
            text.set_fontweight("bold")
    return legend


def _equalise_panel_boxes(slots: list[list], row_axes: list[list]) -> None:
    """Identical plot areas across the grid (axes positions must already be frozen).

    Every panel slot (one column of the grid) gets the horizontal extent shared by its upper rows
    -- the bottom row's year labels are aligned inwards, so they need no extra room -- and every
    panel in a grid row the full common height of that row.
    """
    for axs in slots:
        boxes = [ax.get_position() for ax in axs]
        upper = boxes[:-1] if len(boxes) > 1 else boxes
        x0, x1 = max(b.x0 for b in upper), min(b.x1 for b in upper)
        for ax, b in zip(axs, boxes):
            ax.set_position([x0, b.y0, x1 - x0, b.height])
    for axs in row_axes:
        boxes = [ax.get_position() for ax in axs]
        y0, y1 = min(b.y0 for b in boxes), max(b.y1 for b in boxes)
        for ax, b in zip(axs, boxes):
            ax.set_position([b.x0, y0, b.width, y1 - y0])


def _keep_titles_inside(fig, right_slot: list, renderer) -> bool:
    """Panel titles are centred and may be wider than the panel; if one in the right-most slot
    would come closer than EDGE_CLEARANCE_MM to the canvas edge, shift that slot left (in all rows,
    width unchanged, so all rows stay identical). Returns whether anything moved."""
    px_per_mm = fig.dpi / 25.4
    overflow_px = max(ax.title.get_window_extent(renderer).x1 for ax in right_slot) \
        - (fig.bbox.width - EDGE_CLEARANCE_MM * px_per_mm)
    if overflow_px <= 0:
        return False
    shift = overflow_px / right_slot[0].figure.bbox.width   # axes position is in subfigure units
    for ax in right_slot:
        b = ax.get_position()
        ax.set_position([b.x0 - shift, b.y0, b.width, b.height])
    return True


def plot_route_contribution_timeseries(
    fus: list[dict] | None = None,
    commodity_grid: list[list[str]] | None = None,
    impact_category: str = GWP_CATEGORY,
    contrib: pd.DataFrame | None = None,
    height_mm: float = 160,
    out_path: Path | None = None,
):
    """Contribution timeseries per production route: two panels (routes) per commodity, commodities
    arranged as in ``commodity_grid``.

    Each panel stacks the "all parameters" PA(med) contribution score by reference-product group
    (positive groups above zero, negative below), 2025-2050, and overlays the total score of the
    "ore grade" PA(med) scenario (dashed): the background scenario plus only the ore-grade change.
    Years are shared by all panels; each panel has its own y-axis.

    ``contrib`` can be passed to skip re-reading the CSV (output of ``load_contributions``).
    Saves a 600 dpi PNG (ES&T double-column width) and returns the figure.
    """
    if impact_category != GWP_CATEGORY:
        raise ValueError(f"contribution grouping is only defined for {GWP_CATEGORY!r}, not {impact_category!r}")
    commodity_grid = commodity_grid or cfg.CONTRIBUTION_COMMODITY_GRID
    fu_df = resolve_contribution_fus(fus)
    if contrib is None:
        contrib = load_contributions(fu_df["csv_label"].tolist(), impact_category)
    groups, totals = contribution_tables(contrib)
    years = np.array(sorted(contrib["year"].unique()))

    ps.apply_style()
    fig = plt.figure(figsize=(ps.mm_to_inch(ps.EST_DOUBLE_MM), ps.mm_to_inch(height_mm)))
    grid_fig, legend_fig = fig.subfigures(2, 1, height_ratios=[1, LEGEND_STRIP_RATIO], hspace=0)
    n_rows, n_cols = len(commodity_grid), len(commodity_grid[0])
    cell_gs = grid_fig.add_gridspec(n_rows, n_cols, wspace=0.0, hspace=0.0)
    cell_figs = [[grid_fig.add_subfigure(cell_gs[r, c]) for c in range(n_cols)] for r in range(n_rows)]

    titles = _panel_titles(fu_df, width=20)

    x_ref = None
    commodity_headers = []   # (subfigure, header text, the two axes)
    for r, row in enumerate(commodity_grid):
        for c, market in enumerate(row):
            sub = cell_figs[r][c]
            routes = fu_df[fu_df["market"] == market].sort_values("route")
            header = sub.suptitle(routes["commodity"].iloc[0], fontsize=8, fontweight="bold")
            axes = sub.subplots(1, 2)
            commodity_headers.append((sub, header, axes))
            for ax, (_, fu) in zip(axes, routes.iterrows()):
                if x_ref is None:
                    x_ref = ax
                else:
                    ax.sharex(x_ref)
                label = fu["csv_label"]
                _draw_panel(ax, years,
                            groups.loc[label].reindex(years).fillna(0.0),
                            totals.loc[label].reindex(years),
                            titles[label], show_x_labels=r == n_rows - 1)

    grid_fig.supylabel(GWP_AXIS_LABEL, fontsize=8)

    groups_present = {g for g in groups.columns if (groups[g] != 0).any()}
    _add_contribution_legend(legend_fig, groups_present,
                             strip_mm=height_mm * LEGEND_STRIP_RATIO / (1 + LEGEND_STRIP_RATIO))

    # Equal plot-area heights in every grid row: the bottom row also carries the year tick labels, so
    # with equal row heights its axes come out shorter. Measure each row's decorations after a first
    # layout pass and set the row height ratios to (common axes height + decorations).
    fig.canvas.draw()
    row_axes = [[ax for _, _, axes in commodity_headers[r * n_cols:(r + 1) * n_cols] for ax in axes]
                for r in range(n_rows)]
    axes_h = [max(ax.get_window_extent().height for ax in axs) for axs in row_axes]
    row_h = [cell_figs[r][0].bbox.height for r in range(n_rows)]
    deco_h = [H - h for H, h in zip(row_h, axes_h)]
    common_h = (sum(row_h) - sum(deco_h)) / n_rows
    cell_gs.set_height_ratios([common_h + d for d in deco_h])

    # Constrained layout reserves space for each commodity header (subfigure suptitle) with a full
    # layout pad below it. Run the layout, freeze it, then move every header down to sit just
    # above its route titles, centred over the pair of panels.
    fig.canvas.draw()
    fig.set_layout_engine("none")

    # Each panel slot here is (commodity column, left/right route within that column).
    slots = [[commodity_headers[r * n_cols + c][2][p] for r in range(n_rows)]
             for c in range(n_cols) for p in range(2)]
    _equalise_panel_boxes(slots, row_axes)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()

    if _keep_titles_inside(fig, slots[-1], renderer):
        fig.canvas.draw()

    gap_px = HEADER_GAP_PT * fig.dpi / 72
    # same header height across a grid row (titles with sub/superscripts are slightly taller)
    row_titles_top = [max(ax.title.get_window_extent(renderer).y1 for ax in axs) for axs in row_axes]
    for i, (sub, header, axes) in enumerate(commodity_headers):
        pair = Bbox.union([ax.get_window_extent(renderer) for ax in axes])
        titles_top = row_titles_top[i // n_cols]
        x, y = sub.transSubfigure.inverted().transform((pair.x0 + pair.width / 2, titles_top + gap_px))
        header.set_position((x, y))
        header.set_verticalalignment("bottom")

    out_path = out_path or cfg.CONTRIBUTION_FIG_DIR / "route_contribution_timeseries_gwp.png"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path)
    return fig


def plot_all_contribution_timeseries(
    market: str,
    fu_df: pd.DataFrame | None = None,
    contrib: pd.DataFrame | None = None,
    impact_category: str = GWP_CATEGORY,
    n_cols: int = ALL_N_COLS,
    title_wrap: int = ALL_TITLE_WRAP,
    title_max_lines: int = ALL_TITLE_MAX_LINES,
    out_path: Path | None = None,
):
    """One figure for one commodity market: every production route of that market as its own panel.

    The panels are those of ``plot_route_contribution_timeseries`` -- the "all parameters" PA(med)
    contribution score 2025-2050 stacked by reference-product group, with the total score of the
    "ore grade" PA(med) scenario as a dashed line -- but arranged as a plain ``n_cols``-wide grid
    over *all* routes of ``market`` (the market activity itself excluded, it being their weighted
    average), titled with the full activity name and headed by the commodity. Years are shared,
    each panel has its own y-axis, and the canvas height follows the number of grid rows.

    ``fu_df`` (from ``resolve_contribution_fus_all``) and ``contrib`` (from ``load_contributions``)
    may cover several markets: they are filtered down to ``market`` here, so one read of the
    contribution CSV serves a whole loop over markets. Either one omitted is resolved/read for this
    market alone. Routes with no contribution rows are dropped.

    Saves a 600 dpi PNG (ES&T double-column width) and returns the figure.
    """
    if impact_category != GWP_CATEGORY:
        raise ValueError(f"contribution grouping is only defined for {GWP_CATEGORY!r}, not {impact_category!r}")
    if fu_df is None:
        fu_df = resolve_contribution_fus_all([market])
    fu_df = fu_df[fu_df["market"] == market].sort_values("route")
    if fu_df.empty:
        raise ValueError(f"no production routes found for {market!r}")
    if contrib is None:
        contrib = load_contributions(fu_df["csv_label"].tolist(), impact_category, on_missing="warn")
    contrib = contrib[contrib["functional_unit"].isin(set(fu_df["csv_label"]))]
    fu_df = fu_df[fu_df["csv_label"].isin(set(contrib["functional_unit"]))]
    if fu_df.empty:
        raise ValueError(f"no {impact_category!r} contribution rows for any route of {market!r}")
    groups, totals = contribution_tables(contrib)
    years = np.array(sorted(contrib["year"].unique()))

    n_panels = len(fu_df)
    n_rows = math.ceil(n_panels / n_cols)
    # Panel height is fixed, so panels are the same size in every commodity's figure; only the
    # canvas grows with the row count (clamped to the ES&T page height).
    strip_mm = ALL_LEGEND_STRIP_MM
    grid_mm = min(ALL_SUPTITLE_MM + n_rows * ALL_ROW_HEIGHT_MM, ps.EST_MAX_HEIGHT_MM - strip_mm)
    height_mm = grid_mm + strip_mm

    ps.apply_style()
    fig = plt.figure(figsize=(ps.mm_to_inch(ps.EST_DOUBLE_MM), ps.mm_to_inch(height_mm)))
    grid_fig, legend_fig = fig.subfigures(2, 1, height_ratios=[grid_mm, strip_mm], hspace=0)
    cell_gs = grid_fig.add_gridspec(n_rows, n_cols)
    axes = [[grid_fig.add_subplot(cell_gs[r, c]) for c in range(n_cols)] for r in range(n_rows)]

    titles = _panel_titles(fu_df, width=title_wrap, max_lines=title_max_lines)
    # The last grid row may be partly empty, so the year labels go under the bottom-most *used*
    # panel of each column rather than under the last row.
    used_rows = {c: [r for r in range(n_rows) if r * n_cols + c < n_panels] for c in range(n_cols)}

    x_ref, drew_line = None, False
    for i, (_, fu) in enumerate(fu_df.iterrows()):
        r, c = divmod(i, n_cols)
        ax = axes[r][c]
        if x_ref is None:
            x_ref = ax
        else:
            ax.sharex(x_ref)
        label = fu["csv_label"]
        drew_line |= _draw_panel(ax, years,
                                 groups.loc[label].reindex(years).fillna(0.0),
                                 totals.loc[label].reindex(years),
                                 titles[label],
                                 show_x_labels=r == used_rows[c][-1],
                                 title_fontsize=ALL_TITLE_FONTSIZE)
    for i in range(n_panels, n_rows * n_cols):   # unused trailing slots keep the grid regular
        r, c = divmod(i, n_cols)
        axes[r][c].set_axis_off()

    grid_fig.suptitle(fu_df["commodity"].iloc[0], fontsize=8, fontweight="bold")
    grid_fig.supylabel(GWP_AXIS_LABEL, fontsize=8)

    groups_present = {g for g in groups.columns if (groups[g] != 0).any()}
    _add_contribution_legend(legend_fig, groups_present, strip_mm=strip_mm,
                             include_line_lever=drew_line)

    # Equal plot-area heights in every grid row: a row carrying year tick labels would otherwise
    # come out shorter. Measure each row's decorations after a first layout pass and set the row
    # height ratios to (common axes height + decorations).
    fig.canvas.draw()
    row_axes = [[axes[r][c] for c in range(n_cols) if r * n_cols + c < n_panels] for r in range(n_rows)]
    row_h = grid_fig.bbox.height / n_rows
    deco_h = [row_h - max(ax.get_window_extent().height for ax in axs) for axs in row_axes]
    common_h = (row_h * n_rows - sum(deco_h)) / n_rows
    cell_gs.set_height_ratios([common_h + d for d in deco_h])

    fig.canvas.draw()
    fig.set_layout_engine("none")
    slots = [[axes[r][c] for r in used_rows[c]] for c in range(n_cols) if used_rows[c]]
    _equalise_panel_boxes(slots, row_axes)
    fig.canvas.draw()
    if _keep_titles_inside(fig, slots[-1], fig.canvas.get_renderer()):
        fig.canvas.draw()

    slug = re.sub(r"[^0-9A-Za-z]+", "_", fu_df["commodity"].iloc[0]).strip("_")
    out_path = out_path or cfg.MARKET_CONTRIBUTION_FIG_DIR / f"{slug}_contribution_timeseries_gwp.png"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path)
    return fig


# --------------------------------------------------------------------------------------------
# Parameter effects: 2050 relative change per parameter, impact category and ambition case
# --------------------------------------------------------------------------------------------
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
        for p in ps.PARAMETER_EFFECTS_ORDER for case in ps.PARAMETER_EFFECTS_CASE_ORDER
    }


def load_parameter_effects(year: int = 2050, csv_path: Path | None = None,
                           threshold_pct: float | None = None) -> pd.DataFrame:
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
    df = df[(df["scenario_bg"] == background) & df["functional_unit"].isin(routes)
            & df["impact_category"].isin(categories)]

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

    cols = ["functional_unit", "parameter", "case", "impact_category", "category_abbrev",
            "score", "baseline", "rel_change_pct", "direction", "affected"]
    return eff[cols].reset_index(drop=True)


def _affected_halfwidth(affected_frac: float,
                        max_halfwidth: float = ps.PARAMETER_EFFECTS_STRIP_MAX_HALFWIDTH) -> float:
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


def _sina_offsets(values: np.ndarray, rng: np.random.Generator, max_halfwidth: float,
                  linthresh: float | None = None) -> np.ndarray:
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


def _draw_context_dots(ax, values: np.ndarray, pos: float, color: str, max_halfwidth: float,
                       rng: np.random.Generator, vertical: bool = True) -> None:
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
    ax.scatter(*xy, s=ps.PARAMETER_EFFECTS_DOT_SIZE, c=color,
              alpha=ps.PARAMETER_EFFECTS_CONTEXT_DOT_ALPHA, linewidths=0, zorder=2)


def _case_medians(sub_cat: pd.DataFrame) -> dict[str, float]:
    """Median ``rel_change_pct`` per ambition case, over affected routes only
    (|change| >= ps.PARAMETER_EFFECTS_THRESHOLD_PCT) -- routes touched by less than that are
    mostly solver noise and would otherwise pull a rarely-affected case's median back to ~0."""
    affected = sub_cat[sub_cat["affected"]]
    return {case: affected.loc[affected["case"] == case, "rel_change_pct"].median()
           for case in ps.PARAMETER_EFFECTS_CASE_ORDER}


def _draw_range_bar(ax, low: float, high: float, med: float, pos: float, color: str,
                    width: float = ps.PARAMETER_EFFECTS_RANGE_BAR_WIDTH, vertical: bool = True) -> bool:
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
    span = ((pos - half, pos + half), (v0, v0)) if degenerate and vertical else \
           ((v0, v0), (pos - half, pos + half)) if degenerate else None
    if degenerate:
        ax.plot(*span, color=color, linewidth=2.2, solid_capstyle="butt", zorder=4)
    elif vertical:
        ax.add_patch(Rectangle((pos - half, v0), width, v1 - v0, facecolor=color,
                               alpha=ps.PARAMETER_EFFECTS_RANGE_BAR_ALPHA,
                               **ps.PARAMETER_EFFECTS_RANGE_BAR_EDGE))
    else:
        ax.add_patch(Rectangle((v0, pos - half), v1 - v0, width, facecolor=color,
                               alpha=ps.PARAMETER_EFFECTS_RANGE_BAR_ALPHA,
                               **ps.PARAMETER_EFFECTS_RANGE_BAR_EDGE))
    if pd.notna(med):
        tick = ([pos - half, pos + half], [med, med]) if vertical else ([med, med], [pos - half, pos + half])
        ax.plot(*tick, **ps.PARAMETER_EFFECTS_RANGE_TICK_STYLE)
    return True


def plot_parameter_effects(effects: pd.DataFrame | None = None, year: int = 2050,
                           out_path: Path | None = None, height_mm: float = 150) -> plt.Figure:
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
    n_cols, n_rows = 7, 2   # 14 params exactly
    rng = np.random.default_rng(0)   # fixed seed: sina jitter is reproducible across runs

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
            _draw_context_dots(ax, sub_cat["rel_change_pct"].to_numpy(), c_idx, color,
                              max_halfwidth, rng)
            low, med, high = _case_medians(sub_cat).values()
            _draw_range_bar(ax, low, high, med, c_idx, color)
        panel_extreme = sub_param["rel_change_pct"].abs().max()
        panel_y_lim = panel_extreme * 1.15 if pd.notna(panel_extreme) and \
            panel_extreme >= ps.PARAMETER_EFFECTS_THRESHOLD_PCT else 10.0
        ax.set_yscale("symlog", linthresh=ps.PARAMETER_EFFECTS_LINTHRESH)   # own axis: set per panel
        ax.set_ylim(-panel_y_lim, panel_y_lim)
        ax.axhline(0, **ps.PARAMETER_EFFECTS_ZERO_LINE)
        # wrapped to 2 lines: narrow panels leave no room for the longer parameter names on one
        # line, which otherwise overflows into the neighbouring panel's title
        title = textwrap.fill(ps.PARAMETER_EFFECTS_LABELS[param], 14,
                              break_on_hyphens=False, break_long_words=False)
        ax.set_title(title, fontsize=7, pad=6, linespacing=1.15)
        ax.set_xlim(-0.5, len(cat_keys) - 0.5)
        ax.set_xticks(range(len(cat_keys)))
        ax.xaxis.set_minor_locator(NullLocator())   # categorical x-axis: no minor ticks between them
        ax.set_xticklabels(cat_labels, rotation=90, ha="center", va="top", fontsize=7)
        ax.grid(False, axis="x")

    # x labels only on each column's bottom-most populated panel (every column is fully populated
    # in this 7x2 grid, so that is always the bottom row -- unlike the previous 5x3 layout, where
    # the reserved legend cell left some columns one row short).
    for i, ax in enumerate(axes_flat[:len(params)]):
        ax.tick_params(axis="x", labelbottom=(i // n_cols == n_rows - 1))

    fig.supylabel("Change of impact category results (%)", fontsize=8)

    def _dot(color, alpha=1.0):
        return Line2D([], [], marker="o", linestyle="", markersize=4, markerfacecolor=color,
                      markeredgewidth=0, alpha=alpha)

    # Legend strip: category colours (left, in the same order as the x-axis) and a compact "how to
    # read" demo of the range bar (right), both in one row so the strip stays as short as possible.
    legend_ax = legend_fig.subplots()
    legend_ax.axis("off")
    legend_ax.set_xlim(0, 1)
    legend_ax.set_ylim(0, 1)

    legend_ax.legend(
        [_dot(ps.PARAMETER_EFFECTS_CATEGORY_HUES[cat]) for cat in cat_labels], cat_labels,
        loc="center left", bbox_to_anchor=(0.0, 0.5), fontsize=8, ncol=len(cat_labels),
        title="Impact category", frameon=False, handlelength=1.0, columnspacing=0.8)

    # "How to read" demo, drawn with real artists rather than described in words: a neutral-grey
    # worked example of one category column, since a floating bar with a tick needs showing once
    # to read at a glance.
    demo_x, neutral = 0.52, "#6B6B6B"
    rng_demo = np.random.default_rng(1)
    demo_y = np.concatenate([rng_demo.normal(0.28, 0.05, 14), rng_demo.normal(0.72, 0.05, 14),
                             rng_demo.uniform(0.08, 0.92, 6)])
    jitter = _sina_offsets(demo_y, rng_demo, max_halfwidth=0.045, linthresh=1.0)
    legend_ax.scatter(demo_x + jitter, demo_y, s=ps.PARAMETER_EFFECTS_DOT_SIZE, c=neutral,
                      alpha=ps.PARAMETER_EFFECTS_CONTEXT_DOT_ALPHA, linewidths=0, zorder=2)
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
def plot_parameter_effects_tornado(effects: pd.DataFrame | None = None, year: int = 2050,
                                   out_path: Path | None = None) -> plt.Figure:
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
    rng = np.random.default_rng(0)   # fixed seed: sina jitter is reproducible across runs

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
    fig, ax = plt.subplots(figsize=(ps.mm_to_inch(ps.EST_DOUBLE_MM), ps.mm_to_inch(min(233, 45 + total_h * 11))),
                           layout="none")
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

    label_transform = ax.get_yaxis_transform()   # x in axes fraction, y in data -- for the row labels
    for param, y in zip(params, y_centers):
        ax.text(-0.02, y, ps.PARAMETER_EFFECTS_LABELS[param], transform=label_transform,
               ha="right", va="center", fontsize=7, clip_on=False)
        if not param_has_bar[param]:
            ax.text(0.02, y, f"no route affected by ≥{ps.PARAMETER_EFFECTS_THRESHOLD_PCT:g}%",
                   transform=label_transform, ha="left", va="center", fontsize=6,
                   style="italic", color="#666666", clip_on=False)

    handles = [Line2D([], [], marker="s", linestyle="", markersize=6,
                      markerfacecolor=ps.PARAMETER_EFFECTS_CATEGORY_HUES[c], markeredgewidth=0)
              for c in cat_labels]
    ax.legend(handles, cat_labels, loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=n_cat,
             fontsize=7, frameon=False, title="Impact category (colour)",
             handletextpad=0.4, columnspacing=1.0)
    # Figure-fraction, not axes-fraction: the legend above the axes already claims most of the
    # margin subplots_adjust reserved, so a caption placed via ax.transAxes risks landing above
    # the canvas edge and being clipped: fig.text is anchored to the whole canvas instead.
    fig.text(0.5, 0.975, "Bar: low- to high-ambition median (affected routes only)   —   "
            "Tick: med-ambition median", ha="center", va="top", fontsize=6, color="#666666")

    out_path = out_path or cfg.PARAMETER_EFFECTS_TORNADO_FIG
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path)
    return fig
