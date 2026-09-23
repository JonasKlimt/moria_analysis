"""Figure style, canvas sizes and contribution-group colours for the analysis figures.

Publication rules (scientific-figure-design standard, target journal ES&T):

  * canvas width set explicitly in mm (ES&T double column 177.8 mm, max height 233 mm incl. caption);
  * Arial, 8 pt axis labels / legend, 7 pt tick labels;
  * all four spines at 0.6 pt, grid on, minor ticks on;
  * figure.dpi == savefig.dpi == 600 and savefig.bbox "standard" -- never pass ``dpi=`` or
    ``bbox_inches="tight"`` to ``savefig`` (changes tick locations / crops the canvas);
  * constrained layout keeps ~2 mm clear space inside the fixed canvas.

ES&T's minimum line weight is 0.5 pt, so grid and minor ticks use 0.5 pt instead of the general
0.3/0.4 pt of the standard style.
"""
from __future__ import annotations

import matplotlib as mpl

# --------------------------------------------------------------------------------------------
# Canvas
# --------------------------------------------------------------------------------------------
EST_DOUBLE_MM = 177.8     # ES&T double column (7 in); verified Aug 2026 -- re-check Guide for Authors
EST_SINGLE_MM = 84.7
EST_MAX_HEIGHT_MM = 233   # includes the caption (~12 pt per caption line)
MIN_LINE_PT = 0.5         # ES&T minimum line weight


def mm_to_inch(mm: float) -> float:
    return mm / 25.4


STYLE_RC = {
    # typography
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
    "font.size": 7,
    "axes.labelsize": 8,
    "axes.titlesize": 7,
    "legend.fontsize": 8,
    "legend.title_fontsize": 8,
    "xtick.labelsize": 7,
    "ytick.labelsize": 7,
    "figure.titlesize": 8,
    "figure.labelsize": 8,
    "mathtext.fontset": "custom",
    "mathtext.rm": "Arial",
    "mathtext.it": "Arial:italic",
    "mathtext.bf": "Arial:bold",
    "mathtext.default": "regular",
    # spines
    "axes.linewidth": 0.6,
    "axes.spines.top": True,
    "axes.spines.right": True,
    "axes.spines.bottom": True,
    "axes.spines.left": True,
    "axes.edgecolor": "black",
    # grid
    "axes.grid": True,
    "axes.grid.which": "major",
    "axes.axisbelow": True,
    "grid.linewidth": MIN_LINE_PT,
    "grid.color": "#d9d9d9",
    "grid.linestyle": "-",
    # ticks
    "xtick.minor.visible": True,
    "ytick.minor.visible": True,
    "xtick.direction": "out",
    "ytick.direction": "out",
    "xtick.major.width": 0.6,
    "ytick.major.width": 0.6,
    "xtick.minor.width": MIN_LINE_PT,
    "ytick.minor.width": MIN_LINE_PT,
    "xtick.major.size": 3.0,
    "ytick.major.size": 3.0,
    "xtick.minor.size": 1.8,
    "ytick.minor.size": 1.8,
    "xtick.major.pad": 2.0,
    "ytick.major.pad": 2.0,
    # lines / patches
    "lines.linewidth": 1.0,
    "patch.linewidth": MIN_LINE_PT,
    "hatch.linewidth": MIN_LINE_PT,
    # legend
    "legend.frameon": False,
    "legend.borderpad": 0.4,
    "legend.labelspacing": 0.35,
    "legend.handlelength": 1.6,
    "legend.handletextpad": 0.5,
    "legend.columnspacing": 1.2,
    # figure / saving
    "figure.facecolor": "white",
    "figure.dpi": 600,
    "savefig.dpi": 600,
    "savefig.facecolor": "white",
    "savefig.transparent": False,
    "savefig.bbox": "standard",
    "figure.constrained_layout.use": True,
    "figure.constrained_layout.w_pad": 0.0787,   # ~2 mm
    "figure.constrained_layout.h_pad": 0.0787,
    "figure.constrained_layout.wspace": 0.02,
    "figure.constrained_layout.hspace": 0.02,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
}


def apply_style() -> None:
    """Apply the publication style globally (call once per notebook, before plotting)."""
    mpl.rcParams.update(STYLE_RC)


