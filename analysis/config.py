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
INVENTORY_DIR = DATA_DIR / "inventories_Lai_et_al_2026" # all inventories in this folder are read into a single foreground database
PARAMETER_DIR = DATA_DIR / "parameters"
PARAMETER_EXCEL = PARAMETER_DIR / "parameter_assumptions.xlsx"
PARAMETER_QUALITY_YML = PARAMETER_DIR / "parameter_quality.yml"   # quality rating per parameter (notebook 5)

# Assumption tables feeding the parameter projections, grouped by parameter family.
DIFFUSION_PARAM_DIR = PARAMETER_DIR / "technology_diffusion_assumptions"
EFFICIENCY_PARAM_DIR = PARAMETER_DIR / "efficiency_assumptions"
ORE_GRADE_PARAM_DIR = PARAMETER_DIR / "ore_grade_assumptions"

EXPORT_DIR = ANALYSIS_DIR / "export"                    # premise outputs (logs, reports, SDFs)
# NB: premise writes relative to the notebook's cwd (this ``analysis`` folder), not REPO_ROOT --
# EXPORT_DIR must match that so the SDFs notebook 4 loads are the ones premise actually wrote.
SDF_DIR = EXPORT_DIR / "scenario diff files"            # background + foreground scenario difference files

RESULTS_DIR = REPO_ROOT / "results"
FIGURES_DIR = RESULTS_DIR / "figures"
TABLES_DIR = RESULTS_DIR / "tables"
LCA_RESULTS_DIR = TABLES_DIR / "lca_results"

# Figure subfolders, one per figure family (notebook 5 writes the first three).
PARAMETER_EFFECTS_FIG_DIR = FIGURES_DIR / "parameter_effects"          # total relative scores per parameter
CONTRIBUTION_FIG_DIR = FIGURES_DIR / "contribution"                    # product-contribution figures
PATHWAY_FIG_DIR = FIGURES_DIR / "pathway"                              # pathway-of-ambition timeseries
PROJECTIONS_FIG_DIR = FIGURES_DIR / "parameter_projections"            # parameter projections (see analysis/utils/parameter_projections.py)

# Parameter projections (standalone piece; see analysis/utils/parameter_projections.py).
# Not yet wired into the LCA calculations -- only path registration lives here.
DIFFUSION_ASSUMPTIONS_CSV = DIFFUSION_PARAM_DIR / "diffusion_assumptions.csv"       # raw inputs (external, from the analysis notebook)
DIFFUSION_R_CSV = DIFFUSION_PARAM_DIR / "diffusion_assumptions_calculated_r.csv"    # inputs + fitted r
DIFFUSION_TABLE_DIR = TABLES_DIR / "diffusion_rates"
ANNUAL_DIFFUSION_CSV = DIFFUSION_TABLE_DIR / "annual_diffusion_rates.csv"           # annual 2025-2050 rates
DIFFUSION_FIG_DIR = PROJECTIONS_FIG_DIR / "diffusion_rates"
DIFFUSION_FIG = DIFFUSION_FIG_DIR / "annual_diffusion_rates.png"                   # fan-chart figure
DIFFUSION_FIG_SUBPLOTS = DIFFUSION_FIG_DIR / "annual_diffusion_rates_subplots.png" # per-technology subplot figure
DIFFUSION_FIG_SUBPLOTS_MAX = DIFFUSION_FIG_DIR / "annual_diffusion_rates_subplots_max_limit.png"  # + theoretical-max line

EFFICIENCY_ASSUMPTIONS_CSV = EFFICIENCY_PARAM_DIR / "efficiency_parameter_assumption.csv"  # raw inputs (%/yr per stage)
EFFICIENCY_TABLE_DIR = TABLES_DIR / "efficiency_improvements"
ANNUAL_EFFICIENCY_CSV = EFFICIENCY_TABLE_DIR / "annual_efficiency_improvements.csv"        # annual 2025-2050 cumulative improvements
EFFICIENCY_FIG_DIR = PROJECTIONS_FIG_DIR / "efficiency_improvements"
EFFICIENCY_FIG = EFFICIENCY_FIG_DIR / "annual_efficiency_improvements.png"                   # all series combined
EFFICIENCY_FIG_SUBPLOTS = EFFICIENCY_FIG_DIR / "annual_efficiency_improvements_subplots.png" # one subplot per parameter and stage
EFFICIENCY_FIG_SUBPLOTS_MAX = EFFICIENCY_FIG_DIR / "annual_efficiency_improvements_subplots_max_limit.png"  # + theoretical-max line

ORE_GRADE_CSV = ORE_GRADE_PARAM_DIR / "scenario_production_ore_grade_average.csv"  # ore-grade decline scenarios (external)
ORE_GRADE_HISTORIC_CSV = ORE_GRADE_PARAM_DIR / "weighted_ore_grade_summary.csv"    # historic weighted-average ore grades (external)
OVERVIEW_FIG = PROJECTIONS_FIG_DIR / "overview_parameter_projections.png"          # combined diffusion + efficiency + ore-grade figure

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
FG_DB = f"{FG_DB_PREFIX}_{BG_DB}"                        # "mineral_lcis_superstructure_test"
SUPERSTRUCTURE_DB = f"{FG_DB}_superstructure"           # base database used for the LCA

