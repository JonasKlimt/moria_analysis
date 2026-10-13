"""Central configuration of the pipeline: paths, Brightway names, scenarios, functional units, methods.

Every notebook and util module imports it as ``cfg``.
"""

from pathlib import Path

# --------------------------------------------------------------------------------------------
# Repository layout
# --------------------------------------------------------------------------------------------
ANALYSIS_DIR = Path(__file__).resolve().parent
REPO_ROOT = ANALYSIS_DIR.parent

# Data folders
DATA_DIR = REPO_ROOT / "data"
INVENTORY_DIR = DATA_DIR / "inventories_Lai_et_al_2026"
MARKET_ACTIVITY_NAMES_YML = INVENTORY_DIR / "market_activity_names.yml"
PARAMETER_DIR = DATA_DIR / "parameters"
PARAMETER_EXCEL = PARAMETER_DIR / "parameter_assumptions.xlsx"

# Assumption tables feeding the parameter projections, grouped by parameter family.
DIFFUSION_PARAM_DIR = PARAMETER_DIR / "technology_diffusion_assumptions"
EFFICIENCY_PARAM_DIR = PARAMETER_DIR / "efficiency_assumptions"
ORE_GRADE_PARAM_DIR = PARAMETER_DIR / "ore_grade_assumptions"

# Export folders
EXPORT_DIR = ANALYSIS_DIR / "export"  # premise outputs (logs, reports, SDFs)
SDF_DIR = EXPORT_DIR / "scenario diff files"  # this is where premise stores SDFs

# Result folders
RESULTS_DIR = REPO_ROOT / "results"
FIGURES_DIR = RESULTS_DIR / "figures"
TABLES_DIR = RESULTS_DIR / "tables"
LCA_RESULTS_DIR = TABLES_DIR / "lca_results"

# Figure subfolders
PARAMETER_EFFECTS_FIG_DIR = FIGURES_DIR / "parameter_effects"  # total relative scores per parameter
CONTRIBUTION_OVER_TIME_FIG_DIR = FIGURES_DIR / "contribution_over_time"  # first-tier contributions
PROJECTIONS_FIG_DIR = FIGURES_DIR / "parameter_projections"  # parameter projections
# Figure names
PARAMETER_EFFECTS_FIG = PARAMETER_EFFECTS_FIG_DIR / "parameter_effects_2050_by_impact_category.png"
CONTRIBUTION_DETAIL_FIG = CONTRIBUTION_OVER_TIME_FIG_DIR / "route_contribution_detail_categories.png"
OVERVIEW_FIG = (PROJECTIONS_FIG_DIR / "overview_parameter_projections.png")

# Technology diffusion assumptions and projections
DIFFUSION_SI_EXCEL = DIFFUSION_PARAM_DIR / "SI2_parameter_assumptions.xlsx"
DIFFUSION_SI_SHEET = "S2.2 Parameter scenarios"
DIFFUSION_RATES_CSV =DIFFUSION_PARAM_DIR / "technology_diffusion_rates.csv"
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

# Efficiency assumptions and projections
EFFICIENCY_ASSUMPTIONS_CSV = EFFICIENCY_PARAM_DIR / "efficiency_parameter_assumption.csv"
EFFICIENCY_TABLE_DIR = TABLES_DIR / "efficiency_improvements"
ANNUAL_EFFICIENCY_CSV = EFFICIENCY_TABLE_DIR / "annual_efficiency_improvements.csv"

# Ore grade assumptions and projections
ORE_GRADE_CSV = (ORE_GRADE_PARAM_DIR / "scenario_production_ore_grade_average.csv") 
ORE_GRADE_HISTORIC_CSV = (ORE_GRADE_PARAM_DIR / "weighted_ore_grade_summary.csv")


