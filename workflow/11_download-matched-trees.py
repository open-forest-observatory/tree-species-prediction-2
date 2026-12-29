"""
Download the _matched-trees.gpkg file of every dataset in
training_data_remote_folder. This is not used for model training or eval (those
Argo workflows pull directly from S3), but is used for the scripts that generate
the training and eval datasets lists.

Only the gpkgs are copied (not the image chips). The remote folder structure is
kept:
    matched_trees_folder/{hn}_{lo}_{plot}/{hn}_{lo}_{plot}_matched-trees.gpkg

The folder is synced, not just copied to: a matched-trees file no longer on S3
is deleted here, with its folder once empty. 12 and 14 take every dataset folder
in matched_trees_folder, so a dataset left behind from an earlier data prep run
would otherwise be used.
"""

import subprocess

from path_config import paths

if __name__ == "__main__":
    paths.matched_trees_folder.mkdir(parents=True, exist_ok=True)

    subprocess.run(
        [
            "rclone",
            "sync",
            paths.training_data_remote_folder,
            str(paths.matched_trees_folder),
            "--include",
            "*_matched-trees.gpkg",
        ],
        check=True,
    )

    gpkgs = sorted(paths.matched_trees_folder.glob("*/*_matched-trees.gpkg"))
    print(f"{len(gpkgs)} matched-trees files in {paths.matched_trees_folder}")
