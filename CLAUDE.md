# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A prospective LCA pipeline (not an installable package) for nine mineral global markets, 2025–2050.
It stitches together three layers, each with its own upstream source:

1. **Prospective background** — ecoinvent 3.10.1 cut-off transformed by [premise](https://github.com/polca/premise)
   into *one* superstructure database holding seven REMIND scenarios.
2. **Parametrised foreground** — the Lai et al. mineral inventories run through
   [`simpl_minerals`](https://github.com/JonasKlimt/simpl_minerals) (a pip dependency from GitHub,
   developed in the sibling `../simpl_minerals/` folder), which turns the parameter table into *one*
   foreground superstructure database plus a scenario difference file (SDF).
3. **Parameter projections** — logistic diffusion curves, linear efficiency trajectories and
   ore-grade decline scenarios. Standalone; the ore-grade inputs come from the sibling
   `../ore_grade/` repo. **Not wired into the LCA calculations** — the LCA reads
   `parameter_assumptions.xlsx` directly.

## Environment and commands

Use the **`premise_bw25`** conda environment (Python 3.11.13) — the environment the published results
were produced with, and the only one with the full Brightway + matplotlib stack. `pyproject.toml`
pins every version; `pip install -e ".[notebooks]"` installs dependencies only.

There are no tests, no linter and no build step. The two runnable scripts are self-checking and fail
loudly:

```bash
conda run -n premise_bw25 python analysis/utils/parameter_projections.py
```

```bash
conda run -n premise_bw25 python analysis/utils/extract_market_activity_names.py
```

The first refits the diffusion curves and rewrites the projection tables and figures (runs
`self_check` / `self_check_efficiency` on every execution). The second regenerates
`data/inventories_Lai_et_al_2026/market_activity_names.yml` from the inventory Excels — needed only
when the inventories change.

Notebooks: `conda run -n premise_bw25 jupyter lab`, then run them from the `analysis/` folder.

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
| `02_create_bw_fg_db.ipynb` | all `data/inventories_Lai_et_al_2026/*.xlsx` merged into one foreground DB (`cfg.FG_DB`), codes de-duplicated and exchanges relinked |
| `03_run_simpl_minerals.ipynb` | `parametrize_inventories(..., superstructure=True)` → `cfg.SUPERSTRUCTURE_DB` + foreground SDF |
| `04_superstructure_lca.ipynb` | `run_superstructure_lca_combined` over `cfg.SCENARIO_COMBINATIONS` → the two result CSVs |
| `05b_plot_route_contributions.ipynb` | contribution timeseries, per-market figures, parameter-effect figures |

`03_run_simpl_minerals.ipynb` and `05b_plot_route_contributions.ipynb` replaced the earlier
`03_run_superstructure_mode.ipynb` and `05_plot_results.ipynb`; the old names survive only in git
history. `results/figures/pathway/` and `cfg.PATHWAY_FIG_DIR` are a leftover of the retired notebook
05 — the path is still registered but nothing writes to it.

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

- Background scenario strings: `"remind - SSP2-NDC - 2050"` — built from `PREMISE_SCENARIOS`, exactly
  as premise writes them into the background SDF.
- Foreground scenario strings: `"<lever> 2050 (low|med|high)"` and
  `"<ore grade|all parameters> <year> (low|med|high)"` — these are the *column names* of
  `data/parameters/parameter_assumptions.xlsx`, sheet `parameters`.
- `METHODS` tuples must match the methods registered in the Brightway project; the LCA runner raises
  otherwise.

### Functional units are (name, reference product) pairs, never names alone

A few dataset names are shared by two genuinely different activities (e.g. a multi-output Pb/Zn mine
allocated once per output metal). Only the pair disambiguates, and the pair is exactly how
`simpl_minerals` links technosphere exchanges. Notebook 04 runs **every** pair in
`market_activity_names.yml` as a functional unit and cross-checks `cfg.FUNCTIONAL_UNITS` (a curated
subset) against it. The results CSVs, however, store a *name* in `functional_unit`, qualified with the
reference product only where the name is ambiguous among those actually run — see `_build_fu_labels`.
`plotting.resolve_contribution_fus` maps a config entry to that `csv_label`.

## Result schema

- `superstructure_bg_fg_lca_results.csv`: `scenario_bg, scenario_fg, functional_unit, impact_category, score`
- `superstructure_bg_fg_contributions.csv`: the same keys plus `reference_product, contribution_score, contribution_share_pct`

`scenario_fg` is empty for the background-only baseline row of each background scenario — that row is
the denominator for every relative-change figure. Contributions below `contrib_min_share` (1%) are
folded into an `"other"` row, which `classify_product` maps to the `others` group.

## Figures

`analysis/utils/plot_style.py` encodes the target journal's (ES&T) requirements: canvas width in mm,
Arial, 0.6 pt spines, 0.5 pt minimum line weight, 600 dpi. Call `apply_style()` once per notebook.

**Never pass `dpi=` or `bbox_inches="tight"` to `savefig`** — the style sets `savefig.dpi` and
`savefig.bbox = "standard"` deliberately, and `tight` crops the fixed canvas and shifts tick
locations. Canvas sizes are fixed in mm under constrained layout; adjust the mm constants rather than
the figure size.

Contribution-group membership, order, colours and the parameter grouping/labels/thresholds are all
tables in `plot_style.py`, read by `plotting.py`. Add a group there, not in the plotting function.
Note `_diverging_stack`: positive layers stack up from zero and negative ones down, because a plain
`stackplot` paints positives over negatives (several levers produce avoided burden).

`plotting.py` is ~1100 lines and carries a `TODO` to split it per plot type.

## Data that is not in git

- `data/inventories_Lai_et_al_2026/*.xlsx` — download from Zenodo (10.5281/zenodo.15075067). Only
  `README.md` and `market_activity_names.yml` are tracked.
- `analysis/export/` — premise logs, change/scenario reports and the ~245 MB background SDF;
  regenerated by notebooks 01 and 03.
