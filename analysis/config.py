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
INVENTORY_DIR = DATA_DIR / "inventories_Lai_et_al_2025"
MARKET_ACTIVITY_NAMES_YML = INVENTORY_DIR / "market_activity_names.yml"
PARAMETER_DIR = DATA_DIR / "parameters"
PARAMETER_EXCEL = PARAMETER_DIR / "parameter_assumptions.xlsx"

DIFFUSION_PARAM_DIR = PARAMETER_DIR / "technology_diffusion_assumptions"

# Export folders
EXPORT_DIR = ANALYSIS_DIR / "export"  # premise outputs (logs, reports, SDFs)
SDF_DIR = EXPORT_DIR / "scenario diff files"  # this is where premise stores SDFs

# Inventory correction (notebook 02, step 5): rules are tracked, the logs are gitignored
INVENTORY_CORRECTION_DIR = ANALYSIS_DIR / "utils" / "inventory_correction"
EXCHANGES_TO_CHECK_YML = INVENTORY_CORRECTION_DIR / "exchanges_to_check.yml"
FUEL_SUBSTITUTION_LOG_CSV = INVENTORY_CORRECTION_DIR / "fuel_substitution_log.csv"
WASTE_INFLOW_LOG_CSV = INVENTORY_CORRECTION_DIR / "waste_inflow_log.csv"

# Background pathways: the main one that the foreground parameter scenarios are matched with (one background
# per year), and a second one of the same model for the sensitivity analysis.
MAIN_BG_MODEL = "tiam-ucl"
MAIN_BG_PATHWAY = "SSP2-RCP45"
SENSITIVITY_BG_PATHWAY = "SSP2-RCP26"


def pathway_tag(pathway: str, model: str = MAIN_BG_MODEL) -> str:
    """Folder- and file-name tag of a background pathway.

    Args:
        pathway: Pathway name, e.g. "SSP2-RCP45".
        model: IAM name.

    Returns:
        Model and pathway in lower case without dashes, e.g. "tiamuclssp2rcp45".
    """
    return f"{model}{pathway}".replace("-", "").lower()


# Result folders
RESULTS_DIR = REPO_ROOT / "results"
FIGURES_DIR = RESULTS_DIR / "figures"
TABLES_DIR = RESULTS_DIR / "tables"
LCA_RESULTS_DIR = TABLES_DIR / "lca_results"

# Figure subfolders
PARAMETER_EFFECTS_FIG_DIR = (
    FIGURES_DIR / f"parameter_effects_{pathway_tag(MAIN_BG_PATHWAY)}"
)  # total relative scores per parameter
CONTRIBUTION_OVER_TIME_FIG_DIR = (
    FIGURES_DIR / f"contribution_over_time_{pathway_tag(MAIN_BG_PATHWAY)}"
)  # first-tier contributions
CONTRIBUTION_SCALED_FIG_DIR = (
    FIGURES_DIR / f"contribution_over_time_{pathway_tag(MAIN_BG_PATHWAY)}_scaled_to_100"
)  # same figures, every year scaled to 100 %
PARAMETER_EFFECTS_SENSITIVITY_FIG_DIR = (
    FIGURES_DIR / f"parameter_effects_sensitivity_analysis_{pathway_tag(SENSITIVITY_BG_PATHWAY)}"
)  # same as PARAMETER_EFFECTS_FIG_DIR, for the sensitivity background
PROJECTIONS_FIG_DIR = FIGURES_DIR / "parameter_projections"  # parameter projections
# Figure names
PARAMETER_EFFECTS_FIG = PARAMETER_EFFECTS_FIG_DIR / "parameter_effects_2050_by_impact_category.png"
PARAMETER_EFFECTS_HEATMAP_DIR = PARAMETER_EFFECTS_FIG_DIR / "heatmaps"  # route x parameter heat maps
PARAMETER_EFFECTS_SENSITIVITY_FIG = PARAMETER_EFFECTS_SENSITIVITY_FIG_DIR / PARAMETER_EFFECTS_FIG.name
PARAMETER_EFFECTS_SENSITIVITY_HEATMAP_DIR = PARAMETER_EFFECTS_SENSITIVITY_FIG_DIR / "heatmaps"
CONTRIBUTION_DETAIL_FIG = CONTRIBUTION_OVER_TIME_FIG_DIR / "route_contribution_detail_categories.png"
CONTRIBUTION_DETAIL_SCALED_FIG = CONTRIBUTION_SCALED_FIG_DIR / CONTRIBUTION_DETAIL_FIG.name
EFFICIENCY_PROJECTIONS_FIG = PROJECTIONS_FIG_DIR / "efficiency_projections.png"
PARAMETER_PROJECTIONS_FIG = PROJECTIONS_FIG_DIR / "parameter_projections.png"

