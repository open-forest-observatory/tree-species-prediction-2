"""
Step 41: copy the results of the evaluation runs (staged by step 40) from the Argo volume to the
project data folder.

Usage: python 41_copy-eval-results.py [--run RUN [--workflow-name NAME] [--allow-incomplete]]
  With no arguments: copies every run in eval-runs.csv that has complete results
  --run: copy only this run
  --workflow-name: copy this workflow's results instead of the newest (e.g.
    evaluate-classification-model-abc12, the name printed by `argo submit`)
  --allow-incomplete: copy the results even if some datasets are missing, e.g. because they failed

The workflow writes its results to the run's results folder on the Argo volume
(paths.argo_eval_results_folder), under <workflow name>/<dataset id>/. If a run was submitted more
than once, the newest workflow is used: the one whose folder was modified last, which is when it
started writing its latest dataset. A workflow that failed before writing any results has no folder,
so it can't be seen here. Check the workflow names and dates this script prints.

Results are complete if every dataset in the run's staged datasets file has all of these files:
  - <dataset id>_tree-predictions.gpkg
  - <dataset id>_species-metrics.json
  - <dataset id>_confusion-matrix.png
If the newest workflow's results are incomplete (it is still running, or some datasets failed),
nothing is copied for that run and its earlier copy is kept. Older workflows are not used instead.

The results are copied to 4_argo-outputs-model-eval/eval-<run>/, one subfolder per dataset, and the
workflow name is written to argo-workflow-name.txt there. The destination is replaced, so it holds
only this workflow's results.
"""

import argparse
import shutil
import sys
from datetime import datetime
from pathlib import Path

from path_config import paths
from utils.run_tables import EVAL_DATASETS_FILES, load_eval_runs

RESULT_FILE_SUFFIXES = ["_tree-predictions.gpkg", "_species-metrics.json", "_confusion-matrix.png"]


def find_missing_datasets(src, datasets_file):
    """List the datasets in datasets_file without a full set of non-empty result files in src."""
    missing = []
    for line in datasets_file.read_text().splitlines():
        if not line.strip():
            continue
        # Lines are "<drone mission ids>, <plot id>"; the workflow joins the two with "_"
        dataset = "_".join(part.strip() for part in line.split(","))
        files = [src / dataset / f"{dataset}{suffix}" for suffix in RESULT_FILE_SUFFIXES]
        if not all(f.is_file() and f.stat().st_size > 0 for f in files):
            missing.append(dataset)
    return missing


def copy_results(src, dest):
    """Replace dest with a copy of src. The old dest is only deleted once the copy has finished."""
    temp = dest.with_name(f"{dest.name}.tmp")
    if temp.exists():
        shutil.rmtree(temp)
    shutil.copytree(src, temp)
    Path(temp, "argo-workflow-name.txt").write_text(src.name + "\n")
    if dest.exists():
        shutil.rmtree(dest)
    temp.rename(dest)


runs = load_eval_runs()

parser = argparse.ArgumentParser(description="Copy evaluation results from the Argo volume.")
parser.add_argument("--run", choices=runs, help="copy only this run (default: all runs)")
parser.add_argument("--workflow-name", help="copy this workflow's results, not the newest")
parser.add_argument(
    "--allow-incomplete", action="store_true", help="copy even if some datasets are missing"
)
args = parser.parse_args()
if args.run is None and (args.workflow_name or args.allow_incomplete):
    parser.error("--workflow-name and --allow-incomplete need --run")

copied = []
no_results = []
incomplete = []

for run in [args.run] if args.run else runs:
    results_folder = paths.argo_eval_results_folder(run)
    workflows = []
    if results_folder.is_dir():
        workflows = [p for p in results_folder.iterdir() if p.is_dir() and any(p.iterdir())]
    if args.workflow_name:
        found = ", ".join(sorted(p.name for p in workflows)) or "none"
        workflows = [p for p in workflows if p.name == args.workflow_name]
        if not workflows:
            sys.exit(f"No results for {args.workflow_name}. Workflows with results: {found}")
    if not workflows:
        no_results.append(run)
        continue

    src = max(workflows, key=lambda p: p.stat().st_mtime)
    modified = datetime.fromtimestamp(src.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
    print(f"\n{run}: {src.name} (last modified {modified})")

    # The copy of the datasets file that step 40 staged for this run, which the workflow read
    datasets_file = (
        paths.argo_eval_run_folder(run) / EVAL_DATASETS_FILES[runs[run]["eval_datasets"]].name
    )
    if not datasets_file.is_file():
        if not args.allow_incomplete:
            print(f"  Not copied: can't check for missing datasets without {datasets_file}")
            incomplete.append(run)
            continue
        print(f"  Can't check for missing datasets without {datasets_file}")
    else:
        missing = find_missing_datasets(src, datasets_file)
        if missing:
            print(f"  Missing results for {len(missing)} datasets: {', '.join(missing)}")
            if not args.allow_incomplete:
                print("  Not copied")
                incomplete.append(run)
                continue

    dest = Path(paths.eval_results_folder, results_folder.name)
    copy_results(src, dest)
    n_datasets = sum(p.is_dir() for p in dest.iterdir())
    print(f"  Copied {n_datasets} dataset folders to {dest}")
    copied.append(run)

print(f"\nCopied: {', '.join(copied) or 'none'}")
print(f"No results yet: {', '.join(no_results) or 'none'}")
print(f"Not copied, incomplete or couldn't be checked: {', '.join(incomplete) or 'none'}")
if incomplete:
    print(
        "If a run has finished and its missing datasets can't be recovered, copy it with "
        "--run <run> --allow-incomplete"
    )
if incomplete or (args.run and not copied):
    sys.exit(1)
