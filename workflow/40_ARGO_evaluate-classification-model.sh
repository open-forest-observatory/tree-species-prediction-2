#!/usr/bin/env bash
# Step 40: evaluate a trained species classifier on the withheld test plots with the evaluation
# workflow (evaluate-classification-model.yaml in argo-workflow-defs/).
#
# Usage: 40_ARGO_evaluate-classification-model.sh full|yuba|full-l4 <model S3 folder>
#   full:    evaluate on all test datasets (paths.eval_datasets_file), with l2 classes
#   yuba:    evaluate on the North Yuba test datasets only (paths.eval_datasets_yuba_file),
#            with l2 classes
#   full-l4: evaluate on all test datasets, with l4 classes (paths.class_remapping_l4_file).
#            For the model trained by `30_ARGO_train-classification-model.sh full-l4`.
#   <model S3 folder>: the folder the training workflow (step 30) uploaded the model to, i.e. its
#     MODEL_UPLOAD_DIR_S3, as an rclone path (e.g. js2s3:<bucket>/<folder>/train-full)
#
# The Argo pods can't read the project data folder, and the evaluation workflow reads the model
# from the Argo volume, not from S3. So this script first copies the run's inputs into its run
# folder on the Argo volume (paths.argo_eval_full_run_folder, argo_eval_yuba_run_folder or
# argo_eval_full_l4_run_folder), downloads the model and its config from S3 into a model/ subfolder
# of it, then submits the workflow with those files' paths as the pods see them. The run folder's
# name (eval-full, eval-yuba or eval-full-l4) is the run name, also used for the run's results
# folder on the Argo volume and in 4_argo-outputs-model-eval/.
#
# Inputs copied to the run folder:
#   - the eval DATASETS_FILE written by 14_make-train-eval-datasets-files.py
#   - the CLASS_REMAPPING_FILE for the run's class level, written by 13_make-class-remapping-files.py
#   - the trained model's weights and config, from S3
# Outputs: evaluation results on the Argo volume, in the run's results folder
# (paths.argo_eval_full_results_folder, argo_eval_yuba_results_folder or
# argo_eval_full_l4_results_folder), under <workflow name>/<dataset id>/. When the run has
# succeeded, copy them to 4_argo-outputs-model-eval/<run name>/ with
#   41_copy-eval-results.sh full|yuba|full-l4 <workflow name>
#
# Run from any folder, in a Python environment with this repo installed (`pip install -e .`).
# For an identical rerun, use `argo resubmit` or `argo retry` on the earlier workflow instead; the
# inputs don't need copying again.

set -euo pipefail

pc() { python -m path_config "$@"; }

usage() { echo "Usage: $0 full|yuba|full-l4 <model S3 folder>" >&2; exit 2; }

case "${1:-}" in
  full)
    RUN_FOLDER_NAME=argo_eval_full_run_folder
    RESULTS_FOLDER_NAME=argo_eval_full_results_folder
    DATASETS_FILE_NAME=eval_datasets_file
    REMAPPING_FILE_NAME=class_remapping_l2_file
    ;;
  yuba)
    RUN_FOLDER_NAME=argo_eval_yuba_run_folder
    RESULTS_FOLDER_NAME=argo_eval_yuba_results_folder
    DATASETS_FILE_NAME=eval_datasets_yuba_file
    REMAPPING_FILE_NAME=class_remapping_l2_file
    ;;
  full-l4)
    RUN_FOLDER_NAME=argo_eval_full_l4_run_folder
    RESULTS_FOLDER_NAME=argo_eval_full_l4_results_folder
    DATASETS_FILE_NAME=eval_datasets_file
    REMAPPING_FILE_NAME=class_remapping_l4_file
    ;;
  *) usage ;;
esac
MODEL_REMOTE_FOLDER=${2:-}
[[ -n "$MODEL_REMOTE_FOLDER" ]] || usage

RUN_FOLDER=$(pc "$RUN_FOLDER_NAME")
RUN_FOLDER_POD=$(pc --pod "$RUN_FOLDER_NAME")
RUN_NAME=$(basename "$RUN_FOLDER")
MODEL_FOLDER="$RUN_FOLDER/model"
RESULTS_FOLDER_POD=$(pc --pod "$RESULTS_FOLDER_NAME")

# path_config names of the files to copy
INPUTS=(
  "$DATASETS_FILE_NAME"
  "$REMAPPING_FILE_NAME"
)

