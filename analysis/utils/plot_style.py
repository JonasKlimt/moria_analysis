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
EST_DOUBLE_MM = 177.8  # ES&T double column (7 in); verified Aug 2026 -- re-check Guide for Authors
EST_SINGLE_MM = 84.7
EST_MAX_HEIGHT_MM = 233  # includes the caption (~12 pt per caption line)
MIN_LINE_PT = 0.5  # ES&T minimum line weight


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
    "figure.constrained_layout.w_pad": 0.0787,  # ~2 mm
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
# Contribution groups (first-tier contributions): names, families, colours and keywords
# --------------------------------------------------------------------------------------------
# A contribution row is one exchange crossing the foreground "box" (see superstructure_lca.py):
# a technosphere input, classified by its reference product with the keywords below, or a direct
# biosphere flow, which is always "Direct emissions". The group name is exactly what the legend
# shows.

DIRECT_EMISSIONS_GROUP = "Direct emissions"
OTHER_GROUP = "Other"  # unmatched inputs and the below-cutoff "other" rows

# (group name, legend family, colour). The legend shows one column per family, in this order, and
# the areas are stacked away from the zero line in the same order (legend read column by column,
# top left to bottom right). Colours: navy family = electricity, orange family = fuels, teal-green
# = direct emissions, purple family = materials, warm grey family = other. The teal-green #35828D
# replaces the Leiden green #4D781F, which collides with the orange family under red-green CVD, and
# the periwinkle #8595FF is the light member of the navy family; all 12 colours clear CAM02-UCS
# deltaE 15 under deuteranomaly, protanomaly and tritanomaly (skill check_cvd.py), so no hatching is
# needed.
CONTRIBUTION_GROUPS = [
    ("Electricity", "Electricity", "#001157"),  # navy
    ("Compressed air", "Electricity", "#8595FF"),  # navy family, light
    ("Steam", "Fuels", "#853000"),  # orange family, dark
    ("Diesel", "Fuels", "#FF7729"),  # orange family, mid
    ("Heat", "Fuels", "#FFC8A8"),  # orange family, light
    ("Chemicals", "Materials", "#5C2F9D"),  # purple family, dark
    ("Reductants", "Materials", "#895ACE"),  # purple family, mid
    ("Other materials", "Materials", "#CAB4E9"),  # purple family, light
    (DIRECT_EMISSIONS_GROUP, "Emissions", "#35828D"),  # teal-green
    ("Tailings & Waste", "Other", "#24221F"),  # warm grey family, dark
    ("Equipment & Infrastructure", "Other", "#625F55"),  # warm grey family, mid
    (OTHER_GROUP, "Other", "#979287"),  # warm grey family, light
]
CONTRIBUTION_GROUP_COLORS = {name: colour for name, _, colour in CONTRIBUTION_GROUPS}
CONTRIBUTION_FAMILIES = [
    (family, [name for name, fam, _ in CONTRIBUTION_GROUPS if fam == family])
    for family in dict.fromkeys(fam for _, fam, _ in CONTRIBUTION_GROUPS)
]
# Stacking order = legend reading order, so derived from the families rather than listed twice.
CONTRIBUTION_GROUP_ORDER = [name for _, members in CONTRIBUTION_FAMILIES for name in members]

# Negative (below-zero) parts of every group are hatched on top of their colour, so avoided burdens
# and credits read as such whatever their group. The hatch line weight is ``hatch.linewidth`` above.
NEGATIVE_HATCH = "////"
HATCH_COLOR = "white"
NEGATIVE_LEGEND_FACE = "#8C8C8C"  # neutral swatch for the legend entry explaining the hatch

