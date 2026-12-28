"""
Step 40c: copy the results of one evaluation workflow run (submitted by step 40b) from the Argo
volume to the project data folder.

Usage: python 40c_copy-eval-results.py <run> <workflow name>
  <run>: full, yuba, full-l4, subset-NN or noisylabels-N, as passed to 40a
  <workflow name>: the name Argo gave the workflow, printed by `argo submit` in 40b (e.g.
    evaluate-classification-model-abc12)

Run it by hand once you've checked in Argo that the workflow succeeded: this script doesn't check
the workflow's status. The results are copied as they are, including those of any datasets that
failed.

The workflow writes its results to the run's results folder on the Argo volume
(paths.argo_eval_full_results_folder, argo_eval_yuba_results_folder,
argo_eval_full_l4_results_folder, argo_eval_subset_results_folder or
argo_eval_noisy_labels_results_folder), under <workflow name>/<dataset id>/. This script copies the
<workflow name> folder's contents to 4_argo-outputs-model-eval/<run name>/ (run name: eval-full,
eval-yuba, eval-full-l4, eval-subset-NN or eval-noisylabels-N), so it holds one subfolder per
dataset, each with:
  - <dataset id>_tree-predictions.gpkg
  - <dataset id>_species-metrics.json
  - <dataset id>_confusion-matrix.png
and writes the workflow name to argo-workflow-name.txt there. The destination is replaced: results
of an earlier workflow copied there are deleted, so it holds only this workflow's results.
"""

import argparse
import shutil
import sys
from pathlib import Path

from path_config import N_NOISY_LABELS_VERSIONS, N_TRAIN_SUBSETS, paths

RESULTS_FOLDERS = {
    "full": paths.argo_eval_full_results_folder,
    "yuba": paths.argo_eval_yuba_results_folder,
    "full-l4": paths.argo_eval_full_l4_results_folder,
}
for i in range(1, N_TRAIN_SUBSETS + 1):
    RESULTS_FOLDERS[f"subset-{i:02d}"] = paths.argo_eval_subset_results_folder(i)
for i in range(1, N_NOISY_LABELS_VERSIONS + 1):
    RESULTS_FOLDERS[f"noisylabels-{i}"] = paths.argo_eval_noisy_labels_results_folder(i)

parser = argparse.ArgumentParser(description="Copy an evaluation run's results from Argo.")
parser.add_argument("run", choices=RESULTS_FOLDERS)
parser.add_argument("workflow_name", help="the name Argo gave the workflow")
args = parser.parse_args()

results_folder = RESULTS_FOLDERS[args.run]
src = results_folder / args.workflow_name
dest = Path(paths.eval_results_folder, results_folder.name)

if not src.is_dir() or not any(src.iterdir()):
    found = sorted(p.name for p in results_folder.iterdir()) if results_folder.is_dir() else []
    sys.exit(
        f"No results at {src}. Check the workflow name and that the run has finished.\n"
        f"Workflows with results for this run: {', '.join(found) or 'none'}"
    )

# A local copy: the Argo volume is mounted on this machine. The destination is deleted first so it
# holds only this workflow's results.
print(f"Copying the results of {args.workflow_name} from {src} to {dest}")
if dest.exists():
    shutil.rmtree(dest)
shutil.copytree(src, dest)
Path(dest, "argo-workflow-name.txt").write_text(args.workflow_name + "\n")

n_datasets = sum(p.is_dir() for p in dest.iterdir())
print(f"Copied {n_datasets} dataset folders to {dest}")
