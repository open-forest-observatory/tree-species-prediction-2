#!/usr/bin/env bash
# Step 10b: submit the multiview training data prep workflow (multiview-training-data-prep.yaml in
# argo-workflow-defs/), with the parameter file written by step 10a.
#
# Usage: 10b_ARGO_submit-multiview-training-data-prep.sh

set -euo pipefail

# Same folder as paths.argo_data_prep_run_folder in path_config.py
PARAMS_FILE=/ofo-share/argo-data/argo-input/species-prediction-2/data-prep/argo-params.json

argo submit -n argo argo-workflow-defs/multiview-training-data-prep.yaml \
  --parameter-file "$PARAMS_FILE"