# Technology diffusion assumptions (the SI excel is the source of the diffusion rows of PARAMETER_EXCEL)
DIFFUSION_SI_EXCEL = DIFFUSION_PARAM_DIR / "SI2_parameter_assumptions.xlsx"
DIFFUSION_SI_SHEET = "S2.2 Parameter scenarios"
DIFFUSION_TECHNOLOGIES = {
    "MINE ELECTRIFICATION": ("mine electrification", "mine electrification"),
    "ELECTRIFICATION OF EQUIPMENT": ("electrification of equipment", "equipment electrification"),
    "LOW TEMPERATURE HEAT ELECTRIFICATION": ("low T heat electrification", "low T heat electrification"),
    "HIGH TEMPERATURE HEAT VIA HYDROGEN": ("high T heat generation via H2", "high T heat via H2"),
    "STEAM VIA HIGH TEMPERATUR HEAT PUMP": ("steam via heat pump", "steam via heat pump"),  # typo as in SI
    "ON-SITE RENEWABLE ENERGY": ("on-site renewable electricity", "on-site renewable electricity"),
    "BIOBASED REDUCTANT": ("biobased reductant", "biobased reductant"),
    "TAILINGS BIOLEACHING": ("tailings bioleaching", "tailings bioleaching"),
    "TAILINGS BACKFILLING": ("tailings backfilling", "tailings backfilling"),
    "WATER CIRCULARITY": ("water circularity", "water circularity"),
    "WATER SOURCE": ("water source", "water source"),
    "HYDROGEN PLASMA REDUCTION FOR FeNI PRODUCTION": ("H2 plasma reduction FeNi", "H2 plasma reduction FeNi"),
    "LOW CONSUMABLE ANODE FOR Al PRODUCTION": ("low consumable anode use", "Low consumable anode use"),
}


def contribution_fig_dir(category_abbrev: str, scaled: bool = False) -> Path:
    """Folder of one impact category's contribution-over-time figures (05).

    It holds the selected-routes figure; its ``all/`` subfolder holds one figure per commodity.

    Args:
        category_abbrev: Impact-category abbreviation, e.g. "CC" (see plot_style.IMPACT_CATEGORY_ABBREV).
        scaled: Folder of the figures scaled to 100 % per year instead of the absolute ones.

    Returns:
        Path of the category folder.
    """
    base = CONTRIBUTION_SCALED_FIG_DIR if scaled else CONTRIBUTION_OVER_TIME_FIG_DIR
    return base / category_abbrev


def heatmap_fig_path(category_abbrev: str, heatmap_dir: Path | None = None, case: str = "med") -> Path:
    """File of one impact category's route x parameter heat map (05).

    Args:
        category_abbrev: Impact-category abbreviation, e.g. "CC" (see plot_style.IMPACT_CATEGORY_ABBREV).
        heatmap_dir: Folder of the heat maps; defaults to ``PARAMETER_EFFECTS_HEATMAP_DIR``.
        case: Ambition case ("low", "med" or "high"); each case has its own subfolder.

    Returns:
        Path of the PNG.
    """
    heatmap_dir = heatmap_dir or PARAMETER_EFFECTS_HEATMAP_DIR
    return heatmap_dir / case / f"parameter_effects_2050_routes_heatmap_{category_abbrev}.png"


