"""
Helpers for the steps that prepare Argo workflow runs (10, 30, 40).

Each of those steps copies its inputs into the run's folder on the Argo volume with stage_input(),
then writes the workflow parameters to a parameter file in that folder with write_params_file().
They end by printing the commands to submit each run, with print_submit_commands().

Imported by the scripts in workflow/ as utils.argo_utils: Python puts a script's own folder on the
import path, so this needs no install.
"""

import json
import shutil
import sys
from pathlib import Path

from path_config import REPO_ROOT, paths, to_pod_path

# Name of the parameter file in each run folder, read by `argo submit --parameter-file`
PARAMS_FILE_NAME = "argo-params.json"

# Pinned copies of the workflows, submitted by the commands the staging steps print
WORKFLOW_DEFS_FOLDER = REPO_ROOT / "argo-workflow-defs"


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


def print_submit_commands(workflow_file_name, run_folders):
    """
    Print the shell commands that submit staged runs, in two versions: to run on this machine, or on a
    local machine that can't read the Argo volume, after copying the parameter files there.

    Args:
        workflow_file_name: name of the pinned workflow in argo-workflow-defs/
        run_folders: the runs' folders on the Argo volume, each holding its parameter file
    """
    # Absolute paths, so these work from any folder
    print("\n===== To submit from this machine =====\n")
    for run_folder in run_folders:
        print(
            f"argo submit -n argo {WORKFLOW_DEFS_FOLDER / workflow_file_name} "
            f"--parameter-file {run_folder / PARAMS_FILE_NAME}"
        )

    # The copy keeps one subfolder per run, since the parameter files all have the same name. It takes
    # those of every staged run, including other steps', and nothing else in the run folders.
    # The connection is given in the command, so it needs no rclone remote for this VM. rclone gets the
    # ssh key from the local machine's ssh-agent.
    local_folder = paths.local_params_folder
    print("\n===== To submit from your local machine =====")
    print("\nFirst copy the parameter files there (again after each rerun of this script):\n")
    print(
        f"rclone copy --include '/*/{PARAMS_FILE_NAME}' "
        f"':sftp,host={paths.vm_ssh_host},user={paths.vm_ssh_user}:{paths.argo_input_host_folder}' "
        f"{local_folder}"
    )
    print("\nThen submit, from the root of your local clone of this repo:\n")
    for run_folder in run_folders:
        print(
            f"argo submit -n argo {WORKFLOW_DEFS_FOLDER.name}/{workflow_file_name} "
            f"--parameter-file {local_folder}/{run_folder.name}/{PARAMS_FILE_NAME}"
        )
