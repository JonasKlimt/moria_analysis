# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A prospective LCA pipeline (not an installable package) for nine mineral global markets, 2025–2050.
It stitches together three layers, each with its own upstream source:

1. **Prospective background** — ecoinvent 3.10.1 cut-off transformed by [premise](https://github.com/polca/premise)
   into *one* superstructure database holding six TIAM-UCL (SSP2-RCP45) scenarios, 2025–2050, plus two
   SSP2-RCP26 scenarios (2025, 2050) for a background sensitivity analysis (see "Sensitivity background").
2. **Parametrised foreground** — the Lai et al. mineral inventories run through
   [`moria`](https://github.com/JonasKlimt/moria) (a pip dependency from GitHub,
   developed in the sibling `../moria/` folder), which turns the parameter table into *one*
   foreground superstructure database plus a scenario difference file (SDF).
3. **Parameter projections** — technology diffusion rates and efficiency improvements. Nothing is
   modelled here: diffusion rates are taken verbatim from the SI excel
   `data/parameters/technology_diffusion_assumptions/SI2_parameter_assumptions.xlsx`
   (sheet `S2.2 Parameter scenarios`) by `extract_diffusion_rates.py`, which writes the diffusion
   rows of `parameter_assumptions.xlsx` (the table the LCA reads); efficiencies are typed into that
   same table. The ore-grade projections live in the sibling `../ore_grade/` repo; only their
   resulting parameter rows are in `parameter_assumptions.xlsx`. The two projection figures read
   those two excels directly and are **not wired into the LCA calculations**.

## Environment and commands

Use the **`moria_analysis`** conda environment (Python 3.11.13) — the environment the published results
were produced with, and the only one with the full Brightway + matplotlib stack. `environment.yml`
pins every imported package; there is no `pyproject.toml` (this is an analysis, not a package).

There are no tests, no linter and no build step. The three runnable scripts are self-checking and
fail loudly:

```bash
conda run -n moria_analysis python analysis/utils/parameters/extract_diffusion_rates.py
```

```bash
conda run -n moria_analysis python analysis/utils/plotting/plot_parameter_projections.py
```

```bash
conda run -n moria_analysis python analysis/utils/extract_market_activity_names.py
```

The first re-extracts the diffusion rates from the SI excel into `parameter_assumptions.xlsx`
(idempotent; the Excel-name → parameter-row/lever mapping is `config.DIFFUSION_TECHNOLOGIES`, which
must list every block of the sheet) — rerun notebooks 03/04 afterwards. The second draws the two
projection figures into `results/figures/parameter_projections/`: efficiency improvements (single
column; the 5-year points of `parameter_assumptions.xlsx` interpolated linearly) and the other
parameters (double column; yearly SI rates, panel order of the result figures). It runs
`check_diffusion_rates` on every execution and writes no table. The third regenerates
`data/inventories_Lai_et_al_2025/market_activity_names.yml` from the inventory Excels — needed only
when the inventories change.

Notebooks: `conda run -n moria_analysis jupyter lab`, then run them from the `analysis/` folder.

Credentials for notebook 01 (ecoinvent + premise) come from a gitignored `.env` in the repo root; see
`.env.example`.

## Pipeline

Notebooks are stateful and ordered — each picks up the previous one's Brightway databases via
`config.PROJECT_NAME`. Steps 1–3 need licensed/external data and are effectively one-off (hours for
step 1, ~1 hour for step 4). **The committed CSVs in `results/tables/lca_results/` let you work on
plotting without re-running anything** — that is the normal working mode.

| Notebook | Writes |
| --- | --- |
| `01_create_bw_bg_dbs.ipynb` | Brightway project, ecoinvent import, premise background superstructure DB + background SDF, premise GWP method |
| `02_create_bw_fg_db.ipynb` | all `data/inventories_Lai_et_al_2025/*.xlsx` merged into one foreground DB (`cfg.FG_DB`), codes de-duplicated and exchanges relinked; step 5 makes waste inputs negative and restores missing fuel combustion emissions (see below) |
| `03_run_moria.ipynb` | `parametrize_inventories(..., superstructure=True)` → `cfg.SUPERSTRUCTURE_DB` + foreground SDF |
| `04_superstructure_lca.ipynb` | `run_superstructure_lca_combined` over `cfg.SCENARIO_COMBINATIONS` → totals CSV + contributions Parquet |
| `05_plot_results.ipynb` | contribution timeseries and per-market figures for every impact category, parameter-effect figures |

### Foreground corrections (notebook 02, step 5)

Step 5a, `utils/inventory_correction/waste_inflows.py` (`run_waste_inflow_correction`): technosphere inputs
of `cfg.FG_DB` whose *reference product* contains `waste_keywords` (waste, tailing, sludge, slag) must be
negative; positive ones are flipped (same amount) unless the product is in `waste_inflow_exclusions`
(genuine material inputs such as vanadium slag; reviewed list in the YAML). Prints found / changed / kept and
writes `waste_inflow_log.csv`. Known gap: other missing exchanges (some tailings, smelter slag, water flows)
are not corrected automatically. The rules for both steps live in `exchanges_to_check.yml`.

Step 5b, fuel-emission correction: `analysis/utils/inventory_correction/fuel_substitution.py` runs on `cfg.FG_DB` only. For each activity
it compares the CO2 booked to air with the CO2 its raw fuel inputs would emit (factor = CO2 / fuel use
of the matching ecoinvent combustion dataset, read from `cfg.BG_DB` at run time and never written to
disk). Below `co2_tolerance` x expected, the fuel inputs are replaced by that dataset (heat in MJ) and
its air/water/soil emissions are subtracted from the activity (exchanges <= 0 are deleted); an activity
that books no CO2 at all is assumed to lack the other combustion emissions too and keeps them. Carbon that
stays in the product (`carbon_in_product` in the YAML: anode paste, coke production, calcining,
synthetic graphite) is exempt; anode consumers get the combustion emissions of that carbon added.
Fuel classes, dataset names, the location map, heating values and the exemptions are all in
`exchanges_to_check.yml`; the CSV logs written next to it contain ecoinvent-derived numbers and are
gitignored. It prints the number of exchanges with corrected emissions, of production routes touched
(of all routes in `market_activity_names.yml`) and of LCI datasets touched, then per fuel class the
activities converted to the combustion dataset. A route is touched if it or any foreground activity
upstream of it was corrected; the walk does not enter global-market activities (`route_coverage.py`).
Inputs that are already combustion/heat datasets are never touched. The code is split into
`fuel_rules.py` (YAML lookups), `heat_profiles.py` (bg combustion datasets, in memory), `fuel_inputs.py`
(fuel inputs and expected CO2), `emission_edits.py` (exchange edits), `route_coverage.py` (routes touched)
and `fuel_substitution.py` (logs and the entry point `run_fuel_substitution`); plain functions and
NamedTuples, no classes with behaviour.

## Superstructure mode is the core idea

`analysis/utils/superstructure_lca.py` is the consumer side of superstructure mode and the reason
several hundred scenario combinations are tractable. Instead of one Brightway database per scenario,
it factorises **one** base LCA and applies each scenario as a small `bw_processing` overlay
datapackage that *replaces* the affected matrix cells (`sum_inter_duplicates=False`), composed
through `bw2calc`'s `data_objs`. `run_superstructure_lca_combined` overlays a background *and* a
foreground SDF at once — they touch disjoint matrix columns, so they compose without conflict. This
mirrors what Activity Browser does with two superstructure files and a "product" combination.

Two things to know before touching it:

- Overlays are cached per `(layer, column)` and reused across combinations; the expensive part is the
  re-factorisation per combination, not building overlays.
- The background SDF goes through `net_self_loops()` first — a premise self-loop fix. Don't drop it.

### Contributions are first-tier with an aggregated foreground

The "box" is every activity of `cfg.SUPERSTRUCTURE_DB` that also exists in `cfg.FG_DB` (matched on
name, reference product, location — the superstructure export re-codes activities); the
moria additional inventories are outside it on purpose, so a lever technology is one input.
A lever technology may buy from the box (bioleaching with `multifunctionality="substitution"` credits
foreground concentrates): `_box_supply` removes that demand from the box supply, so the credit stays
inside the lever's own input and is not counted twice.
`build_box_ids` raises on any out-of-box activity that is not an additional inventory. Per scenario,
`_method_vectors` does one transposed solve per method for λ = cB·A⁻¹; per functional unit every
exchange crossing the box boundary becomes a row (input: amount × consumer supply × λ; biosphere
flow: amount × supply × CF), kept per consuming box activity. `_score_scenario` raises if the rows
don't sum to the score — that would mean a background activity buys from the box. The README section
"Contribution analysis (first tier)" explains the maths for readers.

## `analysis/config.py` is the single source of truth

Paths, Brightway names, premise scenarios, foreground scenario names, functional units, figure
targets and impact methods all live there and are derived from each other. Changing the project name,
adding a functional unit, an impact method or a scenario is a single edit in `config.py` — do not
hardcode any of these in a notebook or a util module. Notebooks import it with
`sys.path.insert(0, os.getcwd())` from the `analysis/` folder; util modules insert
`Path(__file__).resolve().parents[1]` so they work from any cwd.

`EXPORT_DIR` must stay `ANALYSIS_DIR / "export"`: premise writes relative to the notebook's cwd, and
notebook 04 loads the SDFs premise actually wrote.

### Naming conventions that must match exactly

- Background scenario strings: `"tiam-ucl - SSP2-RCP45 - 2050"` — built from `PREMISE_SCENARIOS` (`config.BG_SCENARIO_BY_YEAR`), exactly
  as premise writes them into the background SDF.
- Foreground scenario strings: `"<lever> 2050 (low|med|high)"` and
  `"<ore grade|all parameters> <year> (low|med|high)"` — these are the *column names* of
  `data/parameters/parameter_assumptions.xlsx`, sheet `parameters`.
- `METHODS` tuples must match the methods registered in the Brightway project; the LCA runner raises
  otherwise.

### Functional units are (name, reference product) pairs, never names alone

A few dataset names are shared by two genuinely different activities (e.g. a multi-output Pb/Zn mine
allocated once per output metal). Only the pair disambiguates, and the pair is exactly how
`moria` links technosphere exchanges. Notebook 04 runs **every** pair in
`market_activity_names.yml` as a functional unit and cross-checks `cfg.FUNCTIONAL_UNITS` (a curated
subset) against it. The results CSVs, however, store a *name* in `functional_unit`, qualified with the
reference product only where the name is ambiguous among those actually run — see `build_fu_labels`.
`plotting.resolve_contribution_fus` maps a config entry to that `csv_label`.

## Result schema

- `superstructure_bg_fg_lca_results.csv`: `scenario_bg, scenario_fg, functional_unit, impact_category, score`
- `superstructure_bg_fg_contributions.parquet` (`cfg.RESULTS_CONTRIB_PARQUET`, categorical text columns):
  the same keys plus `consumer, consumer_product, consumer_location, consumer_supply, exchange_type
  (technosphere|biosphere|other), input_name, reference_product, input_location, contribution_score,
  contribution_share_pct` — see `superstructure_lca.CONTRIBUTION_COLUMNS`

`scenario_fg` is empty for the background-only baseline row of each background scenario — that row is
the denominator for every relative-change figure. Contributions below `contrib_min_share` (0.25% in
notebook 04) are folded into one `"other"` row per consumer, which `classify_contribution` maps to
the `Other` group. Summing over `consumer` gives the combined first tier; `contribution_tables(...,
consumer=...)` gives one stage.

## Sensitivity background (SSP2-RCP26)

`PREMISE_SCENARIOS` also holds two SSP2-RCP26 scenarios (2025, 2050), so `BG_DB` is one superstructure for
both pathways; `BG_SCENARIO_BY_YEAR` and
`SCENARIO_COMBINATIONS` stay main-pathway only; their twins are `SENSITIVITY_BG_SCENARIO_BY_YEAR` and
`SENSITIVITY_SCENARIO_COMBINATIONS` (both built by the same helpers, `bg_scenario_by_year` and
`scenario_combinations`). The last section of notebook 04 runs them and saves the scores only (no
contributions) to `cfg.SENSITIVITY_RESULTS_TOTAL_CSV`, same schema as above, so the main CSV and Parquet
stay RCP45. `plotting/plot_sensitivity.py` redraws the parameter-effects figures from it into
`cfg.PARAMETER_EFFECTS_SENSITIVITY_FIG_DIR`, through the optional `pathway` argument of `pa_background`,
`load_parameter_effects` and `load_route_parameter_matrix` (default: the main pathway). Changing
`PREMISE_SCENARIOS` re-randomises premise's activity codes, so notebooks 01–04 must all be re-run.

## Figures

`analysis/utils/plotting/plot_style.py` encodes the target journal's (ES&T) requirements: canvas width in mm,
Arial, 0.6 pt spines, 0.5 pt minimum line weight, 600 dpi. Call `apply_style()` once per notebook.

**Never pass `dpi=` or `bbox_inches="tight"` to `savefig`** — the style sets `savefig.dpi` and
`savefig.bbox = "standard"` deliberately, and `tight` crops the fixed canvas and shifts tick
locations. Canvas sizes are fixed in mm under constrained layout; adjust the mm constants rather than
the figure size.

Contribution-group membership, order, colours and the parameter grouping/labels/thresholds are all
tables in `plot_style.py`, read by the plotting modules. Add a group there, not in the plotting function.
Contribution groups are two tables: `CONTRIBUTION_GROUPS` (the legend name itself, family, colour —
in stacking order) and `CONTRIBUTION_KEYWORDS` (substring rules on the input's reference product,
in *matching precedence*, which deliberately differs from the display order; a group may appear
twice so specific names beat generic keywords). `CONTRIBUTION_NAME_RULES` is tested first, on the
input's *activity name* (coal/coke-fired heat has a generic "heat, ..." reference product; each rule
has an exclusion list, e.g. coal tar, coal ash). Biosphere rows are always the "Direct emissions"
group; `IMPACT_CATEGORY_PLOT_LABELS` only relabels it per category ("Direct land use"), next to
the category's axis label. A new impact category needs an entry there and in
`IMPACT_CATEGORY_ABBREV` — `plotting.impact_categories()` raises otherwise.
After changing keywords, re-classify every input product and look for substring accidents
("dust" once caught "industrial").
The parameter order of both parameter-effects figures (and the projection figures) is set once, in `PARAMETER_EFFECTS_ORDER`
(`plot_style.py`); `PARAMETER_PANEL_ORDER` puts the background change (2025 -> 2050) in front of it.
In the route contribution figure the two routes of a commodity keep only the room their y tick labels
need, and `COMMODITY_GUTTER_MM` is added between commodities (`_space_commodity_pairs`).
Note `_diverging_stack`: positive layers stack up from zero and negative ones down, because a plain
`stackplot` paints positives over negatives (several levers produce avoided burden). Negative parts
of every group are hatched (`ps.NEGATIVE_HATCH`, white, drawn as a separate hatch-only overlay so the
fill keeps its seam-closing edge), and the legend's line row carries a hatched swatch explaining it.

Plotting code lives in `analysis/utils/plotting/`, split per plot type: `plot_contribution.py` (contribution timeseries; figures go to
`cfg.contribution_fig_dir(<abbrev>)`, i.e. `results/figures/contribution_over_time_tiamuclssp2rcp45/<abbrev>/` plus
its `all/` subfolder; `share=True` / `plot_scaled_contribution_figures` redraw them with every year scaled to the
absolute total = 100 %, no total lines, into `cfg.CONTRIBUTION_SCALED_FIG_DIR`), `plot_parameter_effects.py`, and the shared helpers in `plotting.py`
(functional units, `pa_background`, `impact_categories`).

Python utils are formatted with black, line length 110 (run `black -l 110`).

## Data that is not in git

- `data/inventories_Lai_et_al_2025/*.xlsx` — download from Zenodo (10.5281/zenodo.15075067). Only
  `README.md` and `market_activity_names.yml` are tracked.
- `analysis/export/` — premise logs, change/scenario reports and the ~245 MB background SDF;
  regenerated by notebooks 01 and 03.