def contribution_fig_dir(category_abbrev: str) -> Path:
    """Folder of one impact category's contribution-over-time figures (05).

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
# Background scenario column names as premise writes them into the background SDF, by (pathway, year).
_BG_SCENARIO_BY_PATHWAY_YEAR = {
    (s["pathway"], s["year"]): f"{s['model']} - {s['pathway']} - {s['year']}" for s in PREMISE_SCENARIOS
}

# Foreground: inventories connected to BG_DB + superstructure db
FG_DB_PREFIX = "mineral_lcis"
FG_DB = f"{FG_DB_PREFIX}_{BG_DB}"  # "mineral_lcis_superstructure_test"
SUPERSTRUCTURE_DB = f"{FG_DB}_superstructure"  # base database used for the LCA

# --------------------------------------------------------------------------------------------
# Foreground parameter scenarios
# --------------------------------------------------------------------------------------------
# Single-technology-lever scenarios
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

# Explicit (background, foreground) combinations for the superstructure LCA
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
    SCENARIO_COMBINATIONS.append((_bg, None))  # This adds an empty scenario, i.e., the background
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

# Production routes compared in the route-level contribution figure
FUS_CONTRIBUTION = [
    {
        "market": "Lithium (Li) global market",
        "name": "Li2CO3 production in Chile/Salar de Atacama",
        "reference_product": "Battery-grade Li2CO3",
        "label": "Brine, Atacama\nChile",
    },
    {
        "market": "Lithium (Li) global market",
        "name": "Spodumene ore mining in Australia/Greenbushes and Li2CO3 production in China/Shehong",
        "reference_product": "Battery-grade Li2CO3",
        "label": "Spodumene,\nAustralia → China",
    },
    {
        "market": "Aluminium (Al) global market",
        "name": "Bauxite mining and Al ingot production in China",
        "reference_product": "Al ingot",
        "label": "Mining and Al\nproduction, China",
    },
    {
        "market": "Aluminium (Al) global market",
        "name": "Bauxite mining and Al ingot production in Oceania",
        "reference_product": "Al ingot",
        "label": "Mining and Al\nproduction, Oceania",
    },
    {
        "market": "Cobalt (Co) global market",
        "name": "Co recovery from sulfide ore mining and Ni class 1 production in Australia through Flash Smelting",
        "reference_product": "Co",
        "label": "Co from Ni flash\nsmelting, Australia",
    },
    {
        "market": "Cobalt (Co) global market",
        "name": "Cu/Co ore mining in DRC and CoSO4 production in China/Tongxiang",
        "reference_product": "CoSO4",
        "label": "CoSO$_4$,\nDRC → China",
    },
    {
        "market": "Nickel (Ni) global market",
        "name": "Laterite ore mining and NPI production in Indonesia through Blast Furnace Smelting",
        "reference_product": "NPI",
        "label": "NPI, BF smelting\nIndonesia",
    },
    {
        "market": "Nickel (Ni) global market",
        "name": "Laterite ore mining and NiO production in Indonesia through RKEF",
        "reference_product": "NiO",
        "label": "NiO, RKEF\nIndonesia",
    },
    {
        "market": "Copper (Cu) global market",
        "name": "Cu ore mining and Cu production in China/Anhui/Jiangxi through Pyrometallurgy",
        "reference_product": "Cu cathode",
        "label": "Pyrometallurgy,\nChina",
    },
    {
        "market": "Copper (Cu) global market",
        "name": "Cu ore mining and Cu production in Chile through Hydrometallurgy",
        "reference_product": "Cu cathode",
        "label": "Hydrometallurgy,\nChile",
    },
    {
        "market": "Zinc (Zn) global market",
        "name": "Zn ore mining and Zn production in China through Smelting",
        "reference_product": "Refined Zn",
        "label": "Zn ore + refining,\nChina",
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
        "label": "Au ore + refining,\nChina",
    },
    {
        "market": "Gold (Au) global market",
        "name": "Au ore mining and Au production in Australia",
        "reference_product": "Refined Au",
        "label": "Au ore + refining,\nAustralia",
    },
    {
        "market": "Lead (Pb) global market",
        "name": "Pb recovery from Zn ore mining and Zn production in China through Smelting",
        "reference_product": "Refined Pb",
        "label": "Zn smelting\nby-product, China",
    },
    {
        "market": "Lead (Pb) global market",
        "name": "Pb recovery from Cu ore mining in Sweden/Aitik and Cu production in Sweden/Rönnskärsverken",
        "reference_product": "Refined Pb",
        "label": "Cu mining,\nby-product, Sweden",
    },
    {
        "market": "Graphite (C) global market",
        "name": "Synthetic graphite production in China",
        "reference_product": "Battery-grade graphite",
        "label": "Synthetic,\nChina",
    },
    {
        "market": "Graphite (C) global market",
        "name": "Graphite ore mining in China/Heilongjiang and natural graphite production in China/Shandong",
        "reference_product": "Battery-grade graphite",
        "label": "Natural,\nChina",
    },
]
# Single-column detail figure: four FUS_CONTRIBUTION routes, each for one impact category (panel order)
FUS_CONTRIBUTION_DETAIL = [
    {
        "name": "Spodumene ore mining in Australia/Greenbushes and Li2CO3 production in China/Shehong",
        "reference_product": "Battery-grade Li2CO3",
        "impact_category": "land use",
    },
    {
        "name": "Cu/Co ore mining in DRC and CoSO4 production in China/Tongxiang",
        "reference_product": "CoSO4",
        "impact_category": "resources",
    },
    {
        "name": "Laterite ore mining and NiO production in Indonesia through RKEF",
        "reference_product": "NiO",
        "impact_category": "acidification",
    },
    {
        "name": "Pb recovery from Zn ore mining and Zn production in China through Smelting",
        "reference_product": "Refined Pb",
        "impact_category": "ecotoxicity: freshwater",
    },
]
# Commodity (market) layout of the route-level contribution figure
CONTRIBUTION_COMMODITY_GRID = [
    ["Aluminium (Al) global market", "Nickel (Ni) global market", "Graphite (C) global market"],
    ["Copper (Cu) global market", "Lead (Pb) global market", "Zinc (Zn) global market"],
    ["Gold (Au) global market", "Cobalt (Co) global market", "Lithium (Li) global market"],
]

# Selected impact assessment methods
METHODS = [
    (
        "IPCC 2021",
        "climate change",
        "GWP 100a, incl. H and bio CO2",
    ),
    (
        "ecoinvent-3.10.1",
        "EF v3.1",
        "land use",
        "soil quality index",
    ),
    (
        "ecoinvent-3.10.1",
        "Inventory results and indicators",
        "resources",
        "total water extraction",
    ),
    (
        "ecoinvent-3.10.1",
        "EF v3.1",
        "ecotoxicity: freshwater",
        "comparative toxic unit for ecosystems (CTUe)",
    ),
    (
        "ecoinvent-3.10.1",
        "EF v3.1",
        "acidification",
        "accumulated exceedance (AE)",
    ),
]
