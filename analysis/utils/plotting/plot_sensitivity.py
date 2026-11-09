"""Sensitivity-analysis figures: the parameter-effects figures for a second background pathway.

Reads ``config.SENSITIVITY_RESULTS_TOTAL_CSV`` (notebook 04) and draws the sina-dot panel figure and the
route x parameter heat maps of ``plot_parameter_effects`` into ``cfg.PARAMETER_EFFECTS_SENSITIVITY_FIG_DIR``.
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import config as cfg
from utils.plotting import plot_parameter_effects as pe
from utils.plotting import plot_style as ps


def plot_sensitivity_parameter_effects(
    pathway: str = cfg.SENSITIVITY_BG_PATHWAY,
    year: int = 2050,
    cases: list[str] | None = None,
    csv_path: Path | None = None,
) -> dict[str, Path]:
    """Draw the parameter-effects sina figure and the heat maps for the sensitivity background.

    Both are measured against the background-only score of ``pathway`` in ``year``; the background change
    is that pathway's 2025 -> ``year`` change. One heat map per impact category and ambition case.

    Args:
        pathway: Background pathway of the scenarios in the CSV.
        year: Scenario year.
        cases: Ambition cases of the heat maps; defaults to all of ``ps.PARAMETER_EFFECTS_CASE_ORDER``.
        csv_path: The results CSV; defaults to ``cfg.SENSITIVITY_RESULTS_TOTAL_CSV``.

    Returns:
        The saved PNG path per figure: "sina" and "<abbrev>_<case>" (e.g. "CC_low") per heat map.

    Raises:
        ValueError: If a scenario or baseline is missing from the CSV.
    """
    csv_path = csv_path or cfg.SENSITIVITY_RESULTS_TOTAL_CSV
    paths = {"sina": cfg.PARAMETER_EFFECTS_SENSITIVITY_FIG}

    effects = pe.load_parameter_effects(year, csv_path, pathway=pathway)
    plt.close(pe.plot_parameter_effects(effects, year, paths["sina"]))

    fu_df = pe.heatmap_routes()
    for case in ps.PARAMETER_EFFECTS_CASE_ORDER if cases is None else cases:
        for category in pe.CATEGORY_KEYS:
            abbrev = ps.IMPACT_CATEGORY_ABBREV[category]
            path = paths[f"{abbrev}_{case}"] = cfg.heatmap_fig_path(
                abbrev, cfg.PARAMETER_EFFECTS_SENSITIVITY_HEATMAP_DIR, case
            )
            matrix = pe.load_route_parameter_matrix(year, case, category, csv_path, fu_df, pathway=pathway)
            plt.close(pe.plot_route_parameter_heatmap(matrix, fu_df, path, impact_category=category))
    return paths
