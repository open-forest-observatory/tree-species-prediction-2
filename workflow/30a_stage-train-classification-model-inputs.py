"""
Step 30a: prepare a run of the training workflow (train-classification-model.yaml in
argo-workflow-defs/), which trains a species classifier. Step 30b submits it.

Usage: python 30a_stage-train-classification-model-inputs.py full|yuba|full-l4|subset-NN
  full:    train on all datasets (paths.train_datasets_file), with l2 classes
  yuba:    train on the North Yuba datasets only (paths.train_datasets_yuba_file), with l2 classes
  full-l4: train on all datasets, with l4 classes (paths.class_remapping_l4_file). Uses the same
           trees and train/val split as full.
  subset-NN: train on random 50% subset NN of the full datasets (subset-01, subset-02, ...;
           paths.train_datasets_subset_file), with l2 classes. For sensitivity testing.

The Argo pods can't read the project data folder. So this script copies the run's inputs into its
run folder on the Argo volume (paths.argo_train_full_run_folder, argo_train_yuba_run_folder,
argo_train_full_l4_run_folder, or argo_train_subset_run_folder), then writes the workflow
parameters, with those files' paths as the pods see them, to a parameter file there. It prints the
30b command to run next. The run folder's name (train-full, train-yuba, train-full-l4 or
train-subset-NN) is the run name, also used for the model's folder on S3.

Inputs copied to the run folder:
  - the training DATASETS_FILE written by 14_make-train-eval-datasets-files.py
  - the CLASS_REMAPPING_FILE for the run's class level, written by 13_make-class-remapping-files.py
  - the species model config
Outputs: the run folder's inputs and parameter file. The workflow uploads the trained model's
weights, config and logs to S3, at paths.trained_models_remote_folder/<run name>. They stay there:
40a downloads the model from S3 itself.

For an identical rerun, use `argo resubmit` or `argo retry` on the earlier workflow instead; the
inputs don't need copying again.
"""

import argparse
import sys

from argo_utils import s3_path, stage_inputs, write_params_file
from path_config import N_TRAIN_SUBSETS, paths

RUNS = {
    "full": dict(
        run_folder=paths.argo_train_full_run_folder,
        datasets_file=paths.train_datasets_file,
        remapping_file=paths.class_remapping_l2_file,
    ),
    "yuba": dict(
        run_folder=paths.argo_train_yuba_run_folder,
        datasets_file=paths.train_datasets_yuba_file,
        remapping_file=paths.class_remapping_l2_file,
    ),
    "full-l4": dict(
        run_folder=paths.argo_train_full_l4_run_folder,
        datasets_file=paths.train_datasets_file,
        remapping_file=paths.class_remapping_l4_file,
    ),
}
for i in range(1, N_TRAIN_SUBSETS + 1):
    RUNS[f"subset-{i:02d}"] = dict(
        run_folder=paths.argo_train_subset_run_folder(i),
        datasets_file=paths.train_datasets_subset_file(i),
        remapping_file=paths.class_remapping_l2_file,
    )

parser = argparse.ArgumentParser(description="Prepare a run of the training workflow.")
parser.add_argument("run", choices=RUNS)
run = RUNS[parser.parse_args().run]

if "PLACEHOLDER" in paths.trained_models_remote_folder:
    sys.exit("Set paths.trained_models_remote_folder in path_config.py first.")

pod = stage_inputs(
    run["run_folder"],
    [run["datasets_file"], run["remapping_file"], paths.species_model_config_file],
)

# Parameter names from train-classification-model.yaml in ofo-argo (origin/main, 2026-12-20).
# TODO: check them against the pinned copy once it is in argo-workflow-defs/.
write_params_file(
    run["run_folder"],
    {
        "DATASETS_FILE": pod[run["datasets_file"]],
        "CLASS_REMAPPING_FILE": pod[run["remapping_file"]],
        "MODEL_CONFIG_PATH": pod[paths.species_model_config_file],
        "TRAINING_DATA_PATH_S3": s3_path(paths.training_data_remote_folder),
        "MODEL_UPLOAD_DIR_S3": (
            f"{s3_path(paths.trained_models_remote_folder)}/{run['run_folder'].name}"
        ),
    },
    "30b_ARGO_submit-train-classification-model.sh",
)