# --------------------------------------------------------------------------------------------
# Contribution groups: reference-product keywords, labels and colours
# --------------------------------------------------------------------------------------------
# Keywords are matched against the contributing activity's reference product, in this order,
# first match wins (see plotting.classify_product). Same keywords as notebook 5's
# PATHWAY_CATEGORY_GROUPING.
#
# Biomass/forestry inputs (biobased reductant lever) carry large NEGATIVE contributions under
# the GWP method's biogenic-CO2 accounting (uptake credited here, release attributed elsewhere),
# so they stay a separate group.

# TODO: combine the dict below into the list so that only one is required
CONTRIBUTION_GROUP_KEYWORDS = [
    ("electricity",      ["electricity"]),
    ("diesel",           ["diesel", "gas oil", "gasoil"]),
    ("coke_coal",        ["coke", "coal", "lignite"]),
    ("biomass",          ["forest residue", "biogas", "wood chips", "sawlog", "veneer log",
                          "rapeseed", "cleft timber", "slab and siding", "pulpwood",
                          "soybean", "sawnwood", "fruit", "pulp", "coconut"]),
    ("heat",             ["heat", "steam", "natural gas", "fuel oil", "heavy fuel",
                          "sweet gas", "gas turbine", "petroleum", "pitch"]),
    ("direct_emissions", ["al", "aluminium", "co", "cobalt", "cu", "copper", "au", "gold", "pb", "lead",
                          "zn", "zinc", "ni", "nickel", "mn", "manganese", "li", "lithium",
                          "concentrate", "ore", "uranium", "blasting", "excavation"]),
    ("materials",        ["oxide", "sodium", "ethylene", "clinker", "quicklime", "lime",
                          "sulfur", "sulphur", "nitric acid", "ammonia", "acid", "hydroxide",
                          "hydrogen", "carbonate", "chloride", "calcium", "reagent", "material",
                          "oxygen", "ammonium", "nitrogen", "soda ash", "chlorine", "methanol",
                          "water, deion", "nylon", "aniline", "urea", "propylene",
                          "acrylonitrile", "bisphenol", "carbon black", "glass", "silicon",
                          "carbon disulfide", "magnesium",
                          "gravel", "sand", "plastic", "barite", "mercury"]),
    ("tailings_waste",   ["tailings", "slag", "waste", "sludge",
                          "overburden", "tailing", "wood ash", "redmud"]),
    ("transport",        ["transport", "freight", "lorry", "truck", "ship", "vessel",
                          "rail", "train", "barge", "pipeline"]),
    ("infrastructure",   ["iron", "steel", "concrete", "cement",
                          "construction", "road", "well",
                          "infrastructure", "factory",
                          "brick"]),
]

CONTRIBUTION_GROUP_LABELS = {
    "electricity":      "Electricity",
    "biomass":          "Biomass",
    "coke_coal":        "Coke and coal",
    "diesel":           "Diesel",
    "heat":             "Heat",
    "direct_emissions": "Direct emissions",
    "materials":        "Materials",
    "tailings_waste":   "Tailings and waste",
    "transport":        "Transport",
    "infrastructure":   "Infrastructure",
    "others":           "Others",
}

# Shade families: hue = family, lightness = member (dark member first). The Leiden bases are
# navy #001158, orange #BE4500, purple #6433AB, warm grey #524F47 and green #4D781F. HLS lightness
# of each member was tuned so the 10 non-biomass colours stay separable under simulated
# deuteranomaly, protanomaly and tritanomaly (worst CAM02-UCS deltaE 15.2, skill check_cvd.py).
# Biomass is hatched as redundant encoding: its green collides with the orange family under
# red-green CVD (deltaE 10.8), and it is the largest negative (below-zero) contribution.
CONTRIBUTION_FAMILIES = [
    ("Electricity, biomass",    ["electricity", "biomass"]),
    ("Fossil fuels, heat",      ["coke_coal", "diesel", "heat"]),
    ("Process",                 ["direct_emissions", "materials", "tailings_waste"]),
    ("Transport, other",        ["transport", "infrastructure", "others"]),
]

