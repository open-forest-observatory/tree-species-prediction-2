# tree-species-prediction-2
Data science project to evaluate and optimize methods for taxonomically classifiying mapped trees using UAV imagery and computer vision

## Setup
The scripts in `workflow/` import shared paths from `path_config.py` at the repo root. Installing the repo into a Python environment makes that import work from any folder, and installs the Python packages the scripts need (listed in `pyproject.toml`). Create an environment with only Python in it, then install the repo into it:

```
conda create -n species-pred python=3.12
conda activate species-pred
python -m pip install -e /ofo-share/repos/derek/tree-species-prediction-2
```

The `-e` (editable) flag means edits to `path_config.py` take effect immediately, with no reinstall.

Check the setup from any folder with `python -c "from path_config import paths; print(paths.data_root_folder)"`, which prints the data folder.

Other tools that must be configured, not installed by pip:
- `rclone`, with a `js2s3:` remote for the OFO S3 bucket (`06`, `11`, `40a`)
- the `argo` CLI and access to the Argo cluster (`10b`, `30b`, `40b`)
- R (`90`). TODO: list the packages and any API keys it needs once `90_PLACEHOLDER_make-plot-map.R` is rewritten.

To change a path, edit it in `path_config.py`. The paths in the data tree are built from `data_root_folder`, so changing it moves them all. The exception is the location of the Argo run folders, which the b scripts also hardcode.

### Runs
The training and evaluation runs are defined in two tables at the repo root, `train-runs.csv` (one row per model) and `eval-runs.csv` (one row per evaluation of a model; a model can have several). To add or change a run, edit the tables; `30a`, `40a` and `40c` read them. The columns are described in `workflow/run_tables.py`.

### Argo steps
Each Argo workflow is split into steps:
- **a** (Python): takes no arguments. For every run of the workflow, copies the run's inputs into its run folder on the Argo volume, and writes the workflow parameters, with the paths as the Argo pods see them, to `argo-params.json` there. `40a` skips runs whose model isn't trained yet, so rerun it as models finish. It also skips runs that score an l2 model at l4 until the pinned evaluation workflow has a `PREDICTION_CLASS_REMAPPING_FILE` parameter. Likewise, `30a` skips the noisy-labels runs until the pinned training workflow has a `MATCHED_TREES_FILE_SUFFIX` parameter.
- **b** (shell): submits one run with `argo submit --parameter-file`. `30b` and `40b` take the run's name (e.g. `30b_ARGO_submit-train-classification-model.sh subset-1`); `10b` has only one run, so it takes no arguments.
- **c** (Python, evaluation only): copies the results from the Argo volume into the data tree, once you've checked in Argo that the run succeeded.

The a and c steps share the helpers in `workflow/argo_utils.py`. They import it without any install, because Python looks for imports in the folder of the script being run.

## Data
This repo holds code only. All data is under `/ofo-share/project-data/species-prediction-project_2/`, in numbered folders that follow the flow of the work. The paths of every file are set in `path_config.py`.

```
0_inputs-provided/                        # files maintained by hand or copied in from elsewhere
1_data-prep-intermediate/                 # files written by scripts and read by later scripts
2_argo-inputs-generated/                  # files written by scripts for the Argo workflows
3_argo-outputs-data-prep/                 # README only: the data prep outputs are on S3 (below)
4_argo-outputs-model-eval/                # evaluation results, one subfolder per run, copied from the Argo volume by `40c`
5_eval-summaries/                         # tables and figures computed from the evaluation results
```

Argo inputs written by scripts are in `2_argo-inputs-generated/`. Argo inputs maintained by hand, such as the model configs, are in `0_inputs-provided/`. The Argo pods can't read this tree, so before each run its input files are copied into a run folder under `/ofo-share/argo-data/argo-input/species-prediction-2/`. The evaluation workflow writes its results to `/ofo-share/argo-data/argo-output/species-prediction-2/<run-name>/<workflow-name>/`; `40c_copy-eval-results.py` copies them into `4_argo-outputs-model-eval/<run-name>/`.

The training workflow's outputs (model weights, config and logs) stay on S3, in the folder each training run uploads to. `40a` downloads the model from there.

The data prep workflow's outputs, the chips and matched trees of each `{hn}_{lo}_{plot}` dataset, are on the public S3 bucket at `ofo-public/drone/training-data_01/`. They are too large to copy into this tree. `1_data-prep-intermediate/matched-trees/` holds a copy of the matched trees, downloaded by `11_download-matched-trees.py`.

### Provided inputs
| File in `0_inputs-provided/` | Used by | Source |
|---|---|---|
| `ground-reference/ofo_ground-reference_plots.gpkg` | `04`, `05`, `12`, `14`, data prep workflow | OFO ground-reference data. Its `withhold_from_training` column defines the test set: plots set to `True` are withheld from training and used for evaluation. |
| `ground-reference/ofo_ground-reference_trees.gpkg` | data prep workflow | OFO ground-reference data |
| `selected-composites-polygons.gpkg` | `04` | `ofo-public/drone/mission-composites_01/selected-composites-polygons.gpkg` on S3, made by `pair_missions.py` in ofo-argo (`docker-workflow-utils/manually-run-utilities/`) |
| `north-yuba-area.kml` | `05` | `/ofo-share/project-data/species-prediction-project/raw/north_yuba_area.kml` |
| `species-lumping-crosswalk.csv` | `12`, `13` | Made by hand from the full L1–L4 crosswalk (`/ofo-share/project-data/species-prediction-project/intermediate/species_class_crosswalk.csv`, originally made by `01_determine_species_classes.py` in tree-species-prediction), keeping only the species in the paper's 8 L2 classes (ABCO, ABMA, CADE27, NODE3, PICO, PILA, PIPJ, PSME), with their L2 and L4 classes. These are the classes of the January 2026 models (`L2_CLASSES` in `1_data_prep/final_corrected_full_data_mmpretrain.py` on branch `feature/AP/one-off-scripts` of tree-species-prediction). |
| `models-and-model-configs/species-model-config.py` | training workflow | Written by hand; its resize size comes from `18` |
| `models-and-model-configs/dead-live-model-config.py` and `dead-live-model.pth` | data prep workflow | `/ofo-share/project-data/species-prediction-project/models/`, from an earlier project |
