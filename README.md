# Simplified minerals LCA — parametrised superstructure pipeline

Prospective life-cycle assessment of nine mineral global markets (Al, Au, Co, Cu, Li, Ni, Pb, Zn,
graphite) from 2025 to 2050 using the simpl_minerals model (https://github.com/JonasKlimt/simpl_minerals)

> [!NOTE] 
> This analysis is part of the publication:
> (...)

![Analysis workflow](workflow.png)

The analysis combines three layers:

1. a **prospective background** — ecoinvent 3.10.1 cut-off transformed with
   [premise](https://github.com/polca/premise) into a superstructure database holding seven
   REMIND scenarios (SSP2-NDC 2025–2050 and SSP2-PkBudg650 2050);
2. a **parametrised foreground** — the mineral inventories of Lai et al. run through the
   [`simpl_minerals`](https://github.com/JonasKlimt/simpl_minerals) model, which
   turns parmaeters (ore grade, electrification, hydrogen heat, bio-based reductants,
   tailings valorisation, energy/material/recovery efficiency, water circularity, on-site
   renewables) into a single foreground superstructure database plus a scenario difference file;
3. **parameter projections** — logistic technology-diffusion curves, linear efficiency-improvement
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
  05b_plot_route_contributions.ipynb  route contribution timeseries + parameter-effect figures
  utils/
    superstructure_lca.py       superstructure LCA engine (SDF overlays on a factorised LCA)
    plotting.py                 data helpers + plotting functions for the result figures
    plot_style.py               canvas sizes, publication style, group colours and orderings
    extract_market_activity_names.py  global-market activity names -> market_activity_names.yml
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
      diffusion_assumptions.csv                start year, initial + target diffusion rate, quality
      diffusion_assumptions_calculated_r.csv   the above + fitted logistic growth rate r (generated)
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
      superstructure_bg_fg_contributions.csv  product-level contributions
    diffusion_rates/annual_diffusion_rates.csv
    efficiency_improvements/annual_efficiency_improvements.csv
  figures/
    parameter_effects/       2050 relative change per parameter: per-route detail + tornado
    contribution/            route contribution timeseries, and by_market/ one figure per commodity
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
| 5 | `05b_plot_route_contributions.ipynb` | Reads those two CSVs and writes the contribution timeseries (one figure for the two headline routes per commodity, plus one per commodity market) and the 2050 parameter-effect figures. | minutes |

The parameter projections are independent of the Brightway pipeline and can be run on their own:

```bash
python analysis/utils/parameter_projections.py
```

It reads the assumption tables in `data/parameters/`, refits the logistic diffusion curves, and
writes `diffusion_assumptions_calculated_r.csv`, the two annual-projection tables in
`results/tables/`, and the figures in `results/figures/parameter_projections/`. Internal
consistency checks (`self_check`, `self_check_efficiency`) run on every execution and fail loudly.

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

---

## License

BSD 3-Clause — see [`LICENSE`](LICENSE). This covers the code and the results in this repository;
the ecoinvent background, premise, simpl_minerals, and the Lai et al. inventories carry their own licences.
