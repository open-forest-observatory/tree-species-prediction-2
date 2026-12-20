#!/usr/bin/env bash
# Step 40b: submit the evaluation workflow (evaluate-classification-model.yaml in
# argo-workflow-defs/), with the parameter file written by step 40a.
#
# Usage: 40b_ARGO_submit-evaluate-classification-model.sh <parameter file>
#   <parameter file>: the argo-params.json 40a wrote in the run folder (40a prints this command)
#
# `argo submit` prints the workflow's name. When the workflow has succeeded, copy its results with
# 40c_copy-eval-results.py, which takes that name.

set -euo pipefail

[[ $# -eq 1 ]] || { echo "Usage: $0 <parameter file written by 40a>" >&2; exit 2; }
PARAMS_FILE=$1
[[ -f "$PARAMS_FILE" ]] || { echo "No such file: $PARAMS_FILE" >&2; exit 1; }

# ===== PLACEHOLDER: submit the workflow ===== TODO: once the pinned copy of the workflow is in
# argo-workflow-defs/, check this command and the parameter names 40a writes against it, then
# uncomment it and delete this comment, the echo and the exit below.
#
# argo submit -n argo "$(dirname "$0")/../argo-workflow-defs/evaluate-classification-model.yaml" \
#   --parameter-file "$PARAMS_FILE"
echo "PLACEHOLDER: the argo submit command has not been checked yet; nothing was submitted." >&2
exit 1
