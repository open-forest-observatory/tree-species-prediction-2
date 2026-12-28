"""
Step 40: prepare every run of the evaluation workflow (evaluate-classification-model.yaml in
argo-workflow-defs/) whose model has been trained. The workflow evaluates a trained species
classifier on the withheld test plots. Prints the `argo submit` command for each run at
the end, to copy and run by hand. `argo submit` prints the workflow's name, which 41
takes to copy the results back once the workflow has succeeded.

The runs are the rows of eval-runs.csv at the repo root (columns described in utils/run_tables.py). Each
evaluates the model trained by the step 30 run in its train_run column, which the training workflow
uploaded to paths.trained_models_remote_folder/train-<train_run>. A model can be evaluated by
several runs. The evaluation workflow always uses the original labels, not the noisy ones. Runs
whose model isn't there yet are skipped and listed at the end, so rerun this script as more models
finish training. Rerunning it updates the runs already staged. If a model has been retrained, its
new version replaces the staged one, so don't rerun this while an evaluation of the old version is
running.

A run can score a model at coarser classes than it predicts (an l2 model at l4). The model's predictions
then have to be remapped as well as the reference labels, which takes the workflow parameter
PREDICTION_CLASS_REMAPPING_FILE. This script doesn't check that the workflow has that parameter, and
Argo may not complain if it doesn't. So before submitting such a run, confirm that the pinned copy in
argo-workflow-defs/ uses it: without it, nearly every tree would be scored as wrong.

The Argo pods can't read the project data folder, and the evaluation workflow reads the model from
the Argo volume, not from S3. So this script copies each run's inputs into its run folder on the
Argo volume (paths.argo_eval_run_folder), downloads the model and its config from S3 into a model/
subfolder of it, then writes the workflow parameters, with those files' paths as the pods see them, to
a parameter file there, which `argo submit` reads. The run folder's name, eval-<run>, is also used for
the run's results folder on the Argo volume and in 4_argo-outputs-model-eval/.

Inputs copied to each run folder:
  - the eval DATASETS_FILE written by 14_make-train-eval-datasets-files.py
  - the class remapping file from the reference species codes to the run's class level, written by
    13_make-class-remapping-files.py
  - if the run scores the model at coarser classes than it predicts, the class remapping file from
    the model's classes to those (e.g. l2 to l4), also written by 13
  - the trained model's weights and config, from S3
Outputs: each run folder's inputs and parameter file. The workflow writes its results to the run's
results folder on the Argo volume (paths.argo_eval_results_folder), under
<workflow name>/<dataset id>/. 41 copies them to 4_argo-outputs-model-eval/eval-<run>/.

For an identical rerun, use `argo resubmit` or `argo retry` on the earlier workflow instead; the
inputs don't need copying again.
"""

import subprocess
import sys

from utils.argo_utils import (
    prepare_run_folder,
    stage_input,
    submit_command,
    write_params_file,
)
from utils.run_tables import (
    EVAL_DATASETS_FILES,
    PREDICTION_REMAPPING_FILES,
    REFERENCE_REMAPPING_FILES,
    load_eval_runs,
)

from path_config import paths, to_pod_path

RUNS = load_eval_runs()

WORKFLOW_FILE_NAME = "evaluate-classification-model.yaml"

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
submit_commands = []
skipped = {}  # run name: reason

for run_name, run_config in RUNS.items():
    print(f"\n----- {run_name} -----")
    run_folder = paths.argo_eval_run_folder(run_name)
    datasets_file = EVAL_DATASETS_FILES[run_config["eval_datasets"]]
    reference_remapping_file = REFERENCE_REMAPPING_FILES[run_config["eval_class_level"]]
    remap_predictions = run_config["eval_class_level"] != run_config["train_class_level"]

    # Copy the inputs to the run folder, and get the copies' paths as the pods see them
    prepare_run_folder(run_folder)
    datasets_file_pod = stage_input(datasets_file, run_folder)
    reference_remapping_file_pod = stage_input(reference_remapping_file, run_folder)
    if remap_predictions:
        prediction_remapping_file = PREDICTION_REMAPPING_FILES[
            run_config["train_class_level"], run_config["eval_class_level"]
        ]
        prediction_remapping_file_pod = stage_input(prediction_remapping_file, run_folder)

    # The workflow takes one weights file and one config file, so the model's S3 folder must hold
    # exactly one of each.
    # TODO: once the layout of the training workflow's S3 output is known, include only the
    # checkpoint that is evaluated (e.g. best_*.pth) in MODEL_FILTERS rather than every .pth, if it
    # holds one per epoch.
    model_remote_folder = f"{paths.trained_models_remote_folder}/train-{run_config['train_run']}"
    model_files = list_model_files(model_remote_folder)
    weights = [f for f in model_files if f.endswith(".pth")]
    configs = [f for f in model_files if f.endswith(".py")]
    if not model_files:
        skipped[run_name] = f"no model at {model_remote_folder} yet"
        continue
    if len(weights) != 1 or len(configs) != 1:
        skipped[run_name] = (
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

    # Parameter names from evaluate-classification-model.yaml in ofo-argo (branch
    # dy/label-suffix-and-prediction-remap, 2026-12-28).
    # RESULTS_FOLDER is set so that this project's results are kept apart from other projects' (the
    # workflow's default is shared).
    # TODO: check them against the pinned copy once it is in argo-workflow-defs/, and decide on the
    # parameters left at their defaults (e.g. MISSION_TYPE, FILTER_DEAD_TREES).
    params = {
        "DATASETS_FILE": datasets_file_pod,
        "REFERENCE_CLASS_REMAPPING_FILE": reference_remapping_file_pod,
        "MODEL_PATH": to_pod_path(model_folder / weights[0]),
        "MODEL_CONFIG_PATH": to_pod_path(model_folder / configs[0]),
        "RESULTS_FOLDER": to_pod_path(paths.argo_eval_results_folder(run_name)),
    }
    if remap_predictions:
        params["PREDICTION_CLASS_REMAPPING_FILE"] = prediction_remapping_file_pod
    write_params_file(run_folder, params)
    staged.append(run_name)
    submit_commands.append(submit_command(WORKFLOW_FILE_NAME, run_folder))

print(f"\nStaged {len(staged)} runs: {', '.join(staged) or 'none'}")
for run_name, reason in skipped.items():
    print(f"Skipped {run_name}: {reason}")

if submit_commands:
    print("\nTo submit the staged runs, use these commands:\n")
    print("\n".join(submit_commands))