CONTRIBUTION_GROUP_COLORS = {
    "electricity":      "#001157",   # navy
    "biomass":          "#4D781F",   # green (hatched)
    "coke_coal":        "#853000",   # orange family, dark
    "diesel":           "#FF7729",   # orange family, mid
    "heat":             "#FFC8A8",   # orange family, light
    "direct_emissions": "#5C2F9D",   # purple family, dark
    "materials":        "#895ACE",   # purple family, mid
    "tailings_waste":   "#CAB4E9",   # purple family, light
    "transport":        "#24221F",   # warm grey family, dark
    "infrastructure":   "#625F55",   # warm grey family, mid
    "others":           "#979287",   # warm grey family, light
}

CONTRIBUTION_GROUP_HATCHES = {"biomass": "////"}
HATCH_COLOR = "white"

# Stacking order away from zero (first = closest to the zero line): families in the order above,
# dark member first within each family.
CONTRIBUTION_GROUP_ORDER = [g for _, members in CONTRIBUTION_FAMILIES for g in members]

# Total-score lines drawn over the stacks.
TOTAL_LINE = {"color": "black", "linestyle": (0, (4, 2)), "linewidth": 0.8}   # dashed total score
NET_LINE = {"color": "black", "linestyle": (0, (1, 1.2)), "linewidth": 1.0}   # dotted net GWP of the stack
# Grid drawn on top of the stacked areas: mid-grey at 40 % opacity looks like the light grey grid on
# white (~#CCCCCC) and stays visible as a lighter line on dark fills / darker line on pale fills.
GRID_OVERLAY = {"color": "#7F7F7F", "alpha": 0.4, "linewidth": MIN_LINE_PT}
ZERO_LINE = {"color": "black", "linewidth": 0.6}

# --------------------------------------------------------------------------------------------
# Parameter-effects figure (05b, plot_parameter_effects): 2050 relative change per parameter,
# impact category and ambition case, one dot per affected production route.
# --------------------------------------------------------------------------------------------
# Impact categories in display order, mapped from the CSV's "impact_category" values to the
# x-axis abbreviation used in this figure.
IMPACT_CATEGORY_ABBREV = {
    "GWP 100a, incl. H and bio CO2": "CC",
    "land use": "LU",
    "water use": "WU",
    "ecotoxicity: freshwater": "EcoTox",
    "acidification": "Acid",
}

# The 14 single-lever parameters (config.SINGLE_LEVER_TECHS) plus "ore grade", grouped by theme
# and in panel order (left-to-right, top-to-bottom in the 5x3 grid).
PARAMETER_EFFECTS_GROUPS = [
    ("Energy supply", [
        "mine electrification", "equipment electrification", "low T heat electrification",
        "high T heat via H2", "on-site renewable energy", "biobased reductant",
    ]),
    ("Efficiency", ["energy efficiency", "material efficiency", "recovery efficiency"]),
    ("Tailings and water", [
        "tailings bioleaching", "tailings backfilling", "water circularity", "water source",
    ]),
    ("Ore grade", ["ore grade"]),
]
PARAMETER_EFFECTS_ORDER = [p for _, members in PARAMETER_EFFECTS_GROUPS for p in members]

PARAMETER_EFFECTS_LABELS = {
    "mine electrification": "Mine electrification",
    "equipment electrification": "Equipment electrification",
    "low T heat electrification": "Low-T heat electrification",
    "high T heat via H2": "High-T heat via H$_2$",
    "on-site renewable energy": "On-site renewable energy",
    "biobased reductant": "Biobased reductant",
    "energy efficiency": "Energy efficiency",
    "material efficiency": "Material efficiency",
    "recovery efficiency": "Recovery efficiency",
    "tailings bioleaching": "Tailings bioleaching",
    "tailings backfilling": "Tailings backfilling",
    "water circularity": "Water circularity",
    "water source": "Water source",
    "ore grade": "Ore grade",
}

# A route below this |relative change| (%) is treated as unaffected -- used only by the
# check-table cell in the notebook (counts of affected routes), not by the violin figure itself,
# which is built from every route regardless of size.
PARAMETER_EFFECTS_THRESHOLD_PCT = 0.1

# Symmetric-log y-axis: linear inside +-SYMLOG_LINTHRESH, logarithmic beyond.
PARAMETER_EFFECTS_LINTHRESH = 1.0