# --------------------------------------------------------------------------------------------
# Brightway project and databases
# --------------------------------------------------------------------------------------------
PROJECT_NAME = "moria_results"

ECOINVENT_DB = "ecoinvent-3.10.1-cutoff"
BIOSPHERE_DB = "biosphere3"

# Premise background superstructure database (notebook 1) and the scenarios it contains.
# TODO: the name says RCP45, but the database also holds the RCP26 sensitivity scenarios. Rename it to a
# pathway-neutral name; that renames FG_DB, SUPERSTRUCTURE_DB and both SDFs and needs a full re-run of 01-04.
BG_DB = "ecoinvent3.10.1_tiamucl_SSP2RCP45_26"
PREMISE_SCENARIOS = [
    {"model": "tiam-ucl", "pathway": "SSP2-RCP45", "year": 2025},
    {"model": "tiam-ucl", "pathway": "SSP2-RCP45", "year": 2030},
    {"model": "tiam-ucl", "pathway": "SSP2-RCP45", "year": 2035},
    {"model": "tiam-ucl", "pathway": "SSP2-RCP45", "year": 2040},
    {"model": "tiam-ucl", "pathway": "SSP2-RCP45", "year": 2045},
    {"model": "tiam-ucl", "pathway": "SSP2-RCP45", "year": 2050},
    # sensitivity analysis: second pathway (SENSITIVITY_BG_PATHWAY)
    {"model": "tiam-ucl", "pathway": "SSP2-RCP26", "year": 2025},
    {"model": "tiam-ucl", "pathway": "SSP2-RCP26", "year": 2050},
]


def bg_scenario_by_year(pathway: str) -> dict[int, str]:
    """Background scenario column names of one pathway, by year.

    Args:
        pathway: Pathway name, e.g. "SSP2-RCP45"; the model is ``MAIN_BG_MODEL``.

    Returns:
        "<model> - <pathway> - <year>" per year, as premise writes them into the background SDF; empty if
        ``PREMISE_SCENARIOS`` has no scenario of the pathway.
    """
    return {
        s["year"]: f"{s['model']} - {s['pathway']} - {s['year']}"
        for s in PREMISE_SCENARIOS
        if (s["model"], s["pathway"]) == (MAIN_BG_MODEL, pathway)
    }


BG_SCENARIO_BY_YEAR = bg_scenario_by_year(MAIN_BG_PATHWAY)
SENSITIVITY_BG_SCENARIO_BY_YEAR = bg_scenario_by_year(SENSITIVITY_BG_PATHWAY)

# Foreground: inventories connected to BG_DB + superstructure db
FG_DB_PREFIX = "mineral_lcis"
FG_DB = f"{FG_DB_PREFIX}_{BG_DB}"  # "mineral_lcis_superstructure_test"
SUPERSTRUCTURE_DB = f"{FG_DB}_superstructure"  # base database used for the LCA; name fixed by moria

# --------------------------------------------------------------------------------------------
# Foreground parameter scenarios
# --------------------------------------------------------------------------------------------
# Single-technology-lever scenarios
SINGLE_LEVER_TECHS = [
    "mine electrification",
    "equipment electrification",
    "low T heat electrification",
    "high T heat via H2",
    "steam via heat pump",
    "tailings bioleaching",
    "tailings backfilling",
    "energy efficiency",
    "material efficiency",
    "recovery efficiency",
    "water circularity",
    "water source",
    "biobased reductant",
    "on-site renewable electricity",
    "H2 plasma reduction FeNi",
    "Low consumable anode use",
]
FG_SCENARIOS_SINGLE_LEVER_2050 = [
    f"{tech} 2050 ({variant})" for tech in SINGLE_LEVER_TECHS for variant in ("low", "med", "high")
]

