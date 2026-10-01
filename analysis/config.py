"""Central configuration for the simplified-minerals LCA pipeline.

All absolute paths, Brightway names, scenarios, functional units and impact methods that are
shared across the analysis notebooks live here so a single edit propagates everywhere. Import it
from a notebook (whose working directory is this ``analysis`` folder) with::

    import sys, os
    sys.path.insert(0, os.getcwd())
    import config as cfg

Paths are resolved relative to the repository root (the parent of this ``analysis`` folder), so
they work regardless of the notebook's current working directory.
"""

from pathlib import Path

# --------------------------------------------------------------------------------------------
# Repository layout  (this file lives in <repo>/analysis/config.py)
# --------------------------------------------------------------------------------------------
ANALYSIS_DIR = Path(__file__).resolve().parent
REPO_ROOT = ANALYSIS_DIR.parent

DATA_DIR = REPO_ROOT / "data"
INVENTORY_DIR = (
    DATA_DIR / "inventories_Lai_et_al_2026"
)  # all inventories in this folder are read into a single foreground database
MARKET_ACTIVITY_NAMES_YML = (
    INVENTORY_DIR / "market_activity_names.yml"
)  # global-market activity names + inputs per inventory (see analysis/utils/extract_market_activity_names.py); tracked by git despite the rest of INVENTORY_DIR being gitignored (see .gitignore)
PARAMETER_DIR = DATA_DIR / "parameters"
PARAMETER_EXCEL = PARAMETER_DIR / "parameter_assumptions.xlsx"
PARAMETER_QUALITY_YML = PARAMETER_DIR / "parameter_quality.yml"  # quality rating per parameter

# Assumption tables feeding the parameter projections, grouped by parameter family.
DIFFUSION_PARAM_DIR = PARAMETER_DIR / "technology_diffusion_assumptions"
EFFICIENCY_PARAM_DIR = PARAMETER_DIR / "efficiency_assumptions"
ORE_GRADE_PARAM_DIR = PARAMETER_DIR / "ore_grade_assumptions"

EXPORT_DIR = ANALYSIS_DIR / "export"  # premise outputs (logs, reports, SDFs)
# NB: premise writes relative to the notebook's cwd (this ``analysis`` folder), not REPO_ROOT --
# EXPORT_DIR must match that so the SDFs notebook 4 loads are the ones premise actually wrote.
SDF_DIR = EXPORT_DIR / "scenario diff files"  # background + foreground scenario difference files

RESULTS_DIR = REPO_ROOT / "results"
FIGURES_DIR = RESULTS_DIR / "figures"
TABLES_DIR = RESULTS_DIR / "tables"
LCA_RESULTS_DIR = TABLES_DIR / "lca_results"

# Figure subfolders, one per figure family.
PARAMETER_EFFECTS_FIG_DIR = FIGURES_DIR / "parameter_effects"  # total relative scores per parameter
CONTRIBUTION_OVER_TIME_FIG_DIR = (
    FIGURES_DIR / "contribution_over_time"
)  # first-tier contributions, one subfolder per impact category
PATHWAY_FIG_DIR = FIGURES_DIR / "pathway"  # pathway-of-ambition timeseries
PROJECTIONS_FIG_DIR = (
    FIGURES_DIR / "parameter_projections"
)  # parameter projections (see analysis/utils/parameter_projections.py)

