"""
Step 40a: prepare a run of the evaluation workflow (evaluate-classification-model.yaml in
argo-workflow-defs/), which evaluates a trained species classifier on the withheld test plots.
Step 40b submits it, and step 40c copies its results back.

Usage: python 40a_stage-evaluate-classification-model-inputs.py <run> <model S3 folder>
  <run>: full, yuba, full-l4, subset-NN or noisylabels-N
  full:    evaluate on all test datasets (paths.eval_datasets_file), with l2 classes
  yuba:    evaluate on the North Yuba test datasets only (paths.eval_datasets_yuba_file), with l2
           classes
  full-l4: evaluate on all test datasets, with l4 classes (paths.class_remapping_l4_file). For the
           model trained by the full-l4 run of step 30.
  subset-NN: evaluate on all test datasets, with l2 classes (the same inputs as full). For the
           model trained by the same subset-NN run of step 30.
  noisylabels-N: evaluate on all test datasets, with l2 classes (the same inputs as full). For the
           model trained by the same noisylabels-N run of step 30. The evaluation workflow always
           uses the original labels, not the noisy ones.
  <model S3 folder>: the folder the training workflow (step 30) uploaded the model to, i.e. its
    MODEL_UPLOAD_DIR_S3, as an rclone path (e.g. js2s3:<bucket>/<folder>/train-full)

The Argo pods can't read the project data folder, and the evaluation workflow reads the model from
the Argo volume, not from S3. So this script copies the run's inputs into its run folder on the
Argo volume (paths.argo_eval_full_run_folder, argo_eval_yuba_run_folder,
argo_eval_full_l4_run_folder, argo_eval_subset_run_folder or argo_eval_noisy_labels_run_folder),
downloads the model and its config from S3 into a model/ subfolder of it, then writes the workflow
parameters, with those files' paths as the pods see them, to a parameter file there. It prints the
40b command to run next. The run folder's name (eval-full, eval-yuba, eval-full-l4, eval-subset-NN
or eval-noisylabels-N) is the run name, also used for the run's results folder on the Argo volume
and in 4_argo-outputs-model-eval/.

Inputs copied to the run folder:
  - the eval DATASETS_FILE written by 14_make-train-eval-datasets-files.py
  - the CLASS_REMAPPING_FILE for the run's class level, written by 13_make-class-remapping-files.py
  - the trained model's weights and config, from S3
Outputs: the run folder's inputs and parameter file. The workflow writes its results to the run's
results folder on the Argo volume (paths.argo_eval_full_results_folder,
argo_eval_yuba_results_folder, argo_eval_full_l4_results_folder, argo_eval_subset_results_folder or
argo_eval_noisy_labels_results_folder), under <workflow name>/<dataset id>/. 40c copies them to
4_argo-outputs-model-eval/<run name>/.

For an identical rerun, use `argo resubmit` or `argo retry` on the earlier workflow instead; the
inputs don't need copying again.
"""

import argparse
import subprocess
import sys
from pathlib import Path

from argo_utils import stage_inputs, write_params_file
from path_config import N_NOISY_LABELS_VERSIONS, N_TRAIN_SUBSETS, paths, to_pod_path

RUNS = {
    "full": dict(
        run_folder=paths.argo_eval_full_run_folder,
        results_folder=paths.argo_eval_full_results_folder,
        datasets_file=paths.eval_datasets_file,
        remapping_file=paths.class_remapping_l2_file,
    ),
    "yuba": dict(
        run_folder=paths.argo_eval_yuba_run_folder,
        results_folder=paths.argo_eval_yuba_results_folder,
        datasets_file=paths.eval_datasets_yuba_file,
        remapping_file=paths.class_remapping_l2_file,
    ),
    "full-l4": dict(
        run_folder=paths.argo_eval_full_l4_run_folder,
        results_folder=paths.argo_eval_full_l4_results_folder,
        datasets_file=paths.eval_datasets_file,
        remapping_file=paths.class_remapping_l4_file,
    ),
}
for i in range(1, N_TRAIN_SUBSETS + 1):
    RUNS[f"subset-{i:02d}"] = dict(
        run_folder=paths.argo_eval_subset_run_folder(i),
        results_folder=paths.argo_eval_subset_results_folder(i),
        datasets_file=paths.eval_datasets_file,
        remapping_file=paths.class_remapping_l2_file,
    )
for i in range(1, N_NOISY_LABELS_VERSIONS + 1):
    RUNS[f"noisylabels-{i}"] = dict(
        run_folder=paths.argo_eval_noisy_labels_run_folder(i),
        results_folder=paths.argo_eval_noisy_labels_results_folder(i),
        datasets_file=paths.eval_datasets_file,
        remapping_file=paths.class_remapping_l2_file,
    )

parser = argparse.ArgumentParser(description="Prepare a run of the evaluation workflow.")
parser.add_argument("run", choices=RUNS)
parser.add_argument("model_remote_folder", help="rclone path of the model's folder on S3")
args = parser.parse_args()
run = RUNS[args.run]

# A subset or noisy-labels run must evaluate the model trained by the same run
if args.run.startswith(("subset-", "noisylabels-")) and (
    Path(args.model_remote_folder.rstrip("/")).name != f"train-{args.run}"
):
    sys.exit(f"The {args.run} run needs the model in a folder named train-{args.run}.")

pod = stage_inputs(run["run_folder"], [run["datasets_file"], run["remapping_file"]])

# Download the model weights (.pth) and config (.py). Synced, not copied, so files left from an
# earlier model are deleted and model/ holds only this model's files.
# TODO: once the layout of the training workflow's S3 output is known, include only the checkpoint
# that is evaluated (e.g. best_*.pth) rather than every .pth, if it holds one per epoch.
model_folder = run["run_folder"] / "model"
print(f"\nDownloading the model from {args.model_remote_folder} to {model_folder}")
model_folder.mkdir(exist_ok=True)
subprocess.run(
    ["rclone", "sync", args.model_remote_folder, model_folder,
     "--include", "*.pth", "--include", "*.py", "--progress"],
    check=True,
)

# The workflow takes one weights file and one config file, so model/ must hold exactly one of each
weights = list(model_folder.glob("*.pth"))
configs = list(model_folder.glob("*.py"))
if len(weights) != 1 or len(configs) != 1:
    sys.exit(
        f"Expected one .pth and one .py in {model_folder}, found {len(weights)} and "
        f"{len(configs)}. See the TODO above the rclone sync."
    )

# Parameter names from evaluate-classification-model.yaml in ofo-argo (origin/main, 2026-12-20).
# RESULTS_FOLDER is set so that this project's results are kept apart from other projects' (the
# workflow's default is shared).
# TODO: check them against the pinned copy once it is in argo-workflow-defs/, and decide on the
# parameters left at their defaults (e.g. MISSION_TYPE, FILTER_DEAD_TREES).
write_params_file(
    run["run_folder"],
    {
        "DATASETS_FILE": pod[run["datasets_file"]],
        "CLASS_REMAPPING_FILE": pod[run["remapping_file"]],
        "MODEL_PATH": to_pod_path(weights[0]),
        "MODEL_CONFIG_PATH": to_pod_path(configs[0]),
        "RESULTS_FOLDER": to_pod_path(run["results_folder"]),
    },
    "40b_ARGO_submit-evaluate-classification-model.sh",
)
