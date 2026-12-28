"""
Helpers for the steps that prepare Argo workflow runs (10a, 30a, 40a).

Each of those steps copies its inputs into the run's folder on the Argo volume with stage_input(),
then writes the workflow parameters to a parameter file in that folder with write_params_file().
They end by printing the command to submit each run, from submit_command().

Imported by the scripts in workflow/ as utils.argo_utils: Python puts a script's own folder on the
import path, so this needs no install.
"""

import json
import shutil
import sys
from pathlib import Path

from path_config import REPO_ROOT, to_pod_path

# Name of the parameter file in each run folder, read by `argo submit --parameter-file`
PARAMS_FILE_NAME = "argo-params.json"

# Pinned copies of the workflows, submitted by the commands the a steps print
WORKFLOW_DEFS_FOLDER = REPO_ROOT / "argo-workflow-defs"


def workflow_uses_param(workflow_file_name, param):
    """
    Whether the pinned copy of a workflow uses a parameter. False if there is no pinned copy yet.

    Argo may not complain about a parameter that a workflow doesn't have, so a run whose results
    would be wrong without it has to be held back by the a step.
    """
    workflow_file = WORKFLOW_DEFS_FOLDER / workflow_file_name
    return (
        workflow_file.is_file()
        and f"{{{{workflow.parameters.{param}}}}}" in workflow_file.read_text()
    )


def prepare_run_folder(run_folder):
    """
    Create an Argo run folder if needed, and delete its old parameter file, so that the run can't be
    submitted until write_params_file() has written a new one. Call it before stage_input().

    The folder's other files are kept, because a workflow submitted earlier may still be reading them.
    Leftover files are harmless: the workflow only reads the paths in the parameter file.

    Args:
        run_folder: the run's folder on the Argo volume (under paths.argo_input_host_folder)
    """
    run_folder.mkdir(parents=True, exist_ok=True)
    Path(run_folder, PARAMS_FILE_NAME).unlink(missing_ok=True)


def stage_input(file, run_folder):
    """
    Copy an input file into an Argo run folder. Exits if the file doesn't exist.

    Args:
        file: path of the file to copy
        run_folder: the run's folder on the Argo volume

    Returns:
        the copy's path as the Argo pods see it
    """
    if not file.is_file():
        sys.exit(f"Missing input: {file}")
    shutil.copy2(file, run_folder)
    print(f"Copied {file} to {run_folder}")
    return to_pod_path(run_folder / file.name)


def s3_path(rclone_path):
    """
    Convert an rclone path, as in path_config (e.g. "js2s3:ofo-public/drone/x"), to the
    "<bucket>/<folder>" form the workflows take (e.g. "ofo-public/drone/x").
    """
    return rclone_path.split(":", 1)[1]


def write_params_file(run_folder, params):
    """
    Write the workflow parameters to the run folder, for `argo submit --parameter-file`.

    Args:
        run_folder: the run's folder on the Argo volume
        params: dict of workflow parameter name to value. Paths must be as the pods see them.
    """
    params = {name: str(value) for name, value in params.items()}
    params_file = Path(run_folder, PARAMS_FILE_NAME)
    params_file.write_text(json.dumps(params, indent=2) + "\n")
    print(f"Wrote the workflow parameters to {params_file}")


def submit_command(workflow_file_name, run_folder):
    """
    Return the shell command that submits a staged run. Its paths are absolute, so it works from any
    folder.

    Args:
        workflow_file_name: name of the pinned workflow in argo-workflow-defs/
        run_folder: the run's folder on the Argo volume, holding its parameter file
    """
    workflow_file = WORKFLOW_DEFS_FOLDER / workflow_file_name
    params_file = Path(run_folder, PARAMS_FILE_NAME)
    return f"argo submit -n argo {workflow_file} --parameter-file {params_file}"