# Parameter projections (standalone piece; see analysis/utils/parameter_projections.py).
# Not yet wired into the LCA calculations -- only path registration lives here.
DIFFUSION_SI_EXCEL = (
    DIFFUSION_PARAM_DIR / "SI2_parameter_assumptions.xlsx"
)  # supplementary information; annual low/med/high diffusion rates per technology
DIFFUSION_SI_SHEET = "S2.2 Parameter scenarios"
DIFFUSION_RATES_CSV = (
    DIFFUSION_PARAM_DIR / "technology_diffusion_rates.csv"
)  # extracted from DIFFUSION_SI_EXCEL (see analysis/utils/extract_diffusion_rates.py)
# Technology name in DIFFUSION_SI_EXCEL -> (parameter row, lever name) in PARAMETER_EXCEL. The
# lever name is the prefix of the single-lever scenario columns ("<lever> 2050 (low|med|high)").
DIFFUSION_TECHNOLOGIES = {
    "MINE ELECTRIFICATION": ("mine electrification", "mine electrification"),
    "ELECTRIFICATION OF EQUIPMENT": ("electrification of equipment", "equipment electrification"),
    "LOW TEMPERATURE HEAT ELECTRIFICATION": ("low T heat electrification", "low T heat electrification"),
    "HIGH TEMPERATURE HEAT VIA HYDROGEN": ("high T heat generation via H2", "high T heat via H2"),
    "ON-SITE RENEWABLE ENERGY": ("on-site renewable energy", "on-site renewable energy"),
    "BIOBASED REDUCTANT": ("biobased reductant", "biobased reductant"),
    "TAILINGS BIOLEACHING": ("tailings bioleaching", "tailings bioleaching"),
    "TAILINGS BACKFILLING": ("tailings backfilling", "tailings backfilling"),
    "WATER CIRCULARITY": ("water circularity", "water circularity"),
    "WATER SOURCE": ("water source", "water source"),
    "HYDROGEN PLASMA REDUCTION FOR FeNI PRODUCTION": ("H2 plasma reduction FeNi", "H2 plasma reduction FeNi"),
    "LOW CONSUMABLE ANODE FOR Al PRODUCTION": ("Low consumable anode use", "Low consumable anode use"),
}
DIFFUSION_FIG_DIR = PROJECTIONS_FIG_DIR / "diffusion_rates"
DIFFUSION_FIG = DIFFUSION_FIG_DIR / "annual_diffusion_rates.png"  # fan-chart figure
DIFFUSION_FIG_SUBPLOTS = (
    DIFFUSION_FIG_DIR / "annual_diffusion_rates_subplots.png"
)  # per-technology subplot figure

EFFICIENCY_ASSUMPTIONS_CSV = (
    EFFICIENCY_PARAM_DIR / "efficiency_parameter_assumption.csv"
)  # raw inputs (%/yr per stage)
EFFICIENCY_TABLE_DIR = TABLES_DIR / "efficiency_improvements"
ANNUAL_EFFICIENCY_CSV = (
    EFFICIENCY_TABLE_DIR / "annual_efficiency_improvements.csv"
)  # annual 2025-2050 cumulative improvements
EFFICIENCY_FIG_DIR = PROJECTIONS_FIG_DIR / "efficiency_improvements"
EFFICIENCY_FIG = EFFICIENCY_FIG_DIR / "annual_efficiency_improvements.png"  # all series combined
EFFICIENCY_FIG_SUBPLOTS = (
    EFFICIENCY_FIG_DIR / "annual_efficiency_improvements_subplots.png"
)  # one subplot per parameter and stage

ORE_GRADE_CSV = (
    ORE_GRADE_PARAM_DIR / "scenario_production_ore_grade_average.csv"
)  # ore-grade decline scenarios (external)
ORE_GRADE_HISTORIC_CSV = (
    ORE_GRADE_PARAM_DIR / "weighted_ore_grade_summary.csv"
)  # historic weighted-average ore grades (external)

# Parameter-effects figures (05b): 2050 relative change per parameter, impact category and case,
# across all production routes (see utils/plot_style.py for the parameter grouping/order, colours
# and thresholds). Two views of the same underlying data:
#   - plot_parameter_effects: per-route detail, one small-multiple panel per parameter.
#   - plot_parameter_effects_tornado: one compact grouped-bar figure, all parameters at once.
PARAMETER_EFFECTS_FIG = PARAMETER_EFFECTS_FIG_DIR / "parameter_effects_2050_by_impact_category.png"
PARAMETER_EFFECTS_TORNADO_FIG = PARAMETER_EFFECTS_FIG_DIR / "parameter_effects_2050_tornado.png"
OVERVIEW_FIG = (
    PROJECTIONS_FIG_DIR / "overview_parameter_projections.png"
)  # combined diffusion + efficiency + ore-grade figure


def contribution_fig_dir(category_abbrev: str) -> Path:
    """Folder of one impact category's contribution-over-time figures (05b).

    It holds the selected-routes figure; its ``all/`` subfolder holds one figure per commodity.

    Args:
        category_abbrev: Impact-category abbreviation, e.g. "CC" (see plot_style.IMPACT_CATEGORY_ABBREV).

    Returns:
        Path of the category folder.
    """
    return CONTRIBUTION_OVER_TIME_FIG_DIR / category_abbrev