# Keyword precedence for technosphere inputs: (group, substrings of the lower-cased reference
# product), checked top to bottom, first match wins; anything unmatched is OTHER_GROUP (e.g. water
# inputs). This order is deliberately NOT the display order -- a group may appear more than once
# so that specific names are caught before a generic keyword of another group would take them
# (e.g. "soda ash" before " ash", "petroleum coke" before "petroleum", "limestone" before "lime",
# "anode slime" before "lime"). Keywords are plain substrings, so short ones are guarded: " dust"
# with a leading space keeps "industrial" out of Tailings & Waste.
# Checked against every ecoinvent input of the Lai inventories and the simpl_minerals additional
# inventories.
CONTRIBUTION_KEYWORDS = [
    # specific names first
    ("Chemicals", ["soda ash", "activated silica", "calcium carbide", "polyacrylamide"]),
    ("Reductants", ["petroleum coke"]),
    ("Equipment & Infrastructure", ["metal smelter", "infrastructure"]),
    (
        "Other materials",
        [
            "titania slag",
            "limestone",
            "pitch",
            "coal tar",
            "concentrate",
            "ferro",
            "anode slime",
            "basalt",
            "poly",
        ],
    ),
    ("Heat", ["refinery gas", "petroleum"]),
    ("Diesel", ["burned in building machine", "burned in machinery"]),
    # then by group
    ("Compressed air", ["compressed air"]),
    ("Steam", ["steam"]),
    (
        "Equipment & Infrastructure",
        [
            "battery electric building machine",
            "transport",
            "infrastructure",
            "building, ",
            "factory",
            "plant",
            "road",
            "industrial machine",
            "conveyor belt",
            "pump station",
            "network",
            "converter",
            "facility",
            "quarry",
            "module",
            "recultivation",
            "cement",
            "concrete",
        ],
    ),
    (
        "Tailings & Waste",
        [
            "tailing",
            "overburden",
            "waste",
            "slag",
            "sludge",
            "redmud",
            "dross",
            " dust",
            "spent",
            " ash",
            "residue",
            "leachate",
            "landfill",
            "process-specific burdens",
            "used ",
        ],
    ),
    ("Electricity", ["electricity", "rock crushing"]),
    ("Diesel", ["diesel", "gas oil", "machine operation", "excavation", "petrol"]),
    (
        "Heat",
        [
            "heat",
            "natural gas",
            "fuel oil",
            "kerosene",
            "coal gas",
            "synthetic gas",
            "propane",
            "burned in gas turbine",
        ],
    ),
    ("Reductants", ["coke", "coal", "charcoal", "biocarbon", "wood chips"]),
    (
        "Chemicals",
        [
            "acid",
            "hydroxide",
            "sodium",
            "chloride",
            "sulfate",
            "sulfide",
            "sulfite",
            "sulfonate",
            "carbonate",
            "acetate",
            "ammonia",
            "ammonium",
            "chlorine",
            "oxygen",
            "nitrogen",
            "argon",
            "hydrogen",
            "sulfur",
            "lime",
            "chemical, ",
            "xanthate",
            "polyacrylamide",
            "cyanide",
            "peroxide",
            "carbamate",
            "fluoride",
            "cryolite",
            "activated carbon",
            "carbon black",
            "borax",
            "borates",
            "silicate",
            "starch",
            "amine",
            "surfactant",
            "hexane",
            "toluene",
            "benzene",
            "formaldehyde",
            "methanol",
            "isopropanol",
            "aniline",
            "propylene",
            "acetylene",
            "naphtha",
            "edta",
            "dodecanol",
            "fatty",
            "tallow",
            "vegetable oil",
            "carbon monoxide",
            "carbon dioxide",
            "neutralising agent",
            "thiocyanate",
            "thiosulfate",
            "phosph",
            "potash",
            "salt",
            "magnesium oxide",
            "titanium tetrachloride",
        ],
    ),
    (
        "Other materials",
        [
            "anode",
            "cathode",
            "electrode",
            "explosive",
            "blasting",
            "refractory",
            "steel",
            "iron",
            "ferr",
            "scrap",
            "ore",
            "concentrate",
            "sand",
            "gravel",
            "dolomite",
            "bentonite",
            "clay",
            "fluorspar",
            "barite",
            "gypsum",
            "basalt",
            "magnetite",
            "ilmenite",
            "asbestos",
            "poly",
            "rubber",
            "elastomer",
            "oil",
            "wax",
            "paraffin",
            "graphite",
            "adhesive",
            "filler",
            "asphalt",
            "board",
            "timber",
            "extrusion",
            "sheet rolling",
            "aluminium",
            "copper",
            "zinc",
            "lead",
            "nickel",
            "cobalt",
            "magnesium",
            "manganese",
            "silicon",
            "titanium",
            "tungsten",
            "selenium",
            "mercury",
            "feni",
        ],
    ),
]

# Total-score lines drawn over the stacks.
TOTAL_LINE = {"color": "black", "linestyle": (0, (4, 2)), "linewidth": 0.8}  # dashed total score
NET_LINE = {"color": "black", "linestyle": (0, (1, 1.2)), "linewidth": 1.0}  # dotted net GWP of the stack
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

