"""
Step 30a: prepare every run of the training workflow (train-classification-model.yaml in
argo-workflow-defs/), which trains a species classifier. Step 30b submits one run at a time.

The runs are the rows of train-runs.csv at the repo root (columns described in run_tables.py). For the
noisylabels-N runs, the labels are the {dataset}_matched-trees_noisylabels-N.gpkg files
15_make-noisy-training-labels.py wrote to S3, for both the train and the val datasets. The workflow is
told which labels to read with its MATCHED_TREES_FILE_SUFFIX parameter. These runs are skipped until the
pinned copy of the workflow in argo-workflow-defs/ has that parameter: without it, they would train on
the original labels.

The Argo pods can't read the project data folder. So this script copies each run's inputs into its
run folder on the Argo volume (paths.argo_train_run_folder), then writes the workflow parameters, with
those files' paths as the pods see them, to a parameter file there, which 30b reads. The run folder's
name, train-<run>, is also used for the model's folder on S3.

Inputs copied to each run folder:
  - the training DATASETS_FILE written by 14_make-train-eval-datasets-files.py
  - the CLASS_REMAPPING_FILE for the run's class level, written by 13_make-class-remapping-files.py
  - the species model config
Outputs: each run folder's inputs and parameter file. The workflow uploads the trained model's
weights, config and logs to S3, at paths.trained_models_remote_folder/train-<run>. They stay there:
40a downloads the model from S3 itself.

For an identical rerun, use `argo resubmit` or `argo retry` on the earlier workflow instead; the
inputs don't need copying again.
"""

from argo_utils import s3_path, stage_inputs, write_params_file
from path_config import paths
from run_tables import (
    CLASS_REMAPPING_FILES,
    LABELS_FILE_SUFFIXES,
    TRAIN_DATASETS_FILES,
    load_train_runs,
)

RUNS = load_train_runs()

staged = []

for name, run in RUNS.items():
    print(f"\n----- {name} -----")
    run_folder = paths.argo_train_run_folder(name)
    datasets_file = TRAIN_DATASETS_FILES[run["train_datasets"]]
    remapping_file = CLASS_REMAPPING_FILES[run["class_level"]]
    labels_file_suffix = LABELS_FILE_SUFFIXES[run["labels"]]

    pod_paths = stage_inputs(
        run_folder, [datasets_file, remapping_file, paths.species_model_config_file]
    )

    # Parameter names from train-classification-model.yaml in ofo-argo (origin/main, 2026-12-20).
    write_params_file(
        run_folder,
        {
            "DATASETS_FILE": pod_paths[datasets_file],
            "CLASS_REMAPPING_FILE": pod_paths[remapping_file],
            "MODEL_CONFIG_PATH": pod_paths[paths.species_model_config_file],
            "TRAINING_DATA_PATH_S3": s3_path(paths.training_data_remote_folder),
            "MODEL_UPLOAD_DIR_S3": (
                f"{s3_path(paths.trained_models_remote_folder)}/{run_folder.name}"
            ),
            "MATCHED_TREES_FILE_SUFFIX": LABELS_FILE_SUFFIXES[run["labels"]],
        },
    )
    staged.append(name)

print(f"\nReady to submit with 30b: {', '.join(staged) or 'none'}")