# --------------------------------------------------------------------------------------------
# Foreground parameter scenarios (columns of data/parameters/parameter_assumptions.xlsx,
# sheet "parameters") and their background pairings (notebook 4, step 2).
# --------------------------------------------------------------------------------------------
# Single-technology-lever scenarios ("_TL"): each one is run against three background
# scenarios (SSP2-NDC 2025, SSP2-NDC 2050, SSP2-PkBudg650 2050).
FG_SCENARIOS_TL = [
    "ore grade_TL",
    "mine electrification_TL",
    "electrification of equipment_TL",
    "low T heat electrification_TL",
    "high T heat generation via H2_TL",
    "tailings bioleaching_TL",
    "tailings backfilling_TL",
    "energy efficiency_TL",
    "material efficiency_TL",
    "recovery efficiency_TL",
    "water circularity_TL",
    "water source_TL",
    "biobased reductant_TL",
    "on-site renewable energy_TL",
    "all parameters_TL",
]
TL_BG_SCENARIOS = [
    _BG_SCENARIO_BY_PATHWAY_YEAR[("SSP2-NDC", 2025)],
    _BG_SCENARIO_BY_PATHWAY_YEAR[("SSP2-NDC", 2050)],
    # _BG_SCENARIO_BY_PATHWAY_YEAR[("SSP2-PkBudg650", 2050)],
]

# Pathway-of-ambition scenarios ("_PA"): three variants (low/med/high) per year, each year
# matched with the SSP2-NDC background scenario of the same year.
FG_SCENARIOS_PA_BY_YEAR = {
    2025: [
        "ore grade 2025_PA(low)", "ore grade 2025_PA(med)", "ore grade 2025_PA(high)",
        "electrification 2025_PA(low)", "electrification 2025_PA(med)", "electrification 2025_PA(high)",
        "biobased reductant 2025_PA(low)", "biobased reductant 2025_PA(med)", "biobased reductant 2025_PA(high)",
        "heat 2025_PA(low)", "heat 2025_PA(med)", "heat 2025_PA(high)",
        "efficiency 2025_PA(low)", "efficiency 2025_PA(med)", "efficiency 2025_PA(high)",
        "tailings 2025_PA(low)", "tailings 2025_PA(med)", "tailings 2025_PA(high)",
        "all parameters 2025_PA(low)", "all parameters 2025_PA(med)", "all parameters 2025_PA(high)"
        ],
    2030: [
        "ore grade 2030_PA(low)", "ore grade 2030_PA(med)", "ore grade 2030_PA(high)",
        "electrification 2030_PA(low)", "electrification 2030_PA(med)", "electrification 2030_PA(high)",
        "biobased reductant 2030_PA(low)", "biobased reductant 2030_PA(med)", "biobased reductant 2030_PA(high)",
        "heat 2030_PA(low)", "heat 2030_PA(med)", "heat 2030_PA(high)",
        "efficiency 2030_PA(low)", "efficiency 2030_PA(med)", "efficiency 2030_PA(high)",
        "tailings 2030_PA(low)", "tailings 2030_PA(med)", "tailings 2030_PA(high)",
        "all parameters 2030_PA(low)", "all parameters 2030_PA(med)", "all parameters 2030_PA(high)"
        ],
    2035: [
        "ore grade 2035_PA(low)", "ore grade 2035_PA(med)", "ore grade 2035_PA(high)",
        "electrification 2035_PA(low)", "electrification 2035_PA(med)", "electrification 2035_PA(high)",
        "biobased reductant 2035_PA(low)", "biobased reductant 2035_PA(med)", "biobased reductant 2035_PA(high)",
        "heat 2035_PA(low)", "heat 2035_PA(med)", "heat 2035_PA(high)",
        "efficiency 2035_PA(low)", "efficiency 2035_PA(med)", "efficiency 2035_PA(high)",
        "tailings 2035_PA(low)", "tailings 2035_PA(med)", "tailings 2035_PA(high)",
        "all parameters 2035_PA(low)", "all parameters 2035_PA(med)", "all parameters 2035_PA(high)"
        ],
    2040: [
        "ore grade 2040_PA(low)", "ore grade 2040_PA(med)", "ore grade 2040_PA(high)",
        "electrification 2040_PA(low)", "electrification 2040_PA(med)", "electrification 2040_PA(high)",
        "biobased reductant 2040_PA(low)", "biobased reductant 2040_PA(med)", "biobased reductant 2040_PA(high)",
        "heat 2040_PA(low)", "heat 2040_PA(med)", "heat 2040_PA(high)",
        "efficiency 2040_PA(low)", "efficiency 2040_PA(med)", "efficiency 2040_PA(high)",
        "tailings 2040_PA(low)", "tailings 2040_PA(med)", "tailings 2040_PA(high)",
        "all parameters 2040_PA(low)", "all parameters 2040_PA(med)", "all parameters 2040_PA(high)"
        ],
    2045: [
        "ore grade 2045_PA(low)", "ore grade 2045_PA(med)", "ore grade 2045_PA(high)",
        "electrification 2045_PA(low)", "electrification 2045_PA(med)", "electrification 2045_PA(high)",
        "biobased reductant 2045_PA(low)", "biobased reductant 2045_PA(med)", "biobased reductant 2045_PA(high)",
        "heat 2045_PA(low)", "heat 2045_PA(med)", "heat 2045_PA(high)",
        "efficiency 2045_PA(low)", "efficiency 2045_PA(med)", "efficiency 2045_PA(high)",
        "tailings 2045_PA(low)", "tailings 2045_PA(med)", "tailings 2045_PA(high)",
        "all parameters 2045_PA(low)", "all parameters 2045_PA(med)", "all parameters 2045_PA(high)"
        ],
    2050: [
        "ore grade 2050_PA(low)", "ore grade 2050_PA(med)", "ore grade 2050_PA(high)",
        "electrification 2050_PA(low)", "electrification 2050_PA(med)", "electrification 2050_PA(high)",
        "biobased reductant 2050_PA(low)", "biobased reductant 2050_PA(med)", "biobased reductant 2050_PA(high)",
        "heat 2050_PA(low)", "heat 2050_PA(med)", "heat 2050_PA(high)",
        "efficiency 2050_PA(low)", "efficiency 2050_PA(med)", "efficiency 2050_PA(high)",
        "tailings 2050_PA(low)", "tailings 2050_PA(med)", "tailings 2050_PA(high)",
        "all parameters 2050_PA(low)", "all parameters 2050_PA(med)", "all parameters 2050_PA(high)"
        ],
}

