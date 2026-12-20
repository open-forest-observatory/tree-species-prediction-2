"""
Helpers for the steps that prepare an Argo workflow run (10a, 30a, 40a).

Each of those steps copies its inputs into the run's folder on the Argo volume with stage_inputs(),
then writes the workflow parameters to a parameter file in that folder with write_params_file().
The matching b step (e.g. 40b) submits the workflow with that file.

Imported by the scripts next to it in workflow/: Python puts a script's own folder on the import
path, so this needs no install.
"""

import json
import shutil
import sys
from pathlib import Path

from path_config import to_pod_path

# Name of the parameter file in each run folder, read by `argo submit --parameter-file`
PARAMS_FILE_NAME = "argo-params.json"


def stage_inputs(run_folder, files):
    """
    Copy input files into an Argo run folder.

    Every file is checked before any is copied, so a missing one (e.g. a model file still named
    PLACEHOLDER_<name>) leaves the run folder untouched.

    Args:
        run_folder: the run's folder on the Argo volume (under paths.argo_input_host_folder)
        files: paths of the files to copy

    Returns:
        dict mapping each file's original path to its copy's path as the Argo pods see it
    """
    missing = [str(f) for f in files if not Path(f).is_file()]
    if missing:
        sys.exit("Missing inputs:\n  " + "\n  ".join(missing))

    run_folder = Path(run_folder)
    run_folder.mkdir(parents=True, exist_ok=True)
    pod_paths = {}
    for f in files:
        f = Path(f)
        shutil.copy2(f, run_folder)
        print(f"Copied {f} to {run_folder}")
        pod_paths[f] = to_pod_path(run_folder / f.name)
    return pod_paths


def s3_path(rclone_path):
    """
    Convert an rclone path, as in path_config (e.g. "js2s3:ofo-public/drone/x"), to the
    "<bucket>/<folder>" form the workflows take (e.g. "ofo-public/drone/x").
    """
    return rclone_path.split(":", 1)[1]


def write_params_file(run_folder, params, submit_script):
    """
    Write the workflow parameters to the run folder, for `argo submit --parameter-file`, and print
    the command for the next step.

    Args:
        run_folder: the run's folder on the Argo volume
        params: dict of workflow parameter name to value. Paths must be as the pods see them.
        submit_script: file name of the b step that submits the workflow, in workflow/

    Returns:
        path of the parameter file
    """
    params = {name: str(value) for name, value in params.items()}
    params_file = Path(run_folder, PARAMS_FILE_NAME)
    params_file.write_text(json.dumps(params, indent=2) + "\n")

    print(f"\nWorkflow parameters written to {params_file}:")
    width = max(len(name) for name in params)
    for name, value in params.items():
        print(f"  {name:<{width}}  {value}")
    print(f"\nNext, submit the workflow with:\n  {Path(__file__).parent / submit_script} {params_file}")
    return params_file
