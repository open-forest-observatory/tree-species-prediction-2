#!/usr/bin/env bash
# Step 41: copy the results of one evaluation workflow run (step 40) from the Argo volume to the
# project data folder.
#
# Usage: 41_copy-eval-results.sh full|yuba|full-l4 <workflow name>
#   full|yuba|full-l4: the run, as passed to 40_ARGO_evaluate-classification-model.sh
#   <workflow name>: the name Argo gave the workflow, printed by `argo submit` in step 40 (e.g.
#     evaluate-classification-model-abc12)
#
# Run it by hand once you've checked in Argo that the workflow succeeded: this script doesn't check
# the workflow's status. The results are copied as they are, including those of any datasets that
# failed.
#
# The workflow writes its results to the run's results folder on the Argo volume
# (paths.argo_eval_full_results_folder, argo_eval_yuba_results_folder or
# argo_eval_full_l4_results_folder), under <workflow name>/<dataset id>/. This script copies the
# <workflow name> folder's contents to 4_argo-outputs-model-eval/<run name>/ (run name: eval-full,
# eval-yuba or eval-full-l4), so it holds one subfolder per dataset, each with:
#   - <dataset id>_tree-predictions.gpkg
#   - <dataset id>_species-metrics.json
#   - <dataset id>_confusion-matrix.png
# and writes the workflow name to argo-workflow-name.txt there. The destination is replaced: results
# of an earlier workflow copied there are deleted, so it holds only this workflow's results.
#
# Run from any folder, in a Python environment with this repo installed (`pip install -e .`).

set -euo pipefail

pc() { python -m path_config "$@"; }

usage() { echo "Usage: $0 full|yuba|full-l4 <workflow name>" >&2; exit 2; }

case "${1:-}" in
  full) RESULTS_FOLDER_NAME=argo_eval_full_results_folder ;;
  yuba) RESULTS_FOLDER_NAME=argo_eval_yuba_results_folder ;;
  full-l4) RESULTS_FOLDER_NAME=argo_eval_full_l4_results_folder ;;
  *) usage ;;
esac
WORKFLOW_NAME=${2:-}
[[ -n "$WORKFLOW_NAME" ]] || usage

RESULTS_FOLDER=$(pc "$RESULTS_FOLDER_NAME")
RUN_NAME=$(basename "$RESULTS_FOLDER")
SRC="$RESULTS_FOLDER/$WORKFLOW_NAME"
DEST="$(pc eval_results_folder)/$RUN_NAME"

if [[ ! -d "$SRC" || -z "$(ls -A "$SRC")" ]]; then
  echo "No results at $SRC. Check the workflow name and that the run has finished." >&2
  echo "Workflows with results for run $RUN_NAME:" >&2
  ls "$RESULTS_FOLDER" >&2 2>/dev/null || echo "  (none: $RESULTS_FOLDER doesn't exist)" >&2
  exit 1
fi

# This is a local copy: the Argo volume is mounted on this machine. rclone sync (not cp) is used so
# that results of an earlier workflow in DEST are deleted and DEST matches SRC exactly.
echo "Copying the results of $WORKFLOW_NAME from $SRC to $DEST"
mkdir -p "$DEST"
rclone sync "$SRC" "$DEST" --progress

echo "$WORKFLOW_NAME" > "$DEST/argo-workflow-name.txt"

echo
echo "Copied $(find "$DEST" -mindepth 1 -maxdepth 1 -type d | wc -l) dataset folders to $DEST"
