#!/usr/bin/env bash
# Step 10: run the multiview training data prep workflow (multiview-training-data-prep.yaml in
# argo-workflow-defs/) on every usable drone-plot pair.
#
# The Argo pods can't read the project data folder. So this script first copies the run's inputs
# into the data prep run folder on the Argo volume (paths.argo_data_prep_run_folder), then
# submits the workflow with those files' paths as the pods see them.
#
# Inputs copied to the run folder:
#   - the DATASETS_FILE written by 06_make-multiview-data-prep-datasets-file.py
#   - the ground-reference plots and trees
#   - the live/dead model weights and config
# Outputs: the chips and matched trees of each dataset, on S3 at
# paths.training_data_remote_folder.
#
# Run from any folder, in a Python environment with this repo installed (`pip install -e .`).
# For an identical rerun, use `argo resubmit` or `argo retry` on the earlier workflow instead; the
# inputs don't need copying again.

set -euo pipefail

pc() { python -m path_config "$@"; }

RUN_FOLDER=$(pc argo_data_prep_run_folder)
RUN_FOLDER_POD=$(pc --pod argo_data_prep_run_folder)

# path_config names of the files to copy
INPUTS=(
  data_prep_datasets_file
  ground_reference_plots_file
  ground_reference_trees_file
  live_dead_model_config_file
  live_dead_model_weights_file
)

# Check every input exists before copying any, so a missing one (e.g. a model file still named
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

DATASETS_FILE_POD=$(pod_path data_prep_datasets_file)
PLOTS_FILE_POD=$(pod_path ground_reference_plots_file)
TREES_FILE_POD=$(pod_path ground_reference_trees_file)
LIVE_DEAD_CONFIG_POD=$(pod_path live_dead_model_config_file)
LIVE_DEAD_WEIGHTS_POD=$(pod_path live_dead_model_weights_file)
PHOTOGRAMMETRY_ID=$(pc photogrammetry_id)

echo
echo "Inputs copied to $RUN_FOLDER. Paths in the Argo pods:"
echo "  DATASETS_FILE:               $DATASETS_FILE_POD"
echo "  GROUND_REFERENCE_PLOTS_FILE: $PLOTS_FILE_POD"
echo "  GROUND_REFERENCE_TREES_FILE: $TREES_FILE_POD"
echo "  live/dead model config:      $LIVE_DEAD_CONFIG_POD"
echo "  live/dead model weights:     $LIVE_DEAD_WEIGHTS_POD"
echo "  PHOTOGRAMMETRY_ID:           $PHOTOGRAMMETRY_ID"

# ===== PLACEHOLDER: submit the workflow =====
# TODO: replace this block with the argo submit command, once the pinned copy of the workflow is in
# argo-workflow-defs/. Take the parameter names from that YAML; the live/dead model parameter names
# below are guesses. Something like:
#
#   argo submit -n argo "$(dirname "$0")/../argo-workflow-defs/multiview-training-data-prep.yaml" \
#     -p DATASETS_FILE="$DATASETS_FILE_POD" \
#     -p GROUND_REFERENCE_PLOTS_FILE="$PLOTS_FILE_POD" \
#     -p GROUND_REFERENCE_TREES_FILE="$TREES_FILE_POD" \
#     -p <LIVE_DEAD_MODEL_CONFIG_PARAM>="$LIVE_DEAD_CONFIG_POD" \
#     -p <LIVE_DEAD_MODEL_WEIGHTS_PARAM>="$LIVE_DEAD_WEIGHTS_POD" \
#     -p PHOTOGRAMMETRY_ID="$PHOTOGRAMMETRY_ID"
echo
echo "PLACEHOLDER: the argo submit command is not written yet; nothing was submitted." >&2
exit 1