def _tint(hex_color: str, amount: float) -> str:
    """Blend ``hex_color`` toward white by ``amount`` (0 = the colour itself, 1 = white). Used
    instead of an HLS lightness ramp: some of the Leiden hues (teal in particular) sit at very
    high HLS saturation, so raising lightness alone shoots straight to a neon tint; blending
    toward white in RGB keeps the ramp looking like consistent tints of the same paint."""
    r, g, b = (int(hex_color.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
    r, g, b = (c + (255 - c) * amount for c in (r, g, b))
    return "#{:02X}{:02X}{:02X}".format(*(round(c) for c in (r, g, b)))


# Colour: hue marks impact category only. The five hues are the Leiden palette's full
# CVD_SAFE_ORDER -- its 5-category use is flagged "marginal" by the palette (worst-case deltaE
# 13.5) when colour is the *only* way to tell categories apart, but here it never is: each
# category is already its own x position (Figure 1: a panel column; Figure 2: a row offset), so
# hue is a welcome redundant cue on top of position, not the sole carrier.
PARAMETER_EFFECTS_CASE_ORDER = ["low", "med", "high"]
PARAMETER_EFFECTS_CATEGORY_HUES = {
    "CC":     "#007679",   # teal
    "LU":     "#BE4500",   # science orange
    "WU":     "#001158",   # navy
    "EcoTox": "#6433AB",   # purple
    "Acid":   "#524F47",   # warm grey
}

# Ambition is drawn as a low-to-high *range* (a floating bar with a median tick), not as three
# separately coloured cases -- so only one colour per category is needed, at low alpha for the
# per-route context dots and full opacity for the summary bar.
PARAMETER_EFFECTS_CONTEXT_DOT_ALPHA = 0.35   # faint background layer: individual routes, all cases pooled
PARAMETER_EFFECTS_DOT_SIZE = 2.4             # pt^2 marker area (plt.scatter's s=)
PARAMETER_EFFECTS_STRIP_MAX_HALFWIDTH = 0.36   # jitter half-width at 100% of routes affected (one
                                                # lane per category now, not three side by side)
# Each point is jittered sideways by local density (a "sina" plot: violin-shaped spread without
# committing to a KDE outline), which by itself has the same per-column normalization problem as
# matplotlib's violinplot -- the densest point in *any* column reaches the same max half-width, so
# a case that barely moves any route would look just as "wide" as one that moves all of them.
# Scaling the max half-width by the share of routes actually affected (>=
# PARAMETER_EFFECTS_THRESHOLD_PCT) restores that comparison; the floor keeps a 0%-affected column
# visible as a narrow band rather than collapsing it to a single vertical line.
PARAMETER_EFFECTS_STRIP_WIDTH_FLOOR = 0.12     # fraction of the max half-width at 0% affected
# Figure 2's tornado rows pack 5 categories into one row 0.18 apart (vs. a full unit apart in
# Figure 1), so its context-dot jitter needs its own, much narrower, max half-width -- reusing
# Figure 1's would spill dots from one category's sub-row into its neighbour's.
PARAMETER_EFFECTS_TORNADO_DOT_MAX_HALFWIDTH = 0.07
PARAMETER_EFFECTS_ZERO_LINE = {"color": "black", "linewidth": 0.6, "zorder": 3}

# Ambition-range bar (Figure 1, drawn over the context dots, and Figure 2's tornado bars): spans
# the median of the low-ambition case to the median of the high-ambition case -- both computed
# over affected routes only (|change| >= PARAMETER_EFFECTS_THRESHOLD_PCT), not merely non-zero
# ones, since routes touched by less than the threshold are mostly solver noise and would pull a
# median for a rarely-affected parameter back toward zero. A short tick marks the med-case median.
# Drawn opaque in the category's own hue with a thin dark edge, so it reads as the bold summary
# layer sitting in front of the faint per-route dots.
PARAMETER_EFFECTS_RANGE_BAR_WIDTH = 0.30
PARAMETER_EFFECTS_RANGE_BAR_ALPHA = 0.95
PARAMETER_EFFECTS_RANGE_BAR_EDGE = {"edgecolor": "black", "linewidth": 0.7, "zorder": 4}
PARAMETER_EFFECTS_RANGE_TICK_STYLE = {"color": "black", "linewidth": 1.1, "zorder": 5}
