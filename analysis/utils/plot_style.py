"""Figure style, canvas sizes, colours and label tables of the ES&T-targeted analysis figures.

``apply_style`` sets the matplotlib rcParams (mm canvas, Arial, 600 dpi, standard bbox: never pass
``dpi=`` or ``bbox_inches="tight"`` to ``savefig``). The tables are read by ``plot_contribution``,
``plot_parameter_effects`` and ``parameter_projections``.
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

# Legend of the single-column detail figure: the four categories' direct groups share one entry, and
# the families are split over two legend rows (one family per column) to fit the narrow canvas
DIRECT_GROUP_COMBINED_LABEL = "Direct emissions\n/land/water use"
DETAIL_LEGEND_ROWS = [["Electricity", "Fuels", "Materials"], ["Emissions", "Other"]]

# Negative (below-zero) parts of every group are hatched on top of their colour
NEGATIVE_HATCH = "////"
HATCH_COLOR = "white"
NEGATIVE_LEGEND_FACE = "#8C8C8C"  # neutral swatch for the legend entry explaining the hatch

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

# The single-lever parameters that get a panel in the parameter-effects figures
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
PARAMETER_EFFECTS_MEDIAN_SIZE = 4.5  # pt, diamond marker of the pooled median
PARAMETER_EFFECTS_MEDIAN_EDGE_WIDTH = 0.9  # pt
PARAMETER_EFFECTS_MEDIAN_TINT = 0.85  # fill: category hue blended this far toward white
