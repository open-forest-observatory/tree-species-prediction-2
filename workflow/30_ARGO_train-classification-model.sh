#!/usr/bin/env bash
# Step 30: train a species classifier with the training workflow (train-classification-model.yaml
# in argo-workflow-defs/).
#
# Usage: 30_ARGO_train-classification-model.sh full|yuba|full-l4
#   full:    train on all datasets (paths.train_datasets_file), with l2 classes
#   yuba:    train on the North Yuba datasets only (paths.train_datasets_yuba_file), with l2
#            classes
#   full-l4: train on all datasets, with l4 classes (paths.class_remapping_l4_file). Uses the
#            same trees and train/val split as full.
#
# The Argo pods can't read the project data folder. So this script first copies the run's inputs
# into its run folder on the Argo volume (paths.argo_train_full_run_folder,
# argo_train_yuba_run_folder or argo_train_full_l4_run_folder), then submits the workflow with
# those files' paths as the pods see them. The run folder's name (train-full, train-yuba or
# train-full-l4) is the run name, also used for the model's folder on S3 and in
# 4_argo-outputs-model-training-and-eval/0_train/.
#
# Inputs copied to the run folder:
#   - the training DATASETS_FILE written by 14_make-train-eval-datasets-files.py
#   - the CLASS_REMAPPING_FILE for the run's class level, written by 13_make-class-remapping-files.py
#   - the species model config
# Outputs: the trained model's weights, config and logs, uploaded by the workflow to S3.
#
# Run from any folder, in a Python environment with this repo installed (`pip install -e .`).
# For an identical rerun, use `argo resubmit` or `argo retry` on the earlier workflow instead; the
# inputs don't need copying again.

set -euo pipefail

pc() { python -m path_config "$@"; }

case "${1:-}" in
  full)
    RUN_FOLDER_NAME=argo_train_full_run_folder
    DATASETS_FILE_NAME=train_datasets_file
    REMAPPING_FILE_NAME=class_remapping_l2_file
    ;;
  yuba)
    RUN_FOLDER_NAME=argo_train_yuba_run_folder
    DATASETS_FILE_NAME=train_datasets_yuba_file
    REMAPPING_FILE_NAME=class_remapping_l2_file
    ;;
  full-l4)
    RUN_FOLDER_NAME=argo_train_full_l4_run_folder
    DATASETS_FILE_NAME=train_datasets_file
    REMAPPING_FILE_NAME=class_remapping_l4_file
    ;;
  *)
    echo "Usage: $0 full|yuba|full-l4" >&2
    exit 2
    ;;
esac

RUN_FOLDER=$(pc "$RUN_FOLDER_NAME")
RUN_FOLDER_POD=$(pc --pod "$RUN_FOLDER_NAME")
RUN_NAME=$(basename "$RUN_FOLDER")

# path_config names of the files to copy
INPUTS=(
  "$DATASETS_FILE_NAME"
  "$REMAPPING_FILE_NAME"
  species_model_config_file
)

# Check every input exists before copying any, so a missing one (e.g. a model config still named
# PLACEHOLDER_<name>) leaves the run folder untouched
for name in "${INPUTS[@]}"; do
  src=$(pc "$name")
  [[ -f "$src" ]] || { echo "Missing input $name: $src" >&2; exit 1; }
done

mkdir -p "$RUN_FOLDER"
for name in "${INPUTS[@]}"; do
  cp -v "$(pc "$name")" "$RUN_FOLDER/"
done

# Path of a copied input as the Argo pods see it
pod_path() { echo "$RUN_FOLDER_POD/$(basename "$(pc "$1")")"; }

DATASETS_FILE_POD=$(pod_path "$DATASETS_FILE_NAME")
CLASS_REMAPPING_FILE_POD=$(pod_path "$REMAPPING_FILE_NAME")
MODEL_CONFIG_POD=$(pod_path species_model_config_file)
TRAINING_DATA_REMOTE_FOLDER=$(pc training_data_remote_folder)

echo
echo "Inputs for run $RUN_NAME copied to $RUN_FOLDER. Paths in the Argo pods:"
echo "  DATASETS_FILE:        $DATASETS_FILE_POD"
echo "  CLASS_REMAPPING_FILE: $CLASS_REMAPPING_FILE_POD"
echo "  species model config: $MODEL_CONFIG_POD"
echo "  training data on S3:  $TRAINING_DATA_REMOTE_FOLDER"

# ===== PLACEHOLDER: submit the workflow =====
# TODO: pass a nadir-only flight type parameter, if the paper's models are nadir-only (see
# argo-workflow-defs/PLACEHOLDER.txt).
# TODO: replace this block with the argo submit command, once the pinned copy of the workflow is in
# argo-workflow-defs/. Take the parameter names from that YAML; those marked <...> below are
# guesses. Put the run name in MODEL_UPLOAD_DIR_S3, so each run's model has its own S3 folder.
# Something like:
#
#   argo submit -n argo "$(dirname "$0")/../argo-workflow-defs/train-classification-model.yaml" \
#     -p DATASETS_FILE="$DATASETS_FILE_POD" \
#     -p CLASS_REMAPPING_FILE="$CLASS_REMAPPING_FILE_POD" \
#     -p <MODEL_CONFIG_PARAM>="$MODEL_CONFIG_POD" \
#     -p <TRAINING_DATA_PARAM>="$TRAINING_DATA_REMOTE_FOLDER" \
#     -p MODEL_UPLOAD_DIR_S3="<models S3 folder>/$RUN_NAME"
echo
echo "PLACEHOLDER: the argo submit command is not written yet; nothing was submitted." >&2
exit 1
