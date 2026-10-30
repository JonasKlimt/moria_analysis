# Simplified minerals LCA — parametrised superstructure pipeline

Prospective life-cycle assessment of nine mineral global markets (Al, Au, Co, Cu, Li, Ni, Pb, Zn,
graphite) from 2025 to 2050 using the simpl_minerals model (https://github.com/JonasKlimt/simpl_minerals)

> [!NOTE] 
> This analysis is part of the publication:
> (...)

# TODO: update workflow.png
![Analysis workflow](workflow.png)

# TODO: make this publciation ready: add a section how to replicate this study
This repository generates the life-cycle assessment (LCA) results for the paper through a five-notebook pipeline. All shared settings (Brightway project, database names, scenarios, functional units, impact methods, paths) live in `analysis/config.py`.

1. **01_create_bw_bg_dbs** – build the Brightway project and the *background* superstructure database and scenario difference file (SDF) with premise.
2. **02_create_bw_fg_db** – import the mineral inventories (Lai et al., 2025) as the *foreground* database, linked to the background superstructure.
3. **03_run_superstructure_mode** – run the *simpl_minerals* model in superstructure mode, producing the foreground superstructure database + its SDF.
4. **04_superstructure_lca** – compute LCA scores and contributions for every background × foreground scenario combination and save them.
5. **05_plot_results** – generate the total-score and product-contribution figures.

The whole result calculation uses the **superstructure approach** for both background and foreground: one background database + one foreground database, each with a scenario difference file, are overlaid to obtain every scenario without writing a database per scenario.

---

The analysis combines three layers:

1. a **prospective background** — ecoinvent 3.10.1 cut-off transformed with
   [premise](https://github.com/polca/premise) into a superstructure database holding eight
   TIAM-UCL scenarios (SSP2-RCP45, 2025–2050, plus SSP2-RCP26 for 2025 and 2050 as a sensitivity
   analysis);
2. a **parametrised foreground** — the mineral inventories of Lai et al. run through the
   [`simpl_minerals`](https://github.com/JonasKlimt/simpl_minerals) model, which
   turns parmaeters (ore grade, electrification, hydrogen heat, bio-based reductants,
   tailings valorisation, energy/material/recovery efficiency, water circularity, on-site
   renewables) into a single foreground superstructure database plus a scenario difference file;
3. **parameter projections** — technology-diffusion rates (taken from the supplementary
   information, `SI2_parameter_assumptions.xlsx`) and efficiency improvements
   (`parameter_assumptions.xlsx`) that give each parameter its 2025–2050 storyline and its
   low/mid/high uncertainty band. The ore-grade projections are produced in the separate
   [`ore_grade`](https://github.com/JonasKlimt/ore_grade) repository.

Both layers are evaluated in *superstructure mode*: one LCA is factorised once and every
background × foreground scenario combination is applied as a small matrix overlay, which makes
several hundred scenario combinations tractable.

Two scenario families are calculated:

- **`_TL` (technological limit)** — one lever pushed to its technical limit at a time, against the
  2025 and 2050 SSP2-RCP45 backgrounds. Isolates what each parameter can contribute.
- **`_PA` (plausible assumptions)** — grouped levers following low/medium/high ambition
  trajectories for every five-year step 2025→2050, each matched with the background scenario of
  the same year. Shows plausible trajectories rather than technical limits.

**Sensitivity analysis (background).** The same foreground scenarios of 2025 and 2050 are also run
against the SSP2-RCP26 background (`config.SENSITIVITY_BG_PATHWAY`). Only the scores are kept, in
their own file (`superstructure_bg_fg_lca_results_tiamuclssp2rcp26.csv`), and only the
parameter-effects figures are redrawn for it
(`results/figures/parameter_effects_sensitivity_analysis_tiamuclssp2rcp26/`).

Impacts are reported for climate change (IPCC 2021, GWP100 incl. H and biogenic CO₂), land use,
water use, freshwater ecotoxicity and acidification (EF v3.1).

---

## Repository structure

```
analysis/
  config.py                     all shared settings: paths, Brightway names, scenarios,
                                functional units, impact methods -- edit here, not in the notebooks
  01_create_bw_bg_dbs.ipynb     Brightway project + ecoinvent import + premise background superstructure
  02_create_bw_fg_db.ipynb      import the mineral inventories as one foreground database,
                                then restore missing fuel combustion emissions
  03_run_simpl_minerals.ipynb   run the parametrised model -> foreground superstructure + SDF
  04_superstructure_lca.ipynb   background x foreground LCA -> total scores + contributions
  05b_plot_route_contributions.ipynb  contribution timeseries (all impact categories) + parameter-effect figures
  utils/
    superstructure_lca.py       superstructure LCA engine (SDF overlays on a factorised LCA)
                                + first-tier contribution analysis
    extract_market_activity_names.py  global-market activity names -> market_activity_names.yml
    plotting/
      plotting.py               shared helpers: functional units, scenarios, impact categories
      plot_contribution.py      contribution timeseries figures, one set per impact category
      plot_parameter_effects.py 2050 parameter-effect figure (per-route detail)
      plot_sensitivity.py       the parameter-effect figures again, for the RCP26 background
      plot_parameter_projections.py  standalone: efficiency and diffusion-rate projection figures
      plot_style.py             canvas sizes, publication style, group colours and orderings
    parameters/
      extract_diffusion_rates.py  SI excel -> diffusion rows of parameter_assumptions.xlsx
    inventory_correction/
      waste_inflows.py          notebook 02 step 5a: waste/tailing/sludge/slag inputs must be negative
      fuel_substitution.py      notebook 02 step 5b: replace fuel inputs that lack combustion emissions
      fuel_rules.py             loads the YAML rules; location and unit lookups
      heat_profiles.py          fuel use and emissions per MJ of the background combustion datasets
      fuel_inputs.py            fuel inputs of an activity and the CO2 they would emit
      emission_edits.py         exchange edits: reduce / add emissions, add heat
      exchanges_to_check.yml    rules: waste keywords and exclusions, fuel classes, combustion datasets,
                                location map, heating values
                                (the CSV logs written here are gitignored)
  export/                       premise + parametrisation intermediates (gitignored, regenerated)

data/
  inventories_Lai_et_al_2025/   mineral inventories -- download from Zenodo, see below
    market_activity_names.yml   global-market activity names + their exchanged datasets, as
                                (name, reference product) pairs (generated; tracked by git)
  parameters/
    parameter_assumptions.xlsx  the parameter table read by the parametrised model (also the
                                source of the efficiency projections)
    parameter_quality.yml       quality rating (High/Mid/Low) per parameter, used to order figures
    technology_diffusion_assumptions/
      SI2_parameter_assumptions.xlsx           supplementary information: yearly diffusion rate
                                               scenarios per technology (sheet "S2.2 Parameter scenarios")

results/
  tables/
    lca_results/
      superstructure_bg_fg_lca_results.csv    total scores per scenario combination
      superstructure_bg_fg_contributions.parquet  first-tier contributions (see below)
      superstructure_bg_fg_lca_results_tiamuclssp2rcp26.csv  total scores of the RCP26 sensitivity background
  figures/
    parameter_effects_tiamuclssp2rcp45/   2050 relative change per parameter: per-route detail
    contribution_over_time_tiamuclssp2rcp45/  one folder per impact category (CC, LU, WU, EcoTox, Acid):
                             the selected-routes timeseries, and all/ one figure per commodity
    parameter_effects_sensitivity_analysis_tiamuclssp2rcp26/  the parameter-effects figures again,
                             with the RCP26 background
    parameter_projections/   efficiency improvements (single column) and diffusion rates of the
                             other parameters (double column)
```

---

## Data sources

| Location | Source |
| --- | --- |
| `data/inventories_Lai_et_al_2025/` | Lai et al., mineral supply-chain life cycle inventories. Version 0, [10.5281/zenodo.15075067](https://doi.org/10.5281/zenodo.15075067), 25 November 2025 — <https://zenodo.org/records/15075067>. **Not redistributed here**; download the `*.xlsx` files into that folder before running notebook 02. |
| `ore grade …` rows of `data/parameters/parameter_assumptions.xlsx` | Generated by the ore-grade projection pipeline: <https://github.com/JonasKlimt/ore_grade>. |
| Foreground model (notebook 03) | `simpl_minerals`, the parametrised mineral LCI model: <https://github.com/JonasKlimt/simpl_minerals>. |
| Background database | ecoinvent 3.10.1 cut-off (licensed; requires an ecoinvent account) transformed with [premise](https://github.com/polca/premise). |

---

## Installation

The published results were produced with Python 3.11.13 in the conda environment `premise_bw25`.
[`environment.yml`](environment.yml) lists the packages the scripts and notebooks import, at the versions
used for the results.

```bash
conda env create -f environment.yml
```

```bash
conda activate premise_bw25
```

`simpl_minerals` is installed straight from GitHub, so `git` must be available. To run the notebooks
you also need `jupyterlab` (not part of the environment file).

### Credentials

Notebook 01 downloads ecoinvent and runs premise, both of which need credentials. Copy
[`.env.example`](.env.example) to `.env` in the repository root and fill in:

- `ECOINVENT_USERNAME` / `ECOINVENT_PASSWORD` — your [ecoinvent](https://ecoinvent.org) account;
- `PREMISE_KEY` — the premise decryption key, requested from the premise maintainers.

`.env` is gitignored and must not be committed.

---

## Reproducing the results

Run the notebooks in order from the `analysis/` folder; each one picks up where the previous one
left off through the Brightway project named in `config.PROJECT_NAME`.

| Step | Notebook | What it does | Runtime |
| --- | --- | --- | --- |
| 1 | `01_create_bw_bg_dbs.ipynb` | Creates the Brightway project, imports ecoinvent 3.10.1, runs premise over all eight scenarios and writes the background superstructure database + scenario difference file. Adds the premise GWP method. | hours |
| 2 | `02_create_bw_fg_db.ipynb` | Imports every `.xlsx` in `data/inventories_Lai_et_al_2025/` into one foreground database linked to the background, de-duplicating activity codes. | minutes |
| 3 | `03_run_simpl_minerals.ipynb` | Runs `simpl_minerals` in superstructure mode over `parameter_assumptions.xlsx`, writing the foreground superstructure database and its scenario difference file. | minutes |
| 4 | `04_superstructure_lca.ipynb` | Calculates every combination in `config.SCENARIO_COMBINATIONS`, for every activity in `market_activity_names.yml`, and writes `results/tables/lca_results/`. A last section runs `config.SENSITIVITY_SCENARIO_COMBINATIONS` (RCP26 background) and saves its scores to their own CSV. | ~1 hour |
| 5 | `05b_plot_route_contributions.ipynb` | Reads those two result files and writes the contribution timeseries for every impact category (one figure for the two headline routes per commodity, plus one per commodity market) and the 2050 parameter-effect figures. | minutes |

The technology diffusion rates are not modelled in this repository but taken verbatim from the
supplementary information (`data/parameters/technology_diffusion_assumptions/SI2_parameter_assumptions.xlsx`).
After changing that excel, re-extract them:

```bash
python analysis/utils/parameters/extract_diffusion_rates.py
```

This updates the diffusion parameters in `parameter_assumptions.xlsx` (`default`, the single-lever
`<lever> 2050 (low|med|high)` columns and the `all parameters <year> (…)` columns), so notebooks 03
and 04 must be re-run afterwards.

The parameter projections are independent of the Brightway pipeline and can be run on their own:

```bash
python analysis/utils/plotting/plot_parameter_projections.py
```

It reads the efficiency rows of `parameter_assumptions.xlsx` (5-year points, interpolated linearly)
and the yearly diffusion rates of the SI excel, and writes the two figures in
`results/figures/parameter_projections/`. The plausibility check on the diffusion rates
(`check_diffusion_rates`) runs on every execution and fails loudly.

`data/inventories_Lai_et_al_2025/market_activity_names.yml` — the list of global-market activities
and the datasets they draw on, which notebook 04 uses as its functional units — is committed, but
can be regenerated from the inventory excels after step 2 with:

```bash
python analysis/utils/extract_market_activity_names.py
```

### Notes on reproduction

- Steps 1–3 depend on licensed or externally hosted data (ecoinvent, the Zenodo inventories) and
  are therefore not reproducible from this repository alone. The committed results in
  `results/tables/lca_results/` let you re-run step 5 without the earlier steps.
- `analysis/export/` (premise logs, change and scenario reports, and the ~245 MB background
  scenario difference file) is gitignored; steps 1 and 3 recreate it.
- All paths, scenario definitions, functional units and impact methods live in
  [`analysis/config.py`](analysis/config.py). Changing the Brightway project name, adding a
  functional unit or an impact method is a single edit there.

## Contribution analysis (first tier)

Notebook 04 splits every total score into **first-tier contributions with an aggregated
foreground**, following the typology of van der Meide et al. (2025, *Contribution analysis in LCA:
an overview of approaches and when to apply them*). Each contribution answers the question
"which exchange of the foreground causes this share of the impact?", and the contributions add up
exactly to the total score.

**1. The foreground box.** All Lai-inventory activities in a functional unit's supply chain form
one box. Take *Sulfide ore mining and Ni class 1 production in Australia through Flash Smelting*:
the route activity itself only buys two other foreground activities,

- 1 kg of *[P+R] Nickel (Ni) class 1 production - Flash Smelting* and
- 0.852 kg of *[M+C] Nickel (Ni) ore mining and concentration (for Ni Class 1)*,

so the box is {route, [P+R], [M+C]}. A strict first tier would stop at these two lines; the
aggregated first tier looks through them to what the box as a whole takes from outside. The box is
built recursively, so deeper chains (e.g. gold from copper anode slime, which runs through the whole
copper route) are handled the same way. The activities that `simpl_minerals` adds for its levers
(on-site renewable electricity, bioleaching, hydrogen heat, bio-based reductant, battery-electric
machines, slurry-water recovery) are deliberately kept **outside** the box, so each lever technology
shows up as one input.

**2. How much each box activity runs.** With the technosphere matrix $A$ and the demand vector $f$
(1 kg of the functional unit), the supply vector

$$s = A^{-1} f$$

says how much of every activity is needed. For the Flash Smelting route: $s_\text{route} = 1$,
$s_\text{[P+R]} = 1$, $s_\text{[M+C]} = 0.852$.

**3. What one unit of any input costs.** With the biosphere matrix $B$ and the characterisation
factors $c$ of an impact category, the cradle-to-gate impact of *one unit* of every product is

$$\lambda = c\,B\,A^{-1}$$

— e.g. $\lambda$ of *market for activated silica* is 2.13 kg CO₂-eq per kg. It is obtained for all
products at once from one linear solve per impact category ($A^\top \lambda^\top = (cB)^\top$).

**4. The contributions.** For every exchange crossing the box boundary:

- a technosphere **input** of amount $a_{kj}$ of product $k$ into box activity $j$ contributes
  $\;a_{kj} \cdot s_j \cdot \lambda_k$ (amount × how often the consumer runs × impact per unit);
- a direct **biosphere flow** $b_{ej}$ of box activity $j$ (an emission or resource use)
  contributes $\;b_{ej} \cdot s_j \cdot c_e$ (amount × how often it runs × characterisation factor).

Outputs to the outside world, such as substitution credits, enter with a negative sign and give
negative contributions. Exchanges *between* box activities (the 0.852 kg of concentrate) are
internal and are not counted — their burdens are already in the inputs and emissions of the
activity that produces them.

**5. Why they add up.** The background never buys from the foreground, so everything the
functional unit causes enters through the box boundary. The sum of all contributions therefore
equals the total score $c\,B\,s$; notebook 04 checks this for every functional unit, impact
category and scenario, and stops if it fails.

**6. Stage views.** Every row records the box activity the exchange enters (`consumer`,
`consumer_product`, `consumer_location`) and how often it runs per kg of functional unit
(`consumer_supply`). Summing all rows gives the combined first tier of the whole route; filtering
to `consumer == "[M+C] Nickel (Ni) ore mining and concentration (for Ni Class 1)"` gives the
mining-and-concentration share of the route, still per kg of Ni class 1. Dividing it by
`consumer_supply` expresses it per kg of concentrate.

**7. Small contributions.** Rows smaller than `contrib_min_share` (0.25 % of the total in
notebook 04) are folded into one `"other"` row per consumer, so each consumer's subtotal and the
grand total stay exact.

The contributions file `results/tables/lca_results/superstructure_bg_fg_contributions.parquet` has
the columns `scenario_bg, scenario_fg, functional_unit, impact_category, consumer,
consumer_product, consumer_location, consumer_supply, exchange_type` (`technosphere`, `biosphere`
or `other`)`, input_name, reference_product, input_location, contribution_score,
contribution_share_pct`. For biosphere rows `input_name` is the elementary flow and
`input_location` its compartment. The figures group the rows into Electricity and Compressed air (legend family *Electricity*); Steam, Diesel and Heat (*Fuels*); Chemicals, Reductants and Other materials (*Materials*); Direct emissions, i.e. all biosphere rows (*Emissions*; labelled Direct land use / Direct water use in those categories); and Tailings & Waste, Equipment & Infrastructure and Other (*Other*) — keyword rules on the input's reference product, defined in `analysis/utils/plotting/plot_style.py`. Areas are stacked in legend order.

---

## License

BSD 3-Clause — see [`LICENSE`](LICENSE). This covers the code and the results in this repository;
the ecoinvent background, premise, simpl_minerals, and the Lai et al. inventories carry their own licences.
