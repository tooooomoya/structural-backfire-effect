# notebooks/ — paper reproduction

Activate the project virtual environment and run the notebooks in Jupyter. Their
bootstrap cells locate the repository root. Notebooks 02–06 use saved data.
Notebook 01 generates small network-only samples with Java.

| Notebook | Artifact | Data source |
|---|---|---|
| `00_build_summary.ipynb` | Per-condition summary CSVs | Raw `run_*_dir_*` directories and their simulation configuration |
| `01_network_metrics.ipynb` | Network metrics table | `dynamics.NetworkDump` |
| `02_empirical_validation.ipynb` | SF1–SF3 | `emp-valid/stylized_facts_comparison.csv` by default |
| `03_backfire_appearance.ipynb` | Fig. 1 | Baseline Holme–Kim cell below |
| `04_backfire_mechanism.ipynb` | Mechanism table and figures | Baseline Holme–Kim cell below |
| `05_sensitivity_dose_response.ipynb` | Sensitivity and dose-response figures and tables | `results/summary/*/*/*/` |
| `06_hub_centrality_topology_contrast.ipynb` | Network and hub comparison | `results/summary/*/*/*/` |

The baseline is `results/summary/HolmeKim/A_1_m_2_pt_0.3/b0e6b032/` (m = 2,
stubbornness 0.7, opinion prevalence 0.5). Notebooks 03–05 use simulation steps
19,000–19,999 for the pre-intervention posting baseline. The archived 125-cell
sweep provides the per-step-bin summaries for the cross-condition analyses.

Notebook 00 defaults to `results/` as the raw input, `results/summary/` as the
output, and `config.yaml` as provenance. Set `BACKFIRE_RUNS_DIR`,
`BACKFIRE_SUMMARY_DIR`, and `BACKFIRE_RUN_CONFIG` to rebuild a single experiment in
a separate output directory. The source directory must contain both directions
for each seed. Qualifying seeds must have complete output through step 40,000.

Run `python analyze_ablation.py` and `python analyze_robustness.py` from the
repository root to regenerate the revision experiment summaries.
