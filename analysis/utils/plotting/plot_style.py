"""Figure style, canvas sizes, colours and label tables of the ES&T-targeted analysis figures.

``apply_style`` sets the matplotlib rcParams (mm canvas, Arial, 600 dpi, standard bbox: never pass
``dpi=`` or ``bbox_inches="tight"`` to ``savefig``). The tables are read by ``plot_contribution``,
``plot_parameter_effects`` and ``plot_parameter_projections``.
"""

from __future__ import annotations

import matplotlib as mpl

# --------------------------------------------------------------------------------------------
# Canvas
# --------------------------------------------------------------------------------------------
EST_SINGLE_MM = 84.7
EST_DOUBLE_MM = 177.8
EST_MAX_HEIGHT_MM = 233
MIN_LINE_PT = 0.5


def mm_to_inch(mm: float) -> float:
    """Convert millimetres to inches.

    Args:
        mm: Length in millimetres.

    Returns:
        Length in inches.
    """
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
    """Apply the publication style globally (call once per notebook, before plotting).

    Returns:
        None.
    """
    mpl.rcParams.update(STYLE_RC)


# --------------------------------------------------------------------------------------------
# Contribution groups (first-tier contributions): names, families, colours and keywords
# --------------------------------------------------------------------------------------------

# Contribution groups
DIRECT_EMISSIONS_GROUP = "Direct emissions"
OTHER_GROUP = "Other"  # unmatched inputs and the below-cutoff "other" rows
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

# Legend of the detail figure: the categories' direct groups share one entry
DIRECT_GROUP_COMBINED_LABEL = "Direct emissions\n/land/water use"

# Negative (below-zero) parts of every group are hatched on top of their colour
NEGATIVE_HATCH = "////"
HATCH_COLOR = "white"
NEGATIVE_LEGEND_FACE = "#8C8C8C"  # neutral swatch for the legend entry explaining the hatch

# Rules on the activity *name*, tested before the reference-product keywords below: a coal- or
# coke-fired heat dataset has a generic "heat, ..." reference product and would otherwise be "Heat".
# (group, substrings that trigger it, substrings that cancel it -- those keep their keyword group)
CONTRIBUTION_NAME_RULES = [
    ("Reductants", ["coal", "coke"], ["coal tar", "coal gas", "coal ash", "ferro"]),
]

