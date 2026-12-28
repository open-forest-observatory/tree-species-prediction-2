#!/usr/bin/env bash
# Step 40b: submit the evaluation workflow (evaluate-classification-model.yaml in
# argo-workflow-defs/), for one of the runs staged by step 40a.
#
# Usage: 40b_ARGO_submit-evaluate-classification-model.sh <run>
#   <run>: full, yuba, full-l4, subset-N or noisylabels-N (e.g. subset-1), as described in 40a
#
# `argo submit` prints the workflow's name. When the workflow has succeeded, copy its results with
# 40c_copy-eval-results.py, which takes that name.

set -euo pipefail

# Same folder as paths.argo_project_input_folder in path_config.py
RUNS_FOLDER=/ofo-share/argo-data/argo-input/species-prediction-2

[[ $# -eq 1 ]] || { echo "Usage: $0 <run>  (e.g. full or subset-1)" >&2; exit 2; }
PARAMS_FILE=$RUNS_FOLDER/eval-$1/argo-params.json
[[ -f "$PARAMS_FILE" ]] || { echo "No such file: $PARAMS_FILE. Check the run name and that 40a has staged it." >&2; exit 1; }

# ===== PLACEHOLDER: submit the workflow ===== TODO: once the pinned copy of the workflow is in
# argo-workflow-defs/, check this command and the parameter names 40a writes against it, then
# uncomment it and delete this comment, the echo and the exit below.
#
# argo submit -n argo "$(dirname "$0")/../argo-workflow-defs/evaluate-classification-model.yaml" \
#   --parameter-file "$PARAMS_FILE"
echo "PLACEHOLDER: the argo submit command has not been checked yet; nothing was submitted." >&2
exit 1
