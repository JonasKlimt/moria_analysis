"""First-tier contribution timeseries 2025-2050, one set of figures per impact category.

Reads ``config.RESULTS_CONTRIB_PARQUET`` and draws, for the notebook 05b, one selected-routes figure
(``cfg.FUS_CONTRIBUTION``) and one all-routes figure per commodity market, stacked by contribution group.
Figures go to ``cfg.contribution_fig_dir(<abbreviation>)``; colours and labels come from ``plot_style``.
"""

from __future__ import annotations

import math
import re
import sys
import warnings
from pathlib import Path
from typing import Literal

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.figure import Figure, SubFigure
from matplotlib.gridspec import GridSpec
from matplotlib.legend import Legend
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.transforms import Bbox
from matplotlib.ticker import (
    AutoMinorLocator,
    FixedLocator,
    FuncFormatter,
    MultipleLocator,
    ScalarFormatter,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as cfg
from utils import plot_style as ps
from utils.plotting import (
    pa_background,
    resolve_contribution_fus,
    resolve_contribution_fus_all,
)

GWP_CATEGORY = cfg.METHODS[0][2]  # first impact category of the configured methods
PA_VARIANT = "med"  # pathway-of-ambition variant shown (stack and line)
STACK_LEVER = "all parameters"  # stacked contributions
LINE_LEVER = "ore grade"  # dashed total-score line
NET_LABEL = "net {short} (all parameters)"
LINE_LABEL = "net {short} (only bg + ore grade change)"
NEGATIVE_LABEL = "negative contribution (hatched)"
LEGEND_STRIP_MM = 36  # legend strip below the panel grid (both contribution figures)
LEGEND_TOP_GAP_MM = 6  # free space between the panels' year labels and the legend
LEGEND_ROW_GAP_MM = 2  # between the colour legend and the line legend under it
EDGE_CLEARANCE_MM = 2.0  # minimum space between any text and the canvas edge
HEADER_GAP_PT = 2.0  # space between commodity header and route titles

# Geometry of the per-market figures (plot_all_contribution_timeseries): every commodity gets its
# own canvas, so the grid is a plain n_rows x ALL_N_COLS block whose height follows the row count.
ALL_N_COLS = 6  # panels per row, as in the route figure (3 commodities x 2 routes)
ALL_TITLE_WRAP = 18  # characters per title line at ALL_TITLE_FONTSIZE in a ~25 mm panel
ALL_TITLE_MAX_LINES = 4  # longer activity names are cut here and get an ellipsis
ALL_TITLE_FONTSIZE = 6
ALL_ROW_HEIGHT_MM = 42  # panel + its (up to 4-line) title
ALL_SUPTITLE_MM = 6  # commodity header strip above the grid


# --------------------------------------------------------------------------------------------
# Scenarios, impact categories and output paths
# --------------------------------------------------------------------------------------------
def parameter_scenarios(levers: list[str], variant: str = PA_VARIANT) -> dict[str, tuple[int, str]]:
    """Map "{lever} {year} ({variant})" foreground scenario names to (year, lever).

    Args:
        levers: Lever names, e.g. "all parameters".
        variant: One of "low", "med", "high".

    Returns:
        (year, lever) per scenario name, for every pathway year.
    """
    return {
        f"{lever} {year} ({variant})": (year, lever)
        for year in sorted(cfg.FG_SCENARIOS_PA_BY_YEAR)
        for lever in levers
    }


def category_labels(impact_category: str) -> dict[str, str]:
    """Figure labels of one impact category (axis, short name, direct group family and name).

    Args:
        impact_category: Category as in the ``impact_category`` column of the results.

    Returns:
        The category's entry of ``ps.IMPACT_CATEGORY_PLOT_LABELS``.

    Raises:
        ValueError: If the category has no labels in ``plot_style``.
    """
    if impact_category not in ps.IMPACT_CATEGORY_PLOT_LABELS:
        raise ValueError(f"no plot labels for impact category {impact_category!r} in plot_style")
    return ps.IMPACT_CATEGORY_PLOT_LABELS[impact_category]


def route_figure_path(impact_category: str) -> Path:
    """Default path of the selected-routes figure of one impact category.

    Args:
        impact_category: Category as in the ``impact_category`` column of the results.

    Returns:
        ``<category folder>/route_contribution_timeseries_<abbrev>.png``.
    """
    abbrev = ps.IMPACT_CATEGORY_ABBREV[impact_category]
    return cfg.contribution_fig_dir(abbrev) / f"route_contribution_timeseries_{abbrev}.png"


def market_figure_path(commodity: str, impact_category: str) -> Path:
    """Default path of the all-routes figure of one commodity and impact category.

    Args:
        commodity: Commodity name, e.g. "Copper (Cu)".
        impact_category: Category as in the ``impact_category`` column of the results.

    Returns:
        ``<category folder>/all/<commodity slug>_contribution_timeseries_<abbrev>.png``.
    """
    abbrev = ps.IMPACT_CATEGORY_ABBREV[impact_category]
    slug = re.sub(r"[^0-9A-Za-z]+", "_", commodity).strip("_")
    return cfg.contribution_fig_dir(abbrev) / "all" / f"{slug}_contribution_timeseries_{abbrev}.png"


# --------------------------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------------------------
def load_contributions(
    csv_labels: list[str],
    impact_category: str = GWP_CATEGORY,
    levers: list[str] | None = None,
    variant: str = PA_VARIANT,
    path: Path | None = None,
    on_missing: Literal["raise", "warn"] = "raise",
) -> pd.DataFrame:
    """Read the contributions Parquet file for the "{lever} {year} ({variant})" scenarios.

    Only the requested FUs and impact category are read, on the SSP2-NDC background of the same year;
    the filters are pushed down to the Parquet reader. Adds ``year`` and ``lever`` columns.

    Args:
        csv_labels: ``csv_label`` of the functional units to keep.
        impact_category: Category as in the ``impact_category`` column.
        levers: Levers to keep; defaults to the stacked and the line lever.
        variant: One of "low", "med", "high".
        path: The Parquet file; defaults to ``cfg.RESULTS_CONTRIB_PARQUET``.
        on_missing: "raise" aborts if a functional unit has no rows; "warn" warns and drops it (for
            bulk reads where one missing route should not stop the rest).

    Returns:
        The contribution rows.

    Raises:
        ValueError: If ``on_missing`` is "raise" and a functional unit has no rows.
    """
    path = path or cfg.RESULTS_CONTRIB_PARQUET
    scen = parameter_scenarios(levers or [STACK_LEVER, LINE_LEVER], variant)
    years = sorted({y for y, _ in scen.values()})
    backgrounds = {pa_background(y): y for y in years}
    wanted = set(csv_labels)

    df = pd.read_parquet(
        path,
        filters=[
            ("functional_unit", "in", sorted(wanted)),
            ("impact_category", "==", impact_category),
            ("scenario_bg", "in", sorted(backgrounds)),
            ("scenario_fg", "in", sorted(scen)),
        ],
    )
    # categoricals keep every category of the file; plain strings are easier to work with here
    df = df.astype({c: str for c in df.columns if isinstance(df[c].dtype, pd.CategoricalDtype)})

    missing = wanted - set(df["functional_unit"])
    if missing:
        msg = f"no {impact_category!r} contribution rows in {path.name} for: {sorted(missing)}"
        if on_missing == "raise":
            raise ValueError(msg)
        warnings.warn(f"{len(missing)} functional unit(s) dropped -- {msg}", stacklevel=2)

    df["year"] = df["scenario_bg"].map(backgrounds)
    df["lever"] = df["scenario_fg"].map({name: lever for name, (_, lever) in scen.items()})
    # PA scenarios are only defined on the background of their own year.
    scenario_year = df["scenario_fg"].map({name: year for name, (year, _) in scen.items()})
    df = df[scenario_year == df["year"]]
    return df.reset_index(drop=True)


def classify_contribution(
    exchange_type: str,
    reference_product: str,
    keywords: list[tuple[str, list[str]]] | None = None,
) -> str:
    """Contribution group (the name shown in the legend) of one first-tier contribution row.

    Direct biosphere flows are ``ps.DIRECT_EMISSIONS_GROUP`` and the below-cutoff remainder rows
    ``ps.OTHER_GROUP``. Technosphere inputs are matched by substring against their lower-cased
    reference product, first match in ``ps.CONTRIBUTION_KEYWORDS`` order wins, else ``ps.OTHER_GROUP``.

    Args:
        exchange_type: "technosphere", "biosphere" or "other".
        reference_product: Reference product of the input.
        keywords: (group, substrings) rules; defaults to ``ps.CONTRIBUTION_KEYWORDS``.

    Returns:
        The group name.
    """
    if exchange_type == "biosphere":
        return ps.DIRECT_EMISSIONS_GROUP
    if exchange_type == "other":
        return ps.OTHER_GROUP
    name = str(reference_product).lower()
    for group, words in keywords or ps.CONTRIBUTION_KEYWORDS:
        if any(w in name for w in words):
            return group
    return ps.OTHER_GROUP


def assign_groups(contrib: pd.DataFrame) -> pd.Series:
    """Contribution group of every row, classified once per distinct (exchange_type, reference_product).

    Args:
        contrib: Frame from ``load_contributions``.

    Returns:
        The group per row, with the index of ``contrib``.
    """
    pairs = contrib[["exchange_type", "reference_product"]].astype(str)
    index = pd.MultiIndex.from_frame(pairs)
    lookup = {pair: classify_contribution(*pair) for pair in index.unique()}
    return pd.Series(index.map(lookup), index=contrib.index)


def contribution_tables(
    contrib: pd.DataFrame, consumer: str | None = None
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Group scores of the stacked lever and totals per lever, both indexed by (functional_unit, year).

    Rows of all consuming box activities are summed (the combined first tier); totals include the
    "other" remainder rows, so they are the total LCA score without a consumer filter.

    Args:
        contrib: Frame from ``load_contributions``.
        consumer: Restrict both tables to the exchanges entering this one box activity.

    Returns:
        The group table and the totals table.
    """
    if consumer is not None:
        contrib = contrib[contrib["consumer"] == consumer]
    contrib = contrib.assign(group=assign_groups(contrib))
    stack = contrib[contrib["lever"] == STACK_LEVER]
    groups = stack.pivot_table(
        index=["functional_unit", "year"],
        columns="group",
        values="contribution_score",
        aggfunc="sum",
    ).fillna(0.0)
    totals = contrib.pivot_table(
        index=["functional_unit", "year"],
        columns="lever",
        values="contribution_score",
        aggfunc="sum",
    )
    return groups, totals


def group_shares(groups: pd.DataFrame) -> pd.Series:
    """Mean share of each contribution group in a route's absolute contributions.

    Per functional unit, the absolute group scores are summed over the years and divided by
    their total; the result is averaged over functional units, so every route weighs the same.

    Args:
        groups: Group table of ``contribution_tables``, indexed by (functional_unit, year).

    Returns:
        Share (0-1) per contribution group.
    """
    per_fu = groups.abs().groupby(level="functional_unit").sum()
    per_fu = per_fu.div(per_fu.sum(axis=1), axis=0)
    return per_fu.mean().sort_values(ascending=False)


# --------------------------------------------------------------------------------------------
# Plotting
# --------------------------------------------------------------------------------------------
def _diverging_stack(ax: Axes, years: np.ndarray, groups: pd.DataFrame) -> None:
    """Stack positive group values upward from zero and negative ones downward.

    A plain stackplot paints positive layers over negative ones. Negative parts get a white hatch
    (``ps.NEGATIVE_HATCH``) on top of their colour.

    Args:
        ax: Axes to draw on.
        years: x values.
        groups: Group score per year, one column per group.
    """
    pos_base = np.zeros(len(years))
    neg_base = np.zeros(len(years))
    for g in ps.CONTRIBUTION_GROUP_ORDER:
        if g not in groups.columns:
            continue
        values = groups[g].to_numpy(dtype=float)
        # Edge in the face colour closes antialiasing seams between adjacent layers.
        style = {
            "facecolor": ps.CONTRIBUTION_GROUP_COLORS[g],
            "zorder": 2,
            "edgecolor": ps.CONTRIBUTION_GROUP_COLORS[g],
            "linewidth": ps.MIN_LINE_PT,
        }
        pos, neg = np.clip(values, 0, None), np.clip(values, None, 0)
        if pos.any():
            ax.fill_between(years, pos_base, pos_base + pos, **style)
            pos_base = pos_base + pos
        if neg.any():
            ax.fill_between(years, neg_base + neg, neg_base, **style)
            # hatch-only overlay: the fill below keeps its seam-closing edge in the face colour
            ax.fill_between(
                years,
                neg_base + neg,
                neg_base,
                facecolor="none",
                linewidth=0,
                hatch=ps.NEGATIVE_HATCH,
                edgecolor=ps.HATCH_COLOR,
                zorder=2,
            )
            neg_base = neg_base + neg


def _legend_handles(
    groups_present: set[str], rename: dict[str, str] | None = None
) -> tuple[list[Patch], list[str], list[int], int]:
    """Colour legend grouped by family: one column per family with a bold header.

    Members follow ``ps.CONTRIBUTION_FAMILIES`` order (= stacking order).

    Args:
        groups_present: Groups that appear in the figure.
        rename: Family or group name to the text shown (colours stay those of the group).

    Returns:
        Handles and labels ordered column-wise, the indices of the headers (a family and a member may
        share a name, so the caller bolds them by position) and the number of columns.
    """
    rename = rename or {}
    blank = Patch(visible=False)
    columns = []
    for family, members in ps.CONTRIBUTION_FAMILIES:
        members = [m for m in members if m in groups_present]
        if not members:
            continue
        col = [(blank, rename.get(family, family))]
        for m in members:
            colour = ps.CONTRIBUTION_GROUP_COLORS[m]
            col.append(
                (
                    Patch(facecolor=colour, edgecolor=colour, linewidth=ps.MIN_LINE_PT),
                    rename.get(m, m),
                )
            )
        columns.append(col)
    n_rows = max(len(c) for c in columns)
    handles, labels, headers = [], [], []
    for col in columns:
        headers.append(len(labels))
        col = col + [(blank, "")] * (n_rows - len(col))
        handles += [h for h, _ in col]
        labels += [lab for _, lab in col]
    return handles, labels, headers, len(columns)


def _wrap_label(text: str, width: int) -> str:
    """Wrap text to ``width`` characters, breaking on spaces and after slashes but never inside a word.

    ``textwrap.fill`` splits over-long words mid-word, which activity names such as "China/Anhui/Jiangxi"
    often hit; a word longer than ``width`` is left overhanging instead.

    Args:
        text: Text to wrap.
        width: Maximum line length in characters.

    Returns:
        The text with newlines.
    """
    pieces = []  # (piece, whether a space precedes it)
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
    """Cut a wrapped title after ``max_lines`` lines, marking the cut with an ellipsis.

    Args:
        text: Wrapped title.
        max_lines: Maximum number of lines.
        width: Line width the ellipsis must still fit in.

    Returns:
        The title, unchanged if it is short enough.
    """
    lines = text.split("\n")
    if len(lines) <= max_lines:
        return text
    last = lines[max_lines - 1]
    if len(last) + 1 > width:
        last = last[: max(0, width - 1)].rstrip()
    return "\n".join(lines[: max_lines - 1] + [last + "…"])


def _panel_titles(
    fu_df: pd.DataFrame,
    width: int = 20,
    max_lines: int | None = None,
    extra_lines: int = 2,
) -> dict[str, str]:
    """Panel title per ``csv_label``, wrapped at ``width`` characters.

    An explicit line break in the label is kept. With ``max_lines`` titles are cut with an ellipsis;
    a cut that leaves two titles identical is retried with up to ``extra_lines`` more lines. All titles
    are padded to the same number of lines to keep the axes of a grid row aligned.

    Args:
        fu_df: Frame with ``csv_label`` and ``label`` columns.
        width: Characters per title line.
        max_lines: Maximum number of lines, or None for no cut.
        extra_lines: Extra lines allowed to keep titles distinct.

    Returns:
        Title per ``csv_label``.
    """
    titles = {
        row["csv_label"]: (row["label"] if "\n" in row["label"] else _wrap_label(row["label"], width))
        for _, row in fu_df.iterrows()
    }
    if max_lines is not None:
        for extra in range(extra_lines + 1):
            cut = {k: _truncate_lines(t, max_lines + extra, width) for k, t in titles.items()}
            if len(set(cut.values())) == len(cut):
                break
        titles = cut
    n_lines = max(t.count("\n") + 1 for t in titles.values())
    return {k: " \n" * (n_lines - t.count("\n") - 1) + t for k, t in titles.items()}


def _thousands_formatter(ymax_abs: float) -> FuncFormatter | None:
    """Tick formatter that shortens large values ("40k", "12M"), or None below 1,000.

    Args:
        ymax_abs: Largest absolute y-limit of the panel.

    Returns:
        A formatter dividing by 1e6 ("M") or 1e3 ("k"), or None if no shortening is needed.
    """
    for factor, suffix in ((1e6, "M"), (1e3, "k")):
        if ymax_abs >= factor:
            return FuncFormatter(lambda v, _: f"{v / factor:g}{suffix}" if v else "0")
    return None


def _draw_panel(
    ax: Axes,
    years: np.ndarray,
    groups: pd.DataFrame,
    totals: pd.DataFrame,
    title: str,
    show_x_labels: bool,
    title_fontsize: float = 7,
) -> bool:
    """Draw one contribution panel.

    Args:
        ax: Axes to draw on.
        years: x values.
        groups: This functional unit's slice of the ``contribution_tables`` group table.
        totals: This functional unit's slice of the totals table.
        title: Panel title.
        show_x_labels: Put the first/last year labels under this panel (aligned inwards).
        title_fontsize: Font size of the title.

    Returns:
        Whether the dashed ore-grade line could be drawn.
    """
    _diverging_stack(ax, years, groups)
    # net score of the stacked scenario: positive minus negative contributions
    ax.plot(years, totals[STACK_LEVER], zorder=4, **ps.NET_LINE)
    drew_line = LINE_LEVER in totals.columns and bool(totals[LINE_LEVER].notna().any())
    if drew_line:
        ax.plot(years, totals[LINE_LEVER], zorder=4, **ps.TOTAL_LINE)
    ax.axhline(0, zorder=3, **ps.ZERO_LINE)

    ax.set_title(title, fontsize=title_fontsize, pad=2, linespacing=1.1)
    ax.set_xlim(years[0], years[-1])
    ax.xaxis.set_major_locator(FixedLocator([years[0], years[-1]]))  # label first/last year only
    ax.xaxis.set_minor_locator(MultipleLocator(5))
    # Grid drawn over the (opaque) stacks as semi-transparent grey, so it stays visible on
    # coloured areas without changing their colours; vertical lines every 5 years.
    ax.set_axisbelow(False)
    ax.grid(True, axis="y", which="major", **ps.GRID_OVERLAY)
    ax.grid(True, axis="x", which="both", **ps.GRID_OVERLAY)
    ax.yaxis.set_minor_locator(AutoMinorLocator(2))
    fmt = ScalarFormatter(useMathText=True)
    fmt.set_powerlimits((-2, 5))  # no offset text up to 99,999 (gold)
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
    # "40k" / "12M" keep wide tick labels from squeezing the panel (gold, land use)
    short = _thousands_formatter(max(abs(ymin), abs(ymax)))
    if short is not None:
        ax.yaxis.set_major_formatter(short)
    return drew_line


def _add_contribution_legend(
    legend_fig: SubFigure,
    groups_present: set[str],
    strip_mm: float,
    labels: dict[str, str],
    include_line_lever: bool = True,
) -> Legend:
    """Contribution legend in its strip below the panel grid.

    The grouped colour legend starts ``LEGEND_TOP_GAP_MM`` below the top of the strip; the total-score
    lines and the explanation of the hatch on negative areas follow in one row under it.

    Args:
        legend_fig: Subfigure of the legend strip.
        groups_present: Groups that appear in the figure.
        strip_mm: Height of the strip.
        labels: ``category_labels`` of the impact category.
        include_line_lever: Include the dashed ore-grade entry (False if no panel drew that line).

    Returns:
        The colour legend.
    """
    direct_family = next(fam for name, fam, _ in ps.CONTRIBUTION_GROUPS if name == ps.DIRECT_EMISSIONS_GROUP)
    rename = {
        direct_family: labels["direct_family"],
        ps.DIRECT_EMISSIONS_GROUP: labels["direct_group"],
    }
    handles, legend_labels, headers, ncol = _legend_handles(groups_present, rename)
    style = {
        "handlelength": 1.4,
        "handletextpad": 0.4,
        "columnspacing": 1.8,
        "borderaxespad": 0,
    }
    legend = legend_fig.legend(
        handles,
        legend_labels,
        loc="upper center",
        bbox_to_anchor=(0.5, 1 - LEGEND_TOP_GAP_MM / strip_mm),
        ncol=ncol,
        **style,
    )
    texts = legend.get_texts()
    for i in headers:
        texts[i].set_fontweight("bold")

    lines = [(Line2D([], [], **ps.NET_LINE), NET_LABEL.format(short=labels["short"]))]
    if include_line_lever:
        lines.append((Line2D([], [], **ps.TOTAL_LINE), LINE_LABEL.format(short=labels["short"])))
    lines.append(
        (
            Patch(
                facecolor=ps.NEGATIVE_LEGEND_FACE,
                hatch=ps.NEGATIVE_HATCH,
                edgecolor=ps.HATCH_COLOR,
                linewidth=0,
            ),
            NEGATIVE_LABEL,
        )
    )
    renderer = legend_fig.figure.canvas.get_renderer()
    px_per_mm = legend_fig.figure.dpi / 25.4
    top_mm = LEGEND_TOP_GAP_MM + legend.get_window_extent(renderer).height / px_per_mm + LEGEND_ROW_GAP_MM
    line_legend = legend_fig.legend(
        [h for h, _ in lines],
        [lab for _, lab in lines],
        loc="upper center",
        bbox_to_anchor=(0.5, 1 - top_mm / strip_mm),
        ncol=len(lines),
        **{**style, "columnspacing": 2.5},
    )
    needed_mm = top_mm + line_legend.get_window_extent(renderer).height / px_per_mm + EDGE_CLEARANCE_MM
    if needed_mm > strip_mm:
        warnings.warn(
            f"legend needs {needed_mm:.1f} mm but the strip is {strip_mm:.1f} mm -- raise LEGEND_STRIP_MM",
            stacklevel=2,
        )
    return legend


def _equalise_panel_boxes(slots: list[list[Axes]], row_axes: list[list[Axes]]) -> None:
    """Give every panel of the grid an identical plot area (axes positions must already be frozen).

    Each slot (one column of the grid) gets the horizontal extent shared by its upper rows, as the
    bottom row's year labels are aligned inwards; each grid row gets its full common height.

    Args:
        slots: Axes per grid column.
        row_axes: Axes per grid row.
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


def _keep_titles_inside(fig: Figure, right_slot: list[Axes], renderer) -> bool:
    """Shift the right-most slot left if a centred title comes closer than EDGE_CLEARANCE_MM to the edge.

    All rows move together and keep their width, so they stay identical.

    Args:
        fig: The figure.
        right_slot: Axes of the right-most grid column.
        renderer: Renderer of the figure canvas.

    Returns:
        Whether anything moved.
    """
    px_per_mm = fig.dpi / 25.4
    overflow_px = max(ax.title.get_window_extent(renderer).x1 for ax in right_slot) - (
        fig.bbox.width - EDGE_CLEARANCE_MM * px_per_mm
    )
    if overflow_px <= 0:
        return False
    shift = overflow_px / right_slot[0].figure.bbox.width  # axes position is in subfigure units
    for ax in right_slot:
        b = ax.get_position()
        ax.set_position([b.x0 - shift, b.y0, b.width, b.height])
    return True


def _equalise_row_heights(cell_gs: GridSpec, row_axes: list[list[Axes]], row_h: list[float]) -> None:
    """Give every grid row the same plot-area height.

    Rows with year tick labels would otherwise come out shorter. The decorations of each row are
    measured after a first layout pass and the height ratios set to (common axes height + decorations).

    Args:
        cell_gs: Grid of the panels.
        row_axes: Axes per grid row.
        row_h: Current height of each grid row in pixels.
    """
    axes_h = [max(ax.get_window_extent().height for ax in axs) for axs in row_axes]
    deco_h = [height - axes for height, axes in zip(row_h, axes_h)]
    common_h = (sum(row_h) - sum(deco_h)) / len(row_h)
    cell_gs.set_height_ratios([common_h + d for d in deco_h])


def _freeze_layout(fig: Figure, slots: list[list[Axes]], row_axes: list[list[Axes]]) -> None:
    """Run the layout once, freeze it and make all panel boxes identical.

    Args:
        fig: The figure.
        slots: Axes per grid column.
        row_axes: Axes per grid row.
    """
    fig.canvas.draw()
    fig.set_layout_engine("none")
    _equalise_panel_boxes(slots, row_axes)
    fig.canvas.draw()
    if _keep_titles_inside(fig, slots[-1], fig.canvas.get_renderer()):
        fig.canvas.draw()


def plot_route_contribution_timeseries(
    fus: list[dict] | None = None,
    commodity_grid: list[list[str]] | None = None,
    impact_category: str = GWP_CATEGORY,
    contrib: pd.DataFrame | None = None,
    height_mm: float = 175,
    out_path: Path | None = None,
    fu_df: pd.DataFrame | None = None,
) -> Figure:
    """Contribution timeseries per production route: two panels per commodity, laid out as the grid.

    Each panel stacks the "all parameters" PA(med) contribution score of ``impact_category`` by
    first-tier group (positive above zero, negative below), 2025-2050, and overlays the total score
    of the "ore grade" PA(med) scenario (dashed). Years are shared; each panel has its own y-axis.
    Saves a 600 dpi PNG (ES&T double-column width).

    Args:
        fus: Route entries; defaults to ``cfg.FUS_CONTRIBUTION``.
        commodity_grid: Markets per grid cell; defaults to ``cfg.CONTRIBUTION_COMMODITY_GRID``.
        impact_category: Category as in the ``impact_category`` column.
        contrib: Result of ``load_contributions`` (may hold more FUs); read if omitted.
        height_mm: Canvas height.
        out_path: Output PNG; defaults to ``route_figure_path``.
        fu_df: Result of ``resolve_contribution_fus``; resolved from ``fus`` if omitted.

    Returns:
        The figure.
    """
    labels = category_labels(impact_category)
    commodity_grid = commodity_grid or cfg.CONTRIBUTION_COMMODITY_GRID
    fu_df = resolve_contribution_fus(fus) if fu_df is None else fu_df
    if contrib is None:
        contrib = load_contributions(fu_df["csv_label"].tolist(), impact_category)
    contrib = contrib[contrib["functional_unit"].isin(set(fu_df["csv_label"]))]
    groups, totals = contribution_tables(contrib)
    years = np.array(sorted(contrib["year"].unique()))

    ps.apply_style()
    fig = plt.figure(figsize=(ps.mm_to_inch(ps.EST_DOUBLE_MM), ps.mm_to_inch(height_mm)))
    grid_fig, legend_fig = fig.subfigures(
        2, 1, height_ratios=[height_mm - LEGEND_STRIP_MM, LEGEND_STRIP_MM], hspace=0
    )
    n_rows, n_cols = len(commodity_grid), len(commodity_grid[0])
    cell_gs = grid_fig.add_gridspec(n_rows, n_cols, wspace=0.0, hspace=0.0)
    cell_figs = [[grid_fig.add_subfigure(cell_gs[r, c]) for c in range(n_cols)] for r in range(n_rows)]

    titles = _panel_titles(fu_df, width=20)

    x_ref = None
    commodity_headers = []  # (subfigure, header text, the two axes)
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
                _draw_panel(
                    ax,
                    years,
                    groups.loc[label].reindex(years).fillna(0.0),
                    totals.loc[label].reindex(years),
                    titles[label],
                    show_x_labels=r == n_rows - 1,
                )

    grid_fig.supylabel(labels["axis"], fontsize=8)

    groups_present = {g for g in groups.columns if (groups[g] != 0).any()}
    _add_contribution_legend(legend_fig, groups_present, strip_mm=LEGEND_STRIP_MM, labels=labels)

    fig.canvas.draw()
    row_axes = [
        [ax for _, _, axes in commodity_headers[r * n_cols : (r + 1) * n_cols] for ax in axes]
        for r in range(n_rows)
    ]
    _equalise_row_heights(cell_gs, row_axes, [cell_figs[r][0].bbox.height for r in range(n_rows)])

    # Each panel slot here is (commodity column, left/right route within that column).
    slots = [
        [commodity_headers[r * n_cols + c][2][p] for r in range(n_rows)]
        for c in range(n_cols)
        for p in range(2)
    ]
    # Constrained layout reserves a full pad below each commodity header (subfigure suptitle); freeze
    # the layout, then move every header down to sit just above its route titles.
    _freeze_layout(fig, slots, row_axes)
    renderer = fig.canvas.get_renderer()

    gap_px = HEADER_GAP_PT * fig.dpi / 72
    # same header height across a grid row (titles with sub/superscripts are slightly taller)
    row_titles_top = [max(ax.title.get_window_extent(renderer).y1 for ax in axs) for axs in row_axes]
    for i, (sub, header, axes) in enumerate(commodity_headers):
        pair = Bbox.union([ax.get_window_extent(renderer) for ax in axes])
        titles_top = row_titles_top[i // n_cols]
        x, y = sub.transSubfigure.inverted().transform((pair.x0 + pair.width / 2, titles_top + gap_px))
        header.set_position((x, y))
        header.set_verticalalignment("bottom")

    out_path = out_path or route_figure_path(impact_category)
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
) -> Figure:
    """One figure for one commodity market: every production route as its own panel.

    The panels are those of ``plot_route_contribution_timeseries``, in a plain ``n_cols``-wide grid
    over all routes of ``market`` (not the market activity itself), titled with the full activity name
    and headed by the commodity. The canvas height follows the number of grid rows. Saves a 600 dpi
    PNG (ES&T double-column width).

    Args:
        market: Market, e.g. "Copper (Cu) global market".
        fu_df: Result of ``resolve_contribution_fus_all``, may cover several markets; resolved for
            this market if omitted.
        contrib: Result of ``load_contributions``, may cover several markets, so one read serves a
            loop over markets; read for this market if omitted.
        impact_category: Category as in the ``impact_category`` column.
        n_cols: Panels per row.
        title_wrap: Characters per title line.
        title_max_lines: Longest title in lines.
        out_path: Output PNG; defaults to ``market_figure_path``.

    Returns:
        The figure. Routes with no contribution rows are dropped.

    Raises:
        ValueError: If the market has no routes or no contribution rows.
    """
    labels = category_labels(impact_category)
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
    strip_mm = LEGEND_STRIP_MM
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
        drew_line |= _draw_panel(
            ax,
            years,
            groups.loc[label].reindex(years).fillna(0.0),
            totals.loc[label].reindex(years),
            titles[label],
            show_x_labels=r == used_rows[c][-1],
            title_fontsize=ALL_TITLE_FONTSIZE,
        )
    for i in range(n_panels, n_rows * n_cols):  # unused trailing slots keep the grid regular
        r, c = divmod(i, n_cols)
        axes[r][c].set_axis_off()

    grid_fig.suptitle(fu_df["commodity"].iloc[0], fontsize=8, fontweight="bold")
    grid_fig.supylabel(labels["axis"], fontsize=8)

    groups_present = {g for g in groups.columns if (groups[g] != 0).any()}
    _add_contribution_legend(
        legend_fig,
        groups_present,
        strip_mm=strip_mm,
        labels=labels,
        include_line_lever=drew_line,
    )

    fig.canvas.draw()
    row_axes = [[axes[r][c] for c in range(n_cols) if r * n_cols + c < n_panels] for r in range(n_rows)]
    _equalise_row_heights(cell_gs, row_axes, [grid_fig.bbox.height / n_rows] * n_rows)
    slots = [[axes[r][c] for r in used_rows[c]] for c in range(n_cols) if used_rows[c]]
    _freeze_layout(fig, slots, row_axes)

    out_path = out_path or market_figure_path(fu_df["commodity"].iloc[0], impact_category)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path)
    return fig


def plot_contribution_figures(
    impact_category: str,
    fu_df: pd.DataFrame,
    fu_all_df: pd.DataFrame,
    markets: list[str],
) -> pd.Series:
    """Draw and save every contribution figure of one impact category from one read of the results.

    The selected-routes figure and one all-routes figure per market in ``markets``. Figures are
    closed after saving, so a loop over categories does not keep them all in memory.

    Args:
        impact_category: Category as in the ``impact_category`` column of the results.
        fu_df: Selected routes, from ``resolve_contribution_fus``.
        fu_all_df: All routes of ``markets``, from ``resolve_contribution_fus_all``.
        markets: Markets that get an all-routes figure.

    Returns:
        Mean share per contribution group over all routes read (``group_shares``), for checking.

    Raises:
        ValueError: If a selected route has no contribution rows for this category.
    """
    csv_labels = sorted(set(fu_df["csv_label"]) | set(fu_all_df["csv_label"]))
    contrib = load_contributions(csv_labels, impact_category, on_missing="warn")
    missing = set(fu_df["csv_label"]) - set(contrib["functional_unit"])
    if missing:
        raise ValueError(f"no {impact_category!r} contribution rows for selected routes: {sorted(missing)}")

    plt.close(
        plot_route_contribution_timeseries(impact_category=impact_category, contrib=contrib, fu_df=fu_df)
    )
    for market in markets:
        fig = plot_all_contribution_timeseries(
            market, fu_df=fu_all_df, contrib=contrib, impact_category=impact_category
        )
        plt.close(fig)  # the 600 dpi figures would otherwise all stay open at once

    groups, _ = contribution_tables(contrib)
    return group_shares(groups)