# Pathway-of-ambition scenarios: "ore grade" and "all parameters", three variants (low/med/high)
# per year (2025-2050), each year matched with the background scenario of the main pathway of that year.
PA_CATEGORIES = ["ore grade", "all parameters"]
FG_SCENARIOS_PA_BY_YEAR = {
    year: [
        f"{category} {year} ({variant})" for category in PA_CATEGORIES for variant in ("low", "med", "high")
    ]
    for year in (2025, 2030, 2035, 2040, 2045, 2050)
}


def scenario_combinations(bg_by_year: dict[int, str]) -> list[tuple[str, str | None]]:
    """Explicit (background, foreground) combinations for the superstructure LCA.

    Each year's background is run alone (foreground ``None``) and with the pathway-of-ambition scenarios of
    that year; 2050 adds the single-lever scenarios. Years without foreground scenarios are skipped.

    Args:
        bg_by_year: Background scenario column name by year, e.g. ``BG_SCENARIO_BY_YEAR``.

    Returns:
        (background, foreground) pairs in year order.
    """
    combinations = []
    for year, bg in bg_by_year.items():
        fgs = list(FG_SCENARIOS_PA_BY_YEAR.get(year, []))
        if year == 2050:
            fgs += FG_SCENARIOS_SINGLE_LEVER_2050
        if not fgs:
            continue
        combinations.append((bg, None))  # the background scenario without any foreground scenario
        combinations.extend((bg, fg) for fg in fgs)
    return combinations


SCENARIO_COMBINATIONS = scenario_combinations(BG_SCENARIO_BY_YEAR)
SENSITIVITY_SCENARIO_COMBINATIONS = scenario_combinations(SENSITIVITY_BG_SCENARIO_BY_YEAR)

# --------------------------------------------------------------------------------------------
# Scenario difference files and result files
# --------------------------------------------------------------------------------------------
FG_SDF = SDF_DIR / f"{FG_DB}_scenario_difference_file.csv"  # written by notebook 3
BG_SDF = SDF_DIR / f"scenario_diff_{BG_DB}.csv"  # premise output (notebook 1)