# Full list of foreground parameter scenario names (matches the columns of the parameter
# assumptions Excel file, minus "parameters"/"location"/"description"/"default").
FG_SCENARIOS = FG_SCENARIOS_TL + [fg for fgs in FG_SCENARIOS_PA_BY_YEAR.values() for fg in fgs]

# Explicit (background, foreground) combinations for the superstructure LCA (notebook 4,
# step 2). Every background scenario that is actually used also gets a (background, None)
# baseline row, which notebook 5's relative plot indexes against.
SCENARIO_COMBINATIONS = []
for _s in PREMISE_SCENARIOS:
    _bg = _BG_SCENARIO_BY_PATHWAY_YEAR[(_s["pathway"], _s["year"])]
    _pa_fgs = FG_SCENARIOS_PA_BY_YEAR.get(_s["year"], []) if _s["pathway"] == "SSP2-NDC" else []
    _tl_fgs = FG_SCENARIOS_TL if _bg in TL_BG_SCENARIOS else []
    if not _pa_fgs and not _tl_fgs:
        continue
    SCENARIO_COMBINATIONS.append((_bg, None))
    SCENARIO_COMBINATIONS.extend((_bg, fg) for fg in _tl_fgs)
    SCENARIO_COMBINATIONS.extend((_bg, fg) for fg in _pa_fgs)
del _s, _bg, _pa_fgs, _tl_fgs

# --------------------------------------------------------------------------------------------
# Scenario difference files and result files
# --------------------------------------------------------------------------------------------
FG_SDF = SDF_DIR / f"{FG_DB}_scenario_difference_file.csv"      # written by notebook 3
BG_SDF = SDF_DIR / f"scenario_diff_{BG_DB}.csv"                 # premise output (notebook 1)

RESULTS_TOTAL_CSV = LCA_RESULTS_DIR / "superstructure_bg_fg_lca_results.csv"
RESULTS_CONTRIB_CSV = LCA_RESULTS_DIR / "superstructure_bg_fg_contributions.csv"

# --------------------------------------------------------------------------------------------
# Functional units and impact assessment methods
# --------------------------------------------------------------------------------------------
FUNCTIONAL_UNITS = [
    "Aluminium (Al) global market",
    "Gold (Au) global market",
    "Cobalt (Co) global market",
    "Copper (Cu) global market",
    "Lithium (Li) global market",
    "Nickel (Ni) global market",
    "Lead (Pb) global market",
    "Zinc (Zn) global market",
    "Graphite (C) global market"
]

# Notebook 5 uses this order for its colour ramp, line widths
# and draw order. The tuples must match the method names registered in the Brightway project
# exactly -- run_superstructure_lca raises if one is not found.
METHODS = [
    ("IPCC 2021", "climate change", "GWP 100a, incl. H and bio CO2"),
    ("ecoinvent-3.10.1", "EF v3.1", "land use", "soil quality index"),
    ("ecoinvent-3.10.1", "EF v3.1", "water use", "user deprivation potential (deprivation-weighted water consumption)"),
    ("ecoinvent-3.10.1", "EF v3.1", "ecotoxicity: freshwater", "comparative toxic unit for ecosystems (CTUe)"),
    ("ecoinvent-3.10.1", "EF v3.1", "acidification", "accumulated exceedance (AE)")
]