# --------------------------------------------------------------------------------------------
# Brightway project and databases
# --------------------------------------------------------------------------------------------
PROJECT_NAME = "simpl_minerals_analysis_v7"

ECOINVENT_DB = "ecoinvent-3.10.1-cutoff"
BIOSPHERE_DB = "biosphere3"

# Premise background superstructure database (notebook 1) and the scenarios it contains.
BG_DB = "superstructure_test"
PREMISE_SCENARIOS = [
    {"model": "remind", "pathway": "SSP2-NDC", "year": 2025},
    {"model": "remind", "pathway": "SSP2-NDC", "year": 2030},
    {"model": "remind", "pathway": "SSP2-NDC", "year": 2035},
    {"model": "remind", "pathway": "SSP2-NDC", "year": 2040},
    {"model": "remind", "pathway": "SSP2-NDC", "year": 2045},
    {"model": "remind", "pathway": "SSP2-NDC", "year": 2050},
    {"model": "remind", "pathway": "SSP2-PkBudg650", "year": 2050},
]
# Background scenario column names as premise writes them into the background SDF.
BG_SCENARIOS = [f"{s['model']} - {s['pathway']} - {s['year']}" for s in PREMISE_SCENARIOS]

# Lookup to build a BG_SCENARIOS-style string from a (pathway, year) pair.
_BG_SCENARIO_BY_PATHWAY_YEAR = {
    (s["pathway"], s["year"]): f"{s['model']} - {s['pathway']} - {s['year']}" for s in PREMISE_SCENARIOS
}

# Foreground: inventories connected to BG_DB (notebook 2), and the superstructure base
# written by the parametrization run (notebook 3, holds the functional units).
FG_DB_PREFIX = "mineral_lcis"
FG_DB = f"{FG_DB_PREFIX}_{BG_DB}"  # "mineral_lcis_superstructure_test"
SUPERSTRUCTURE_DB = f"{FG_DB}_superstructure"  # base database used for the LCA

# --------------------------------------------------------------------------------------------
# Foreground parameter scenarios (columns of data/parameters/parameter_assumptions.xlsx,
# sheet "parameters") and their background pairings (notebook 4, step 2).
# --------------------------------------------------------------------------------------------
# Single-technology-lever scenarios: defined at 2050 only, three variants (low/med/high) each,
# paired with the SSP2-NDC 2050 background scenario.
SINGLE_LEVER_TECHS = [
    "mine electrification",
    "equipment electrification",
    "low T heat electrification",
    "high T heat via H2",
    "tailings bioleaching",
    "tailings backfilling",
    "energy efficiency",
    "material efficiency",
    "recovery efficiency",
    "water circularity",
    "water source",
    "biobased reductant",
    "on-site renewable energy",
    "H2 plasma reduction FeNi",
    "Low consumable anode use",
]
FG_SCENARIOS_SINGLE_LEVER_2050 = [
    f"{tech} 2050 ({variant})" for tech in SINGLE_LEVER_TECHS for variant in ("low", "med", "high")
]

# Pathway-of-ambition scenarios: "ore grade" and "all parameters", three variants (low/med/high)
# per year (2025-2050), each year matched with the SSP2-NDC background scenario of that year.
PA_CATEGORIES = ["ore grade", "all parameters"]
FG_SCENARIOS_PA_BY_YEAR = {
    year: [
        f"{category} {year} ({variant})" for category in PA_CATEGORIES for variant in ("low", "med", "high")
    ]
    for year in (2025, 2030, 2035, 2040, 2045, 2050)
}

# Full list of foreground parameter scenario names (matches the columns of the parameter
# assumptions Excel file, minus "parameters"/"location"/"description"/"default").
FG_SCENARIOS = FG_SCENARIOS_SINGLE_LEVER_2050 + [fg for fgs in FG_SCENARIOS_PA_BY_YEAR.values() for fg in fgs]

