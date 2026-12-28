"""
Step 40a: prepare every run of the evaluation workflow (evaluate-classification-model.yaml in
argo-workflow-defs/) whose model has been trained. The workflow evaluates a trained species
classifier on the withheld test plots. Step 40b submits one run at a time, and step 40c copies its
results back.

The runs are the rows of eval-runs.csv at the repo root (columns described in run_tables.py). Each
evaluates the model trained by the step 30 run in its train_run column, which the training workflow
uploaded to paths.trained_models_remote_folder/train-<train_run>. A model can be evaluated by
several runs. The evaluation workflow always uses the original labels, not the noisy ones. Runs
whose model isn't there yet are skipped and listed at the end, so rerun this script as more models
finish training. Rerunning it updates the runs already staged. If a model has been retrained, its
new version replaces the staged one, so don't rerun this while an evaluation of the old version is
running.

A run can score a model at coarser classes than it predicts (an l2 model at l4). The model's predictions
then have to be remapped as well as the reference labels, which takes the workflow parameter
PREDICTION_CLASS_REMAPPING_FILE. Such runs are skipped until the pinned copy of the workflow in
argo-workflow-defs/ has that parameter: without it, nearly every tree would be scored as wrong.

The Argo pods can't read the project data folder, and the evaluation workflow reads the model from
the Argo volume, not from S3. So this script copies each run's inputs into its run folder on the
Argo volume (paths.argo_eval_run_folder), downloads the model and its config from S3 into a model/
subfolder of it, then writes the workflow parameters, with those files' paths as the pods see them, to
a parameter file there, which 40b reads. The run folder's name, eval-<run>, is also used for the run's
results folder on the Argo volume and in 4_argo-outputs-model-eval/.

Inputs copied to each run folder:
  - the eval DATASETS_FILE written by 14_make-train-eval-datasets-files.py
  - the CLASS_REMAPPING_FILE for the run's class level, written by 13_make-class-remapping-files.py
  - the trained model's weights and config, from S3
Outputs: each run folder's inputs and parameter file. The workflow writes its results to the run's
results folder on the Argo volume (paths.argo_eval_results_folder), under
<workflow name>/<dataset id>/. 40c copies them to 4_argo-outputs-model-eval/eval-<run>/.

For an identical rerun, use `argo resubmit` or `argo retry` on the earlier workflow instead; the
inputs don't need copying again.
"""

import subprocess
import sys

from argo_utils import stage_inputs, workflow_uses_param, write_params_file
from path_config import paths, to_pod_path
from run_tables import CLASS_REMAPPING_FILES, EVAL_DATASETS_FILES, load_eval_runs

RUNS = load_eval_runs()

WORKFLOW_FILE_NAME = "evaluate-classification-model.yaml"
PREDICTION_REMAPPING_PARAM = "PREDICTION_CLASS_REMAPPING_FILE"

if "PLACEHOLDER" in paths.trained_models_remote_folder:
    sys.exit("Set paths.trained_models_remote_folder in path_config.py first.")

MODEL_FILTERS = ["--include", "*.pth", "--include", "*.py"]


def list_model_files(model_remote_folder):
    """List the .pth and .py files in a model's S3 folder. Empty if the folder doesn't exist."""
    result = subprocess.run(
        ["rclone", "lsf", "--recursive", "--files-only", model_remote_folder, *MODEL_FILTERS],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    if result.returncode == 3:  # rclone's exit code for "directory not found"
        return []
    if result.returncode != 0:
        sys.exit(f"Could not list {model_remote_folder}:\n{result.stderr}")
    return result.stdout.splitlines()


staged = []
skipped = {}  # run name: reason

for name, run in RUNS.items():
    print(f"\n----- {name} -----")
    run_folder = paths.argo_eval_run_folder(name)
    datasets_file = EVAL_DATASETS_FILES[run["eval_datasets"]]
    remapping_file = CLASS_REMAPPING_FILES[run["class_level"]]
    # Also deletes the run's old parameter file, so 40b can't submit a run that is skipped below
    pod = stage_inputs(run_folder, [datasets_file, remapping_file])

    remap_predictions = run["class_level"] != run["model_class_level"]
    if remap_predictions and not workflow_uses_param(
        WORKFLOW_FILE_NAME, PREDICTION_REMAPPING_PARAM
    ):
        skipped[name] = (
            f"scores an {run['model_class_level']} model at {run['class_level']}, which needs a "
            f"{PREDICTION_REMAPPING_PARAM} parameter in argo-workflow-defs/"
            f"{WORKFLOW_FILE_NAME}"
        )
        continue

    # The workflow takes one weights file and one config file, so the model's S3 folder must hold
    # exactly one of each.
    # TODO: once the layout of the training workflow's S3 output is known, include only the
    # checkpoint that is evaluated (e.g. best_*.pth) in MODEL_FILTERS rather than every .pth, if it
    # holds one per epoch.
    model_remote_folder = f"{paths.trained_models_remote_folder}/train-{run['train_run']}"
    model_files = list_model_files(model_remote_folder)
    weights = [f for f in model_files if f.endswith(".pth")]
    configs = [f for f in model_files if f.endswith(".py")]
    if not model_files:
        skipped[name] = f"no model at {model_remote_folder} yet"
        continue
    if len(weights) != 1 or len(configs) != 1:
        skipped[name] = (
            f"expected one .pth and one .py in {model_remote_folder}, found {len(weights)} and "
            f"{len(configs)} (see the TODO in this script)"
        )
        continue

    # Synced, not copied, so files left from an earlier model are deleted and model/ holds only this
    # model's files
    model_folder = run_folder / "model"
    print(f"Downloading the model from {model_remote_folder} to {model_folder}")
    subprocess.run(
        ["rclone", "sync", model_remote_folder, model_folder, *MODEL_FILTERS, "--progress"],
        check=True,
    )

    # Parameter names from evaluate-classification-model.yaml in ofo-argo (origin/main, 2026-12-20).
    # RESULTS_FOLDER is set so that this project's results are kept apart from other projects' (the
    # workflow's default is shared).
    # TODO: check them against the pinned copy once it is in argo-workflow-defs/, and decide on the
    # parameters left at their defaults (e.g. MISSION_TYPE, FILTER_DEAD_TREES).
    params = {
        "DATASETS_FILE": pod[datasets_file],
        "CLASS_REMAPPING_FILE": pod[remapping_file],
        "MODEL_PATH": to_pod_path(model_folder / weights[0]),
        "MODEL_CONFIG_PATH": to_pod_path(model_folder / configs[0]),
        "RESULTS_FOLDER": to_pod_path(paths.argo_eval_results_folder(name)),
    }
    if remap_predictions:
        # The l2 class names are themselves species codes in the l4 file, so the same file maps both
        # the reference labels and the l2 predictions to l4
        params[PREDICTION_REMAPPING_PARAM] = pod[remapping_file]
    write_params_file(run_folder, params)
    staged.append(name)

print(f"\nReady to submit with 40b: {', '.join(staged) or 'none'}")
for name, reason in skipped.items():
    print(f"Skipped {name}: {reason}")
