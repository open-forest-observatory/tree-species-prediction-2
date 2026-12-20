#!/usr/bin/env bash
# Step 30b: submit the training workflow (train-classification-model.yaml in argo-workflow-defs/),
# with the parameter file written by step 30a.
#
# Usage: 30b_ARGO_submit-train-classification-model.sh <parameter file>
#   <parameter file>: the argo-params.json 30a wrote in the run folder (30a prints this command)

set -euo pipefail

[[ $# -eq 1 ]] || { echo "Usage: $0 <parameter file written by 30a>" >&2; exit 2; }
PARAMS_FILE=$1
[[ -f "$PARAMS_FILE" ]] || { echo "No such file: $PARAMS_FILE" >&2; exit 1; }

# ===== PLACEHOLDER: submit the workflow ===== TODO: once the pinned copy of the workflow is in
# argo-workflow-defs/, check this command and the parameter names 30a writes against it, then
# uncomment it and delete this comment, the echo and the exit below.
#
# argo submit -n argo "$(dirname "$0")/../argo-workflow-defs/train-classification-model.yaml" \
#   --parameter-file "$PARAMS_FILE"
echo "PLACEHOLDER: the argo submit command has not been checked yet; nothing was submitted." >&2
exit 1