# Explicit (background, foreground) combinations for the superstructure LCA (notebook 4,
# step 2): every foreground scenario is paired with the SSP2-NDC background scenario of the
# same year (the single-lever scenarios only exist at 2050). Every background scenario that is
# actually used also gets a (background, None) baseline row.
SCENARIO_COMBINATIONS = []
for _s in PREMISE_SCENARIOS:
    if _s["pathway"] != "SSP2-NDC":
        continue
    _bg = _BG_SCENARIO_BY_PATHWAY_YEAR[(_s["pathway"], _s["year"])]
    _fgs = list(FG_SCENARIOS_PA_BY_YEAR.get(_s["year"], []))
    if _s["year"] == 2050:
        _fgs += FG_SCENARIOS_SINGLE_LEVER_2050
    if not _fgs:
        continue
    SCENARIO_COMBINATIONS.append((_bg, None)) # This adds an empty scenario, i.e., the background
                                            # scenario without any foreground scenario.
    SCENARIO_COMBINATIONS.extend((_bg, fg) for fg in _fgs)
del _s, _bg, _fgs

# --------------------------------------------------------------------------------------------
# Scenario difference files and result files
# --------------------------------------------------------------------------------------------
FG_SDF = SDF_DIR / f"{FG_DB}_scenario_difference_file.csv"  # written by notebook 3
BG_SDF = SDF_DIR / f"scenario_diff_{BG_DB}.csv"  # premise output (notebook 1)

RESULTS_TOTAL_CSV = LCA_RESULTS_DIR / "superstructure_bg_fg_lca_results.csv"
RESULTS_CONTRIB_PARQUET = (
    LCA_RESULTS_DIR / "superstructure_bg_fg_contributions.parquet"
)  # first-tier contributions (see utils/superstructure_lca.py)

# --------------------------------------------------------------------------------------------
# Functional units and impact assessment methods
# --------------------------------------------------------------------------------------------
# (activity name, reference product) pairs -- the pair, not the name alone, is what
# run_superstructure_lca_combined resolves against the foreground database, since a handful of
# dataset names in data/inventories_Lai_et_al_2026/market_activity_names.yml are shared by two
# genuinely different activities (e.g. a multi-output mine allocated once per output metal) and
# only the (name, reference product) pair disambiguates them. See analysis/utils/superstructure_lca.py.
FUNCTIONAL_UNITS = [
    ("Aluminium (Al) global market", "Al ingot"),
    ("Gold (Au) global market", "Refined Au"),
    ("Cobalt (Co) global market", "Co commodities"),
    ("Copper (Cu) global market", "Cu cathode"),
    ("Lithium (Li) global market", "Li commodities"),
    ("Nickel (Ni) global market", "Ni commodities"),
    ("Lead (Pb) global market", "Refined Pb"),
    ("Zinc (Zn) global market", "Zn commodities"),
    ("Graphite (C) global market", "Battery-grade graphite"),
]
# Plain names, for filtering/display against the "functional_unit" column of the results CSVs,
# which is written as a name -- qualified with the reference product only for the rare functional
# unit whose name is not unique among those actually run (see superstructure_lca.py).
FUNCTIONAL_UNIT_NAMES = [name for name, _ in FUNCTIONAL_UNITS]