# Define keywords for exchanges that identify each contribution group
CONTRIBUTION_KEYWORDS = [
    (
        "Chemicals",
        ["soda ash", "activated silica", "calcium carbide", "polyacrylamide"],
    ),
    (
        "Reductants",
        ["petroleum coke"],
    ),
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
    (
        "Electricity",
        ["electricity", "rock crushing"],
    ),
    (
        "Diesel",
        ["diesel", "gas oil", "machine operation", "excavation", "petrol"],
    ),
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
    (
        "Reductants",
        ["coke", "coal", "charcoal", "biocarbon", "wood chips"],
    ),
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

# Net impacts of all parameters applied
TOTAL_LINE = {
    "color": "black",
    "linestyle": (0, (4, 2)),
    "linewidth": 0.8,
}  # dashed total score
# Net impacts considering only bg and ore grade change
NET_LINE = {
    "color": "black",
    "linestyle": (0, (1, 1.2)),
    "linewidth": 1.0,
}  # dotted net GWP of the stack

# Grid drawn on top of the stacked areas: mid-grey at 40 % opacity
GRID_OVERLAY = {"color": "#7F7F7F", "alpha": 0.4, "linewidth": MIN_LINE_PT}
ZERO_LINE = {"color": "black", "linewidth": 0.6}

# --------------------------------------------------------------------------------------------
# Parameter-effects figure
# --------------------------------------------------------------------------------------------
# Impact categories
IMPACT_CATEGORY_ABBREV = {
    "GWP 100a, incl. H and bio CO2": "CC",
    "land use": "LU",
    "resources": "WU",
    "ecotoxicity: freshwater": "EcoTox",
    "acidification": "Acid",
}

# Plot labels for imapct categories
IMPACT_CATEGORY_PLOT_LABELS = {
    "GWP 100a, incl. H and bio CO2": {
        "axis": "Climate change impact (kg CO$_2$-eq per kg)",
        "name": "Climate change",
        "unit": "kg CO$_2$-eq per kg",
        "short": "climate change",
        "direct_family": "Emissions",
        "direct_group": "Direct emissions",
    },
    "land use": {
        "axis": "Soil quality index (Pt per kg)",
        "name": "Land use",
        "unit": "Pt per kg",
        "short": "land use",
        "direct_family": "Land use",
        "direct_group": "Direct land use",
    },
    "resources": {
        "axis": "Water use (m³ per kg)",
        "name": "Water use",
        "unit": "m³ per kg",
        "short": "water use",
        "direct_family": "Water use",
        "direct_group": "Direct water use",
    },
    "ecotoxicity: freshwater": {
        "axis": "Freshwater ecotoxicity (CTUe per kg)",
        "name": "Freshwater ecotoxicity",
        "unit": "CTUe per kg",
        "short": "ecotoxicity",
        "direct_family": "Emissions",
        "direct_group": "Direct emissions",
    },
    "acidification": {
        "axis": "Acidification (mol H$^{+}$$\!$-eq per kg)",
        "name": "Acidification",
        "unit": "mol H$^{+}$$\!$-eq per kg",
        "short": "acidification",
        "direct_family": "Emissions",
        "direct_group": "Direct emissions",
    },
}

# The single-lever parameters that get a panel in the parameter-effects figures, in display order.
# This is the one place the order is set: the by-category figure and the route heat map read it.
PARAMETER_EFFECTS_GROUPS = [
    ("Ore grade", ["ore grade"]),
    (
        "Energy supply",
        [
            "mine electrification",
            "equipment electrification",
            "low T heat electrification",
            "high T heat via H2",
            "steam via heat pump",
            "on-site renewable electricity",
            "biobased reductant",
        ],
    ),
    (
        "Efficiency",
        ["energy efficiency", "material efficiency", "recovery efficiency"],
    ),
    (
        "Tailings and water",
        [
            "tailings bioleaching",
            "tailings backfilling",
            "water circularity",
            "water source",
        ],
    ),
    ("Technology switches", ["H2 plasma reduction FeNi", "Low consumable anode use"]),
]
PARAMETER_EFFECTS_ORDER = [p for _, members in PARAMETER_EFFECTS_GROUPS for p in members]
# Heat-map columns and by-category panels: the background change (2025 -> 2050, no foreground
# change) comes first, then the parameters
BACKGROUND_PANEL = "background change"
PARAMETER_PANEL_ORDER = [BACKGROUND_PANEL] + PARAMETER_EFFECTS_ORDER

PARAMETER_EFFECTS_LABELS = {
    "mine electrification": "Mine electrification",
    "equipment electrification": "Equipment electrification",
    "low T heat electrification": "Low-T heat electrification",
    "high T heat via H2": "High-T heat via H$_2$",
    "steam via heat pump": "Steam via high-T heat pump",
    "on-site renewable electricity": "On-site renewable electricity",
    "biobased reductant": "Biobased reductant",
    "energy efficiency": "Energy efficiency",
    "material efficiency": "Material efficiency",
    "recovery efficiency": "Recovery efficiency",
    "tailings bioleaching": "Tailings bioleaching",
    "tailings backfilling": "Tailings backfilling",
    "water circularity": "Water circularity",
    "water source": "Water source",
    "ore grade": "Ore grade",
    "H2 plasma reduction FeNi": "H$_2$ plasma reduction FeNi",
    "Low consumable anode use": "Low consumable anode use",
    BACKGROUND_PANEL: "Background change",
}

# A route below this |relative change| (%) is treated as unaffected
PARAMETER_EFFECTS_THRESHOLD_PCT = 0.1

# Symmetric-log axis: linear inside +-PARAMETER_EFFECTS_LINTHRESH, logarithmic beyond.
PARAMETER_EFFECTS_LINTHRESH = 1.0


def tint(hex_color: str, amount: float) -> str:
    """Blend a colour toward white in RGB (an HLS lightness ramp turns saturated hues neon).

    Args:
        hex_color: Colour as "#RRGGBB".
        amount: 0 returns the colour itself, 1 returns white.

    Returns:
        The blended colour as "#RRGGBB".
    """
    r, g, b = (int(hex_color.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4))
    r, g, b = (c + (255 - c) * amount for c in (r, g, b))
    return "#{:02X}{:02X}{:02X}".format(*(round(c) for c in (r, g, b)))


# Colour: hue marks impact category only.
PARAMETER_EFFECTS_CASE_ORDER = ["low", "med", "high"]
PARAMETER_EFFECTS_CATEGORY_HUES = {
    "CC": "#007679",  # teal
    "LU": "#BE4500",  # science orange
    "WU": "#001158",  # navy
    "EcoTox": "#6433AB",  # purple
    "Acid": "#524F47",  # warm grey
}

PARAMETER_EFFECTS_CONTEXT_DOT_ALPHA = 0.35  # faint background layer: individual routes, all cases pooled
PARAMETER_EFFECTS_DOT_SIZE = 2.4  # pt^2 marker area (plt.scatter's s=)
PARAMETER_EFFECTS_STRIP_MAX_HALFWIDTH = 0.36  # jitter half-width at 100% of routes affected (one
PARAMETER_EFFECTS_STRIP_WIDTH_FLOOR = 0.12  # fraction of the max half-width at 0% affected
PARAMETER_EFFECTS_ZERO_LINE = {"color": "black", "linewidth": 0.6, "zorder": 3}
PARAMETER_EFFECTS_GRID = (3, 6)  # panel grid (rows, columns): background change + 17 parameters
PARAMETER_EFFECTS_LEGEND_RATIO = 0.11  # legend strip height relative to the panel grid
# "n=<routes>" label between each panel and its title
PARAMETER_EFFECTS_N_COLOR = "#979287"  # warm grey family, light
PARAMETER_EFFECTS_N_FONTSIZE = 6
PARAMETER_EFFECTS_N_PAD_PT = 1.5  # gap between the panel's top spine and the label
# title above the label: label pad + label height + a 2.5 pt gap to the title
PARAMETER_EFFECTS_TITLE_PAD_PT = PARAMETER_EFFECTS_N_PAD_PT + PARAMETER_EFFECTS_N_FONTSIZE + 2.5

# Route x parameter heat map (plot_parameter_effects.plot_route_parameter_heatmap): diverging map,
# white at zero change; each ramp runs light -> dark.
ROUTE_HEATMAP_DECREASE = ["#F7E08A", "#E0A800", "#7A5A00"]  # yellow to dark ochre
ROUTE_HEATMAP_INCREASE = ["#CAB4E9", "#895ACE", "#5C2F9D"]  # contribution "Materials" purple family
ROUTE_HEATMAP_HEIGHT_MM = 150
ROUTE_HEATMAP_BG_COLUMN = BACKGROUND_PANEL  # matrix column: 2025 -> 2050 background, no foreground change
ROUTE_HEATMAP_BG_LABEL = PARAMETER_EFFECTS_LABELS[BACKGROUND_PANEL]
ROUTE_HEATMAP_OUTER_WIDTH = 1.25  # width of the background and total columns in parameter-column units
ROUTE_HEATMAP_BLANK_ROWS = 1  # empty white band (in cell rows) between the column labels and the first row
# Untouched routes never score exactly the baseline: the solves differ by float noise of up to ~1e-4 %.
ROUTE_HEATMAP_ZERO_TOL_PCT = 1e-4  # |change| up to this counts as a true zero and prints "0.0"
ROUTE_HEATMAP_MIN_SHOWN_PCT = 0.1  # a nonzero |change| below this is shown as +-0.1
ROUTE_HEATMAP_LIMIT_PCT = 100  # colour scale spans +-this; larger changes share the end colours
ROUTE_HEATMAP_THOUSANDS_FROM_PCT = 1000  # |change| from here is annotated as "<n>k"
ROUTE_HEATMAP_TOTAL_GAP = 0.02  # constrained-layout wspace between the parameter block and the total
ROUTE_HEATMAP_CELL_EDGE = {"edgecolors": "white", "linewidth": MIN_LINE_PT}
ROUTE_HEATMAP_COMMODITY_SEPARATOR = {"color": "white", "linewidth": 2.0}
ROUTE_HEATMAP_ANNOT_FONTSIZE = 7
ROUTE_HEATMAP_WHITE_TEXT_FROM_PCT = 60  # |change| from here is annotated in white (dark cells)
ROUTE_HEATMAP_COMMODITY_GAP_PT = 6.0  # between the longest route label and the commodity labels

# --------------------------------------------------------------------------------------------
# Parameter-projection figures (plot_parameter_projections)
# --------------------------------------------------------------------------------------------
# One colour per figure; low, mid and high share one line width, the band is the fill in between.
PROJECTION_EFFICIENCY_COLOR = CONTRIBUTION_GROUP_COLORS["Chemicals"]  # purple
PROJECTION_PARAMETER_COLOR = CONTRIBUTION_GROUP_COLORS["Electricity"]  # navy
PROJECTION_LINE_PT = 0.8
PROJECTION_BAND_ALPHA = 0.2
PROJECTION_X_TICK_YEARS = 5  # major x ticks and grid lines; no minor ticks
PROJECTION_X_LABELLED_YEARS = (2025, 2050)  # other major ticks stay unlabelled
PROJECTION_EFFICIENCY_HEIGHT_MM = 70  # width is EST_SINGLE_MM
PROJECTION_EFFICIENCY_YLIM_PCT = (0, 40)
PROJECTION_EFFICIENCY_YTICK_PCT = 10
PROJECTION_EFFICIENCY_GROUP = "Efficiency"  # group of PARAMETER_EFFECTS_GROUPS shown in that figure
# Efficiency columns: suffix of the parameter row in parameter_assumptions.xlsx, column title
PROJECTION_EFFICIENCY_STAGES = [("M/C", "Mining/concentration"), ("P/R", "Purification/refining")]
PROJECTION_PARAMETER_HEIGHT_MM = 75  # width is EST_DOUBLE_MM
PROJECTION_PARAMETER_GRID = (2, 7)  # panels: 13 parameters, the last slot holds the legend
PROJECTION_W_PAD_MM = 0.8  # horizontal padding around each panel (default ~2 mm)
PROJECTION_PARAMETER_YLIM_PCT = (0, 100)
PROJECTION_PARAMETER_YTICK_PCT = 20
PROJECTION_PARAMETER_EXCLUDED_GROUPS = ("Ore grade", PROJECTION_EFFICIENCY_GROUP)  # not diffusion rates
PROJECTION_TITLE_WRAP_CHARS = 14
