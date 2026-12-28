#!/usr/bin/env bash
# Step 10b: submit the multiview training data prep workflow (multiview-training-data-prep.yaml in
# argo-workflow-defs/), with the parameter file written by step 10a.
#
# Usage: 10b_ARGO_submit-multiview-training-data-prep.sh

set -euo pipefail

# Same folder as paths.argo_data_prep_run_folder in path_config.py
PARAMS_FILE=/ofo-share/argo-data/argo-input/species-prediction-2/data-prep/argo-params.json

[[ -f "$PARAMS_FILE" ]] || { echo "No such file: $PARAMS_FILE. Run 10a first." >&2; exit 1; }

# ===== PLACEHOLDER: submit the workflow ===== TODO: once the pinned copy of the workflow is in
# argo-workflow-defs/, check this command and the parameter names 10a writes against it, then
# uncomment it and delete this comment, the echo and the exit below.
#
# argo submit -n argo "$(dirname "$0")/../argo-workflow-defs/multiview-training-data-prep.yaml" \
#   --parameter-file "$PARAMS_FILE"
echo "PLACEHOLDER: the argo submit command has not been checked yet; nothing was submitted." >&2
exit 1