# Production routes compared in the route-level contribution figure (notebook 05b), two per
# commodity (left panel first). Each entry is identified exactly as in
# data/inventories_Lai_et_al_2026/market_activity_names.yml: ``market`` is the top-level key and
# (``name``, ``reference_product``) is the entry in that market's ``names`` list. The reference
# product is only used for matching (some names are shared, e.g. the Pb/Zn mine) and is not shown
# in the figure. ``label`` is the short panel title ("\n" sets the line break; ~18 characters per
# line fit a panel).
FUS_CONTRIBUTION = [
    {
        "market": "Lithium (Li) global market",
        "name": "Li2CO3 production in Chile/Salar de Atacama",
        "reference_product": "Battery-grade Li2CO3",
        "label": "Brine,\nAtacama (CL)",
    },
    {
        "market": "Lithium (Li) global market",
        "name": "Spodumene ore mining in Australia/Greenbushes and Li2CO3 production in China/Shehong",
        "reference_product": "Battery-grade Li2CO3",
        "label": "Spodumene,\nAU → CN",
    },
    {
        "market": "Aluminium (Al) global market",
        "name": "Bauxite mining and Al ingot production in China",
        "reference_product": "Al ingot",
        "label": "Primary, CN",
    },
    {
        "market": "Aluminium (Al) global market",
        "name": "Al production in China through Al scraps recycling",
        "reference_product": "Al ingot",
        "label": "Scrap recycling,\nCN",
    },
    {
        "market": "Cobalt (Co) global market",
        "name": "Cu/Co ore mining in DRC and Co production",
        "reference_product": "Co metal",
        "label": "Co metal, DRC",
    },
    {
        "market": "Cobalt (Co) global market",
        "name": "Cu/Co ore mining in DRC and CoSO4 production in China/Tongxiang",
        "reference_product": "CoSO4",
        "label": "CoSO$_4$,\nDRC → CN",
    },
    {
        "market": "Nickel (Ni) global market",
        "name": "Laterite ore mining and NPI production in Indonesia through Blast Furnace Smelting",
        "reference_product": "NPI",
        "label": "NPI, BF\nsmelting (ID)",
    },
    {
        "market": "Nickel (Ni) global market",
        "name": "Laterite ore mining and NiO production in Indonesia through RKEF",
        "reference_product": "NiO",
        "label": "NiO, RKEF (ID)",
    },
    {
        "market": "Copper (Cu) global market",
        "name": "Cu ore mining and Cu production in China/Anhui/Jiangxi through Pyrometallurgy",
        "reference_product": "Cu cathode",
        "label": "Pyrometallurgy,\nCN",
    },
    {
        "market": "Copper (Cu) global market",
        "name": "Cu ore mining and Cu production in Chile through Hydrometallurgy",
        "reference_product": "Cu cathode",
        "label": "Hydrometallurgy,\nCL",
    },
    {
        "market": "Zinc (Zn) global market",
        "name": "Zn ore mining and Zn production in China through Smelting",
        "reference_product": "Refined Zn",
        "label": "Zn ore +\nrefining, CN",
    },
    {
        "market": "Zinc (Zn) global market",
        "name": "Pb/Zn ore mining and Pb/Zn production in Canada/Peru/Chile/the US",
        "reference_product": "Refined Zn",
        "label": "Pb/Zn ore +\nrefining, Americas",
    },
    {
        "market": "Gold (Au) global market",
        "name": "Au ore mining and Au production in China/Qinghai",
        "reference_product": "Refined Au",
        "label": "Au ore + refining,\nQinghai (CN)",
    },
    {
        "market": "Gold (Au) global market",
        "name": "Au ore mining and Au production in Australia",
        "reference_product": "Refined Au",
        "label": "Au ore +\nrefining, AU",
    },
    {
        "market": "Lead (Pb) global market",
        "name": "Pb recovery from Zn ore mining and Zn production in China through Smelting",
        "reference_product": "Refined Pb",
        "label": "Zn smelting\nby-product, CN",
    },
    {
        "market": "Lead (Pb) global market",
        "name": "Pb production in China/Anhui through Pb scraps recycling",
        "reference_product": "Refined Pb",
        "label": "Scrap recycling,\nCN",
    },
    {
        "market": "Graphite (C) global market",
        "name": "Synthetic graphite production in China",
        "reference_product": "Battery-grade graphite",
        "label": "Synthetic, CN",
    },
    {
        "market": "Graphite (C) global market",
        "name": "Graphite ore mining in China/Heilongjiang and natural graphite production in China/Shandong",
        "reference_product": "Battery-grade graphite",
        "label": "Natural, CN",
    },
]
# Commodity (market) layout of the route-level contribution figure: each cell holds that market's
# two FUS_CONTRIBUTION routes side by side.
CONTRIBUTION_COMMODITY_GRID = [
    ["Aluminium (Al) global market", "Nickel (Ni) global market", "Graphite (C) global market"],
    ["Copper (Cu) global market", "Lead (Pb) global market", "Zinc (Zn) global market"],
    ["Gold (Au) global market", "Cobalt (Co) global market", "Lithium (Li) global market"],
]

# This order sets the colour ramp, line widths and draw order in the result plots. The tuples
# must match the method names registered in the Brightway project exactly -- run_superstructure_lca
# raises if one is not found.
METHODS = [
    ("IPCC 2021", "climate change", "GWP 100a, incl. H and bio CO2"),
    ("ecoinvent-3.10.1", "EF v3.1", "land use", "soil quality index"),
    (
        "ecoinvent-3.10.1",
        "EF v3.1",
        "water use",
        "user deprivation potential (deprivation-weighted water consumption)",
    ),
    (
        "ecoinvent-3.10.1",
        "EF v3.1",
        "ecotoxicity: freshwater",
        "comparative toxic unit for ecosystems (CTUe)",
    ),
    ("ecoinvent-3.10.1", "EF v3.1", "acidification", "accumulated exceedance (AE)"),
]
