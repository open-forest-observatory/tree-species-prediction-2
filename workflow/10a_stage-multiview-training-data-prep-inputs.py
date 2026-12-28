"""
Step 10a: prepare a run of the multiview training data prep workflow
(multiview-training-data-prep.yaml in argo-workflow-defs/) on every usable drone-plot pair.
Prints the `argo submit` command at the end, to copy and run by hand. There is no 10b.

The Argo pods can't read the project data folder. So this script copies the run's inputs into the
data prep run folder on the Argo volume (paths.argo_data_prep_run_folder), then writes the workflow
parameters, with those files' paths as the pods see them, to a parameter file there, which
`argo submit` reads.

Inputs copied to the run folder:
  - the DATASETS_FILE written by 06_make-multiview-data-prep-datasets-file.py
  - the ground-reference plots and trees
  - the live/dead model weights and config
Outputs: the run folder's inputs and parameter file. The workflow writes the chips and matched trees
of each dataset to S3, at paths.training_data_remote_folder.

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

from path_config import paths

run_folder = paths.argo_data_prep_run_folder
prepare_run_folder(run_folder)

# Copy the inputs to the run folder, and get the copies' paths as the pods see them
datasets_file_pod = stage_input(paths.data_prep_datasets_file, run_folder)
plots_file_pod = stage_input(paths.ground_reference_plots_file, run_folder)
trees_file_pod = stage_input(paths.ground_reference_trees_file, run_folder)
live_dead_config_file_pod = stage_input(paths.live_dead_model_config_file, run_folder)
live_dead_weights_file_pod = stage_input(paths.live_dead_model_weights_file, run_folder)

# Parameter names from multiview-training-data-prep.yaml in ofo-argo (origin/main, 2026-12-20).
# TODO: check them against the pinned copy once it is in argo-workflow-defs/.
write_params_file(
    run_folder,
    {
        "DATASETS_FILE": datasets_file_pod,
        "GROUND_REFERENCE_PLOTS_FILE": plots_file_pod,
        "GROUND_REFERENCE_TREES_FILE": trees_file_pod,
        "LD_MODEL_PATH": live_dead_weights_file_pod,
        "LD_CONFIG_PATH": live_dead_config_file_pod,
        "PHOTOGRAMMETRY_ID": paths.photogrammetry_id,
        "S3_PROCESSED_MISSIONS_FOLDER": s3_path(paths.missions_remote_folder),
        "S3_TRAINING_OUTPUT_FOLDER": s3_path(paths.training_data_remote_folder),
    },
)

print("\nTo submit the run, use this command:\n")
print(submit_command("multiview-training-data-prep.yaml", run_folder))