# Contribution-over-time figures (05b), per impact category: y-axis label, the short name in the
# net-score legend lines ("net <short> (all parameters)"), and the legend family header and name of
# the direct biosphere group -- only its label changes, colour and stack position stay those of
# DIRECT_EMISSIONS_GROUP. Units as registered in the Brightway project (the EF soil quality index is
# dimensionless, shown as "Pt"). "m³" is a unicode glyph; Arial has no superscript plus, so "H$^+$"
# is mathtext, pulled back with $\!$ against the gap Arial metrics leave before "-eq".
IMPACT_CATEGORY_PLOT_LABELS = {
    "GWP 100a, incl. H and bio CO2": {
        "axis": "Climate change impact (kg CO$_2$-eq per kg)",
        "short": "climate change",
        "direct_family": "Emissions",
        "direct_group": "Direct emissions",
    },
    "land use": {
        "axis": "Soil quality index (Pt per kg)",
        "short": "land use",
        "direct_family": "Land use",
        "direct_group": "Direct land use",
    },
    "water use": {
        "axis": "Water use (m³ world-eq deprived per kg)",
        "short": "water use",
        "direct_family": "Water use",
        "direct_group": "Direct water use",
    },
    "ecotoxicity: freshwater": {
        "axis": "Freshwater ecotoxicity (CTUe per kg)",
        "short": "ecotoxicity",
        "direct_family": "Emissions",
        "direct_group": "Direct emissions",
    },
    "acidification": {
        "axis": "Acidification (mol H$^{+}$$\!$-eq per kg)",
        "short": "acidification",
        "direct_family": "Emissions",
        "direct_group": "Direct emissions",
    },
}

# The 14 single-lever parameters (config.SINGLE_LEVER_TECHS) plus "ore grade", grouped by theme
# and in panel order (left-to-right, top-to-bottom in the 5x3 grid).
PARAMETER_EFFECTS_GROUPS = [
    (
        "Energy supply",
        [
            "mine electrification",
            "equipment electrification",
            "low T heat electrification",
            "high T heat via H2",
            "on-site renewable energy",
            "biobased reductant",
        ],
    ),
    ("Efficiency", ["energy efficiency", "material efficiency", "recovery efficiency"]),
    (
        "Tailings and water",
        [
            "tailings bioleaching",
            "tailings backfilling",
            "water circularity",
            "water source",
        ],
    ),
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


def tint(hex_color: str, amount: float) -> str:
    """Blend ``hex_color`` toward white by ``amount`` (0 = the colour itself, 1 = white). Used
    instead of an HLS lightness ramp: some of the Leiden hues (teal in particular) sit at very
    high HLS saturation, so raising lightness alone shoots straight to a neon tint; blending
    toward white in RGB keeps the ramp looking like consistent tints of the same paint."""
    r, g, b = (int(hex_color.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4))
    r, g, b = (c + (255 - c) * amount for c in (r, g, b))
    return "#{:02X}{:02X}{:02X}".format(*(round(c) for c in (r, g, b)))


# Colour: hue marks impact category only. The five hues are the Leiden palette's full
# CVD_SAFE_ORDER -- its 5-category use is flagged "marginal" by the palette (worst-case deltaE
# 13.5) when colour is the *only* way to tell categories apart, but here it never is: each
# category is already its own x position (Figure 1: a panel column; Figure 2: a row offset), so
# hue is a welcome redundant cue on top of position, not the sole carrier.
PARAMETER_EFFECTS_CASE_ORDER = ["low", "med", "high"]
PARAMETER_EFFECTS_CATEGORY_HUES = {
    "CC": "#007679",  # teal
    "LU": "#BE4500",  # science orange
    "WU": "#001158",  # navy
    "EcoTox": "#6433AB",  # purple
    "Acid": "#524F47",  # warm grey
}

# Ambition is drawn as a low-to-high *range* (a floating bar with a median tick), not as three
# separately coloured cases -- so only one colour per category is needed, at low alpha for the
# per-route context dots and full opacity for the summary bar.
PARAMETER_EFFECTS_CONTEXT_DOT_ALPHA = 0.35  # faint background layer: individual routes, all cases pooled
PARAMETER_EFFECTS_DOT_SIZE = 2.4  # pt^2 marker area (plt.scatter's s=)
PARAMETER_EFFECTS_STRIP_MAX_HALFWIDTH = 0.36  # jitter half-width at 100% of routes affected (one
# lane per category now, not three side by side)
# Each point is jittered sideways by local density (a "sina" plot: violin-shaped spread without
# committing to a KDE outline), which by itself has the same per-column normalization problem as
# matplotlib's violinplot -- the densest point in *any* column reaches the same max half-width, so
# a case that barely moves any route would look just as "wide" as one that moves all of them.
# Scaling the max half-width by the share of routes actually affected (>=
# PARAMETER_EFFECTS_THRESHOLD_PCT) restores that comparison; the floor keeps a 0%-affected column
# visible as a narrow band rather than collapsing it to a single vertical line.
PARAMETER_EFFECTS_STRIP_WIDTH_FLOOR = 0.12  # fraction of the max half-width at 0% affected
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