# Check every input exists before copying any, so a missing one leaves the run folder untouched
for name in "${INPUTS[@]}"; do
  src=$(pc "$name")
  [[ -f "$src" ]] || { echo "Missing input $name: $src" >&2; exit 1; }
done

mkdir -p "$RUN_FOLDER"
for name in "${INPUTS[@]}"; do
  cp -v "$(pc "$name")" "$RUN_FOLDER/"
done

# Download the model weights (.pth) and config (.py). Synced, not copied, so files left from an
# earlier model are deleted and model/ holds only this model's files.
# TODO: once the layout of the training workflow's S3 output is known, include only the checkpoint
# that is evaluated (e.g. best_*.pth) rather than every .pth, if it holds one per epoch.
echo
echo "Downloading the model from $MODEL_REMOTE_FOLDER to $MODEL_FOLDER"
mkdir -p "$MODEL_FOLDER"
rclone sync "$MODEL_REMOTE_FOLDER" "$MODEL_FOLDER" --include "*.pth" --include "*.py" --progress
ls -l "$MODEL_FOLDER"

# The workflow takes one weights file and one config file, so model/ must hold exactly one of each
shopt -s nullglob
MODEL_WEIGHTS=("$MODEL_FOLDER"/*.pth)
MODEL_CONFIGS=("$MODEL_FOLDER"/*.py)
shopt -u nullglob
if [[ ${#MODEL_WEIGHTS[@]} -ne 1 || ${#MODEL_CONFIGS[@]} -ne 1 ]]; then
  echo "Expected one .pth and one .py in $MODEL_FOLDER, found ${#MODEL_WEIGHTS[@]} and" \
    "${#MODEL_CONFIGS[@]}. See the TODO above the rclone sync." >&2
  exit 1
fi

# Path of a copied input as the Argo pods see it
pod_path() { echo "$RUN_FOLDER_POD/$(basename "$(pc "$1")")"; }

DATASETS_FILE_POD=$(pod_path "$DATASETS_FILE_NAME")
CLASS_REMAPPING_FILE_POD=$(pod_path "$REMAPPING_FILE_NAME")
MODEL_FOLDER_POD="$RUN_FOLDER_POD/model"
MODEL_PATH_POD="$MODEL_FOLDER_POD/$(basename "${MODEL_WEIGHTS[0]}")"
MODEL_CONFIG_PATH_POD="$MODEL_FOLDER_POD/$(basename "${MODEL_CONFIGS[0]}")"

echo
echo "Inputs for run $RUN_NAME copied to $RUN_FOLDER. Paths in the Argo pods:"
echo "  DATASETS_FILE:        $DATASETS_FILE_POD"
echo "  CLASS_REMAPPING_FILE: $CLASS_REMAPPING_FILE_POD"
echo "  MODEL_PATH:           $MODEL_PATH_POD"
echo "  MODEL_CONFIG_PATH:    $MODEL_CONFIG_PATH_POD"
echo "  RESULTS_FOLDER:       $RESULTS_FOLDER_POD"

# ===== PLACEHOLDER: submit the workflow ===== TODO: check this command against
# argo-workflow-defs/evaluate-classification-model.yaml (parameter names and the defaults left
# unset here, e.g. MISSION_TYPE, FILTER_DEAD_TREES and the image tags), then uncomment it and delete
# this comment, the echo and the exit below. RESULTS_FOLDER is set so that this project's results
# are kept apart from other projects' (the workflow's default is shared).
#
# argo submit -n argo "$(dirname "$0")/../argo-workflow-defs/evaluate-classification-model.yaml" \
#   -p DATASETS_FILE="$DATASETS_FILE_POD" \
#   -p CLASS_REMAPPING_FILE="$CLASS_REMAPPING_FILE_POD" \
#   -p MODEL_PATH="$MODEL_PATH_POD" \
#   -p MODEL_CONFIG_PATH="$MODEL_CONFIG_PATH_POD" \
#   -p RESULTS_FOLDER="$RESULTS_FOLDER_POD"
#
# echo
# echo "Submitted. Note the workflow name printed above. When the run has succeeded, copy its"
# echo "results with: $(dirname "$0")/41_copy-eval-results.sh $1 <workflow name>"
echo
echo "PLACEHOLDER: the argo submit command has not been checked yet; nothing was submitted." >&2
exit 1
