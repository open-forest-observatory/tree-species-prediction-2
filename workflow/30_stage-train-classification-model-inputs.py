"""
Step 30a: prepare every run of the training workflow (train-classification-model.yaml in
argo-workflow-defs/), which trains a species classifier. Prints the `argo submit`
command for each run at the end, to copy and run by hand. There is no 30b.

The runs are the rows of train-runs.csv at the repo root (columns described in utils/run_tables.py). For the
noisylabels-N runs, the labels are the {dataset}_matched-trees_noisylabels-N.gpkg files
15_make-noisy-training-labels.py wrote to S3, for both the train and the val datasets. The workflow is
told which labels to read with its MATCHED_TREES_FILE_SUFFIX parameter.

The Argo pods can't read the project data folder. So this script copies each run's inputs into its
run folder on the Argo volume (paths.argo_train_run_folder), then writes the workflow parameters, with
those files' paths as the pods see them, to a parameter file there, which `argo submit` reads. The run folder's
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

from utils.argo_utils import (
    prepare_run_folder,
    s3_path,
    stage_input,
    submit_command,
    write_params_file,
)
from utils.run_tables import (
    CLASS_REMAPPING_FILES,
    LABELS_FILE_SUFFIXES,
    TRAIN_DATASETS_FILES,
    load_train_runs,
)

from path_config import paths

RUNS = load_train_runs()

staged = []
submit_commands = []

for run_name, run_config in RUNS.items():
    print(f"\n----- {run_name} -----")
    run_folder = paths.argo_train_run_folder(run_name)
    datasets_file = TRAIN_DATASETS_FILES[run_config["train_datasets"]]
    remapping_file = CLASS_REMAPPING_FILES[run_config["train_class_level"]]
    labels_file_suffix = LABELS_FILE_SUFFIXES[run_config["labels"]]

    # Copy the inputs to the run folder, and get the copies' paths as the pods see them
    prepare_run_folder(run_folder)
    datasets_file_pod = stage_input(datasets_file, run_folder)
    remapping_file_pod = stage_input(remapping_file, run_folder)
    model_config_file_pod = stage_input(paths.species_model_config_file, run_folder)

    # Parameter names from train-classification-model.yaml in ofo-argo (origin/main, 2026-12-20).
    write_params_file(
        run_folder,
        {
            "DATASETS_FILE": datasets_file_pod,
            "CLASS_REMAPPING_FILE": remapping_file_pod,
            "MODEL_CONFIG_PATH": model_config_file_pod,
            "TRAINING_DATA_PATH_S3": s3_path(paths.training_data_remote_folder),
            "MODEL_UPLOAD_DIR_S3": (
                f"{s3_path(paths.trained_models_remote_folder)}/{run_folder.name}"
            ),
            "MATCHED_TREES_FILE_SUFFIX": labels_file_suffix,
        },
    )
    staged.append(run_name)
    submit_commands.append(submit_command("train-classification-model.yaml", run_folder))

print(f"\nStaged {len(staged)} runs: {', '.join(staged)}")
print("\nTo submit them, use these commands:\n")
print("\n".join(submit_commands))