RESULTS_TOTAL_CSV = LCA_RESULTS_DIR / "superstructure_bg_fg_lca_results.csv"
RESULTS_CONTRIB_PARQUET = (
    LCA_RESULTS_DIR / "superstructure_bg_fg_contributions.parquet"
)  # first-tier contributions (see utils/superstructure_lca.py)
SENSITIVITY_RESULTS_TOTAL_CSV = (
    LCA_RESULTS_DIR / f"superstructure_bg_fg_lca_results_{pathway_tag(SENSITIVITY_BG_PATHWAY)}.csv"
)  # scores of the sensitivity background (notebook 04), same schema as RESULTS_TOTAL_CSV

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
        "label": "Li$_2$CO$_3$, brine,\nAtacama, Chile",
    },
    {
        "market": "Lithium (Li) global market",
        "name": "Spodumene ore mining in Australia/Greenbushes and Li2CO3 production in China/Shehong",
        "reference_product": "Battery-grade Li2CO3",
        "label": "Li$_2$CO$_3$, spodumene,\nAustralia → China",
    },
    {
        "market": "Aluminium (Al) global market",
        "name": "Bauxite mining and Al ingot production in China",
        "reference_product": "Al ingot",
        "label": "Al ingot, bauxite,\nChina",
    },
    {
        "market": "Aluminium (Al) global market",
        "name": "Bauxite mining and Al ingot production in Oceania",
        "reference_product": "Al ingot",
        "label": "Al ingot, bauxite,\nOceania",
    },
    {
        "market": "Cobalt (Co) global market",
        "name": "Co recovery from sulfide ore mining and Ni class 1 production in Australia through Flash Smelting",
        "reference_product": "Co",
        "label": "Co metal, Ni flash\nsmelting, Australia",
    },
    {
        "market": "Cobalt (Co) global market",
        "name": "Cu/Co ore mining in DRC and CoSO4 production in China/Tongxiang",
        "reference_product": "CoSO4",
        "label": "CoSO$_4$, Cu/Co ore,\nDRC → China",
    },
    {
        "market": "Nickel (Ni) global market",
        "name": "Laterite ore mining and NPI production in Indonesia through Blast Furnace Smelting",
        "reference_product": "NPI",
        "label": "NPI, BF smelting,\nIndonesia",
    },
    {
        "market": "Nickel (Ni) global market",
        "name": "Laterite ore mining and FeNi production in Colombia through RKEF",
        "reference_product": "FeNi",
        "label": "FeNi, RKEF,\nColombia",
    },
    {
        "market": "Copper (Cu) global market",
        "name": "Cu ore mining and Cu production in China/Anhui/Jiangxi through Pyrometallurgy",
        "reference_product": "Cu cathode",
        "label": "Cu cathode,\npyro, China",
    },
    {
        "market": "Copper (Cu) global market",
        "name": "Cu ore mining and Cu production in Chile through Hydrometallurgy",
        "reference_product": "Cu cathode",
        "label": "Cu cathode,\nhydro, Chile",
    },
    {
        "market": "Zinc (Zn) global market",
        "name": "Zn ore mining and Zn production in China through Smelting",
        "reference_product": "Refined Zn",
        "label": "Refined Zn,\nZn ore, China",
    },
    {
        "market": "Zinc (Zn) global market",
        "name": "Pb/Zn ore mining and Pb/Zn production in Canada/Peru/Chile/the US",
        "reference_product": "Refined Zn",
        "label": "Refined Zn, Pb/Zn\nore, Americas",
    },
    {
        "market": "Gold (Au) global market",
        "name": "Au ore mining and Au production in China/Qinghai",
        "reference_product": "Refined Au",
        "label": "Refined Au,\nAu ore, China",
    },
    {
        "market": "Gold (Au) global market",
        "name": "Au ore mining and Au production in Australia",
        "reference_product": "Refined Au",
        "label": "Refined Au,\nAu ore, Australia",
    },
    {
        "market": "Lead (Pb) global market",
        "name": "Pb recovery from Zn ore mining and Zn production in China through Smelting",
        "reference_product": "Refined Pb",
        "label": "Refined Pb,\nZn ore, China",
    },
    {
        "market": "Lead (Pb) global market",
        "name": "Pb recovery from Cu ore mining in Sweden/Aitik and Cu production in Sweden/Rönnskärsverken",
        "reference_product": "Refined Pb",
        "label": "Refined Pb,\nCu ore, Sweden",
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
# Double-column detail figure: production routes are the columns (in order), impact categories the rows.
# Every route is drawn for every category; there are no commodity headers, so each label names the product.
FUS_CONTRIBUTION_DETAIL = [
    {
        "name": "Pb recovery from Zn ore mining and Zn production in China through Smelting",
        "reference_product": "Refined Pb",
        "label": "Refined Pb,\nZn ore, China",
    },
    {
        "name": "Laterite ore mining and FeNi production in Colombia through RKEF",
        "reference_product": "FeNi",
        "label": "FeNi, RKEF,\nColombia",
    },
    {
        "name": "Spodumene ore mining in Australia/Greenbushes and Li2CO3 production in China/Shehong",
        "reference_product": "Battery-grade Li2CO3",
        "label": "Li$_2$CO$_3$, spodumene,\nAustralia → China",
    },
    {
        "name": "Cu/Co ore mining in DRC and CoSO4 production in China/Tongxiang",
        "reference_product": "CoSO4",
        "label": "CoSO$_4$, Cu/Co ore,\nDRC → China",
    },
    {
        "name": "Pb/Zn ore mining and Pb/Zn production in Canada/Peru/Chile/the US",
        "reference_product": "Refined Zn",
        "label": "Refined Zn, Pb/Zn\nore, Americas",
    },
    {
        "name": "Graphite ore mining in China/Heilongjiang and natural graphite production in China/Shandong",
        "reference_product": "Battery-grade graphite",
        "label": "Natural graphite,\nChina",
    },
]
CONTRIBUTION_DETAIL_CATEGORIES = ["land use", "resources", "acidification", "ecotoxicity: freshwater"]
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
