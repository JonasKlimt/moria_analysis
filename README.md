# Simplified minerals LCA — parametrised superstructure pipeline

Prospective life-cycle assessment of nine mineral global markets (Al, Au, Co, Cu, Li, Ni, Pb, Zn,
graphite) from 2025 to 2050 using the simpl_minerals model (https://github.com/JonasKlimt/simpl_minerals)

> [!NOTE] 
> This analysis is part of the publication:
> (...)

![Analysis workflow](workflow.png)

# TODO: make this publciation ready: add a section how to replicate this study
This repository generates the life-cycle assessment (LCA) results for the paper through a five-notebook pipeline. All shared settings (Brightway project, database names, scenarios, functional units, impact methods, paths) live in `analysis/config.py`.

1. **01_create_bw_bg_dbs** – build the Brightway project and the *background* superstructure database and scenario difference file (SDF) with premise.
2. **02_create_bw_fg_db** – import the mineral inventories (Lai et al., 2026) as the *foreground* database, linked to the background superstructure.
3. **03_run_superstructure_mode** – run the *simpl_minerals* model in superstructure mode, producing the foreground superstructure database + its SDF.
4. **04_superstructure_lca** – compute LCA scores and contributions for every background × foreground scenario combination and save them.
5. **05_plot_results** – generate the total-score and product-contribution figures.

The whole result calculation uses the **superstructure approach** for both background and foreground: one background database + one foreground database, each with a scenario difference file, are overlaid to obtain every scenario without writing a database per scenario.

---

The analysis combines three layers:

1. a **prospective background** — ecoinvent 3.10.1 cut-off transformed with
   [premise](https://github.com/polca/premise) into a superstructure database holding seven
   REMIND scenarios (SSP2-NDC 2025–2050 and SSP2-PkBudg650 2050);
2. a **parametrised foreground** — the mineral inventories of Lai et al. run through the
   [`simpl_minerals`](https://github.com/JonasKlimt/simpl_minerals) model, which
   turns parmaeters (ore grade, electrification, hydrogen heat, bio-based reductants,
   tailings valorisation, energy/material/recovery efficiency, water circularity, on-site
   renewables) into a single foreground superstructure database plus a scenario difference file;
3. **parameter projections** — technology-diffusion rates (taken from the supplementary
   information, `SI2_parameter_assumptions.xlsx`), linear efficiency-improvement
   trajectories and ore-grade decline scenarios that give each parameter its 2025–2050 storyline and
   its low/mid/high uncertainty band.

Both layers are evaluated in *superstructure mode*: one LCA is factorised once and every
background × foreground scenario combination is applied as a small matrix overlay, which makes
several hundred scenario combinations tractable.

Two scenario families are calculated:

- **`_TL` (technological limit)** — one lever pushed to its technical limit at a time, against the
  2025 and 2050 SSP2-NDC backgrounds. Isolates what each parameter can contribute.
- **`_PA` (plausible assumptions)** — grouped levers following low/medium/high ambition
  trajectories for every five-year step 2025→2050, each matched with the background scenario of
  the same year. Shows plausible trajectories rather than technical limits.

Impacts are reported for climate change (IPCC 2021, GWP100 incl. H and biogenic CO₂), land use,
water use, freshwater ecotoxicity and acidification (EF v3.1).

---

## Repository structure

```
analysis/
  config.py                     all shared settings: paths, Brightway names, scenarios,
                                functional units, impact methods -- edit here, not in the notebooks
  01_create_bw_bg_dbs.ipynb     Brightway project + ecoinvent import + premise background superstructure
  02_create_bw_fg_db.ipynb      import the mineral inventories as one foreground database
  03_run_simpl_minerals.ipynb   run the parametrised model -> foreground superstructure + SDF
  04_superstructure_lca.ipynb   background x foreground LCA -> total scores + contributions
  05b_plot_route_contributions.ipynb  contribution timeseries (all impact categories) + parameter-effect figures
  utils/
    superstructure_lca.py       superstructure LCA engine (SDF overlays on a factorised LCA)
                                + first-tier contribution analysis
    plotting.py                 shared helpers: functional units, scenarios, impact categories
    plot_contribution.py        contribution timeseries figures, one set per impact category
    plot_parameter_effects.py   2050 parameter-effect figures (per-route detail + tornado)
    plot_style.py               canvas sizes, publication style, group colours and orderings
    extract_market_activity_names.py  global-market activity names -> market_activity_names.yml
    extract_diffusion_rates.py  SI excel -> technology_diffusion_rates.csv + parameter_assumptions.xlsx
    parameter_projections.py    standalone: diffusion / efficiency / ore-grade projections
  export/                       premise + parametrisation intermediates (gitignored, regenerated)

data/
  inventories_Lai_et_al_2026/   mineral inventories -- download from Zenodo, see below
    market_activity_names.yml   global-market activity names + their exchanged datasets, as
                                (name, reference product) pairs (generated; tracked by git)
  parameters/
    parameter_assumptions.xlsx  the parameter table read by the parametrised model
    parameter_quality.yml       quality rating (High/Mid/Low) per parameter, used to order figures
    technology_diffusion_assumptions/
      SI2_parameter_assumptions.xlsx           supplementary information: diffusion rate scenarios
                                               per technology (sheet "S2.2 Parameter scenarios")
      technology_diffusion_rates.csv           annual low/med/high diffusion rate per technology,
                                               2025-2050 (extracted from the SI excel; generated)
    efficiency_assumptions/
      efficiency_parameter_assumption.csv      low/mid/high %/yr improvement per parameter and stage
    ore_grade_assumptions/
      scenario_production_ore_grade_average.csv  ore-grade decline scenarios (min/mid/max)
                                                 (gold: see note below)
      weighted_ore_grade_summary.csv             historic weighted-average ore grades, 1991-2025

results/
  tables/
    lca_results/
      superstructure_bg_fg_lca_results.csv    total scores per scenario combination
      superstructure_bg_fg_contributions.parquet  first-tier contributions (see below)
    efficiency_improvements/annual_efficiency_improvements.csv
  figures/
    parameter_effects/       2050 relative change per parameter: per-route detail + tornado
    contribution_over_time/  one folder per impact category (CC, LU, WU, EcoTox, Acid): the
                             selected-routes timeseries, and all/ one figure per commodity
    parameter_projections/   overview figure + diffusion_rates/ and efficiency_improvements/
```

`config.PATHWAY_FIG_DIR` (`results/figures/pathway/`) is still registered but no notebook currently
writes to it; the pathway-of-ambition trajectories are shown in the contribution timeseries instead.

---

## Data sources

| Location | Source |
| --- | --- |
| `data/inventories_Lai_et_al_2026/` | Lai et al., mineral supply-chain life cycle inventories. Version 0, [10.5281/zenodo.15075067](https://doi.org/10.5281/zenodo.15075067), 25 November 2025 — <https://zenodo.org/records/15075067>. **Not redistributed here**; download the `*.xlsx` files into that folder before running notebook 02. |
| `data/parameters/ore_grade_assumptions/` | Generated by the ore-grade projection pipeline: <https://github.com/JonasKlimt/ore_grade>. |

> **Gold caveat:** gold's projection rests on an ore-grade-vs-time regression only. Its min/max band is an arbitrary widening of ±20 % around the mid value in 2025 to ±80 % in 2050 (linear interpolation), not a scenario spread as for the other commodities. Treat it as insufficient data.
| Foreground model (notebook 03) | `simpl_minerals`, the parametrised mineral LCI model: <https://github.com/JonasKlimt/simpl_minerals>. |
| Background database | ecoinvent 3.10.1 cut-off (licensed; requires an ecoinvent account) transformed with [premise](https://github.com/polca/premise). |

---

## Installation

The published results were produced with Python 3.11.13 (conda environment `premise_bw25`).
All dependencies and their exact versions are pinned in [`pyproject.toml`](pyproject.toml).

```bash
conda create -n simpl_minerals python=3.11
```

```bash
conda activate simpl_minerals && pip install -e ".[notebooks]"
```

`pyproject.toml` installs `simpl_minerals` straight from GitHub, so `git` must be
available. Drop the `[notebooks]` extra if you only want to run
`analysis/utils/parameter_projections.py`.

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
| 1 | `01_create_bw_bg_dbs.ipynb` | Creates the Brightway project, imports ecoinvent 3.10.1, runs premise over all seven scenarios and writes the background superstructure database + scenario difference file. Adds the premise GWP method. | hours |
| 2 | `02_create_bw_fg_db.ipynb` | Imports every `.xlsx` in `data/inventories_Lai_et_al_2026/` into one foreground database linked to the background, de-duplicating activity codes. | minutes |
| 3 | `03_run_simpl_minerals.ipynb` | Runs `simpl_minerals` in superstructure mode over `parameter_assumptions.xlsx`, writing the foreground superstructure database and its scenario difference file. | minutes |
| 4 | `04_superstructure_lca.ipynb` | Calculates every combination in `config.SCENARIO_COMBINATIONS`, for every activity in `market_activity_names.yml`, and writes `results/tables/lca_results/`. | ~1 hour |
| 5 | `05b_plot_route_contributions.ipynb` | Reads those two result files and writes the contribution timeseries for every impact category (one figure for the two headline routes per commodity, plus one per commodity market) and the 2050 parameter-effect figures. | minutes |

The technology diffusion rates are not modelled in this repository but taken verbatim from the
supplementary information (`data/parameters/technology_diffusion_assumptions/SI2_parameter_assumptions.xlsx`).
After changing that excel, re-extract them:

```bash
python analysis/utils/extract_diffusion_rates.py
```

This writes `technology_diffusion_rates.csv` and updates the diffusion parameters in
`parameter_assumptions.xlsx` (`default`, the single-lever `<lever> 2050 (low|med|high)` columns and
the `all parameters <year> (…)` columns), so notebooks 03 and 04 must be re-run afterwards.

The parameter projections are independent of the Brightway pipeline and can be run on their own:

```bash
python analysis/utils/parameter_projections.py
```

It reads the diffusion-rate CSV and the assumption tables in `data/parameters/`, and writes the
annual efficiency table in `results/tables/` and the figures in
`results/figures/parameter_projections/`. Internal consistency checks (`check_diffusion_rates`,
`self_check_efficiency`) run on every execution and fail loudly.

`data/inventories_Lai_et_al_2026/market_activity_names.yml` — the list of global-market activities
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
`input_location` its compartment. The figures group the rows into Electricity and Compressed air (legend family *Electricity*); Steam, Diesel and Heat (*Fuels*); Chemicals, Reductants and Other materials (*Materials*); Direct emissions, i.e. all biosphere rows (*Emissions*; labelled Direct land use / Direct water use in those categories); and Tailings & Waste, Equipment & Infrastructure and Other (*Other*) — keyword rules on the input's reference product, defined in `analysis/utils/plot_style.py`. Areas are stacked in legend order.

---

## License

BSD 3-Clause — see [`LICENSE`](LICENSE). This covers the code and the results in this repository;
the ecoinvent background, premise, simpl_minerals, and the Lai et al. inventories carry their own licences.
