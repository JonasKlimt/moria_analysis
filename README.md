# Prospective LCA of nine mineral markets with moria

Prospective life-cycle assessment of nine mineral global markets (Al, Au, Co, Cu, Li, Ni, Pb, Zn,
graphite) from 2025 to 2050, using the [moria](https://github.com/JonasKlimt/moria) model.

> [!NOTE]
> This analysis is part of the publication:
> (...)

![Analysis workflow](workflow.png)

## Approach

The analysis combines three layers:

1. **Prospective background**: ecoinvent 3.10.1 cut-off transformed with
   [premise](https://github.com/polca/premise) (TIAM-UCL, SSP2-RCP45, 2025–2050; SSP2-RCP26 for 2025
   and 2050 as a sensitivity analysis).
2. **Parametrised foreground**: the mineral inventories of Lai et al. (2025) run through `moria`,
   which turns the parameter table into one foreground database plus a scenario difference file.
3. **Parameter projections**: technology diffusion rates (from `SI2_parameter_assumptions.xlsx`) and
   efficiency improvements (typed into `parameter_assumptions.xlsx`) with a low/medium/high band.
   Ore-grade projections come from the separate [`ore_grade`](https://github.com/JonasKlimt/ore_grade)
   repository.

Background and foreground are both evaluated in *superstructure mode*: one LCA is factorised once and
every background × foreground scenario is applied as a small matrix overlay, instead of writing one
database per scenario.

Impacts: climate change (IPCC 2021, GWP100), land use, water use, freshwater ecotoxicity and
acidification (EF v3.1).

## Installation

```bash
conda env create -f environment.yml
conda activate moria_analysis
```

`moria` is installed from GitHub, so `git` must be available. To run the notebooks, also install
`jupyterlab`.

## Data

| Data | Source |
| --- | --- |
| `data/inventories_Lai_et_al_2025/*.xlsx` | Lai et al., [10.5281/zenodo.15075067](https://doi.org/10.5281/zenodo.15075067). Not redistributed: download into that folder before notebook 02. |
| Background database | ecoinvent 3.10.1 cut-off (licensed). |
| `ore grade …` rows of `data/parameters/parameter_assumptions.xlsx` | [`ore_grade`](https://github.com/JonasKlimt/ore_grade) repository. |

## Reproducing the results

Run the notebooks in order from the `analysis/` folder. Shared settings (paths, Brightway names,
scenarios, functional units, impact methods) are in [`analysis/config.py`](analysis/config.py).

Notebook 01 needs credentials. Copy [`.env.example`](.env.example) to `.env` and fill in
`ECOINVENT_USERNAME`, `ECOINVENT_PASSWORD` and `PREMISE_KEY` (requested from the premise maintainers).

| Notebook | What it does |
| --- | --- |
| `01_create_bw_bg_dbs` | Brightway project, ecoinvent import, premise background superstructure and its scenario difference file. |
| `02_create_bw_fg_db` | Imports the Lai inventories as the foreground database and corrects waste inputs and missing fuel combustion emissions. |
| `03_run_moria` | Runs `moria` in superstructure mode: foreground superstructure database + scenario difference file. |
| `04_superstructure_lca` | LCA scores and first-tier contributions for all scenario combinations, plus the RCP26 sensitivity. Writes `results/tables/lca_results/`. |
| `05b_plot_route_contributions` | Contribution timeseries and parameter-effect figures. |

The committed results in `results/tables/lca_results/` let you run notebook 05b without the ecoinvent and premise credentials.

Two helper scripts:

```bash
python analysis/utils/parameters/extract_diffusion_rates.py
```

Re-extracts the diffusion rates from the SI excel into `parameter_assumptions.xlsx` (rerun notebooks
03 and 04 afterwards).

```bash
python analysis/utils/plotting/plot_parameter_projections.py
```

Draws the parameter projection figures into `results/figures/parameter_projections/`.


## License

BSD 3-Clause, see [`LICENSE`](LICENSE). This covers the code and results in this repository; the
ecoinvent background, premise, moria and the Lai et al. inventories carry their own licences.
