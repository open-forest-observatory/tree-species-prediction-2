#!/usr/bin/env bash
# Step 30b: submit the training workflow (train-classification-model.yaml in argo-workflow-defs/),
# for one of the runs staged by step 30a.
#
# Usage: 30b_ARGO_submit-train-classification-model.sh <run>
#   <run>: full, yuba, full-l4, subset-N or noisylabels-N (e.g. subset-1), as described in 30a

set -euo pipefail

# Same folder as paths.argo_project_input_folder in path_config.py
RUNS_FOLDER=/ofo-share/argo-data/argo-input/species-prediction-2

[[ $# -eq 1 ]] || { echo "Usage: $0 <run>  (e.g. full or subset-1)" >&2; exit 2; }
PARAMS_FILE=$RUNS_FOLDER/train-$1/argo-params.json
[[ -f "$PARAMS_FILE" ]] || { echo "No such file: $PARAMS_FILE. Check the run name and that 30a has staged it." >&2; exit 1; }

# ===== PLACEHOLDER: submit the workflow ===== TODO: once the pinned copy of the workflow is in
# argo-workflow-defs/, check this command and the parameter names 30a writes against it, then
# uncomment it and delete this comment, the echo and the exit below.
#
# argo submit -n argo "$(dirname "$0")/../argo-workflow-defs/train-classification-model.yaml" \
#   --parameter-file "$PARAMS_FILE"
echo "PLACEHOLDER: the argo submit command has not been checked yet; nothing was submitted." >&2
exit 1
