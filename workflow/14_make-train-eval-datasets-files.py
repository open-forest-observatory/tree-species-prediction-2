"""
Make the DATASETS_FILE inputs for the training (step 30) and evaluation (step
40) workflows.

Training files come from the train/val split written by
12_create-train-val-split.py, with one "{hn}_{lo}_{plot},train" or "...,val"
line per dataset. Datasets that 12 could not assign to a split (plots with no
primary species) are left out, since the training workflow only accepts "train"
or "val".

Evaluation files list the datasets of the withheld test plots
(withhold_from_training == True in the ground-reference plots file), with one
"{hn}_{lo}, {plot}" line each. 12 leaves these out of the split, so they are
found the same way 12 finds datasets: the dataset folders downloaded by
11_download-matched-trees.py.

Each file is also written for the North Yuba area only, keeping the datasets in
the pairings from 05_subset-pairings-to-yuba.py. The Yuba training file keeps
the same train/val assignment as the full one.

Also, based on the full train/val data, write 5 random 50% subsets of train/val
datasets files for sensitivity testing.

Outputs:
    - paths.train_datasets_file and paths.train_datasets_yuba_file
    - paths.train_datasets_subset_file(i) for i in 1 to N_TRAIN_SUBSETS
    - paths.eval_datasets_file and paths.eval_datasets_yuba_file
"""

from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

from path_config import N_TRAIN_SUBSETS, paths

SEED = 42


def read_withheld_plot_ids():
    """
    Return the IDs of the ground plots withheld from training as the test set: those with
    withhold_from_training set to True in the ground-reference plots file. A blank value counts as
    not withheld.
    """
    plots = gpd.read_file(
        paths.ground_reference_plots_file,
        columns=["plot_id", "withhold_from_training"],
        ignore_geometry=True,
    )
    # Accept true/false values and their text forms ("True", "true", "1"), in case a version of the
    # file stores the column as text
    flag = plots["withhold_from_training"].astype(str).str.strip().str.lower()
    withheld = plots[flag.isin(["true", "1", "1.0"])]
    return set(withheld["plot_id"].astype(str).str.zfill(4))


def split_dataset_id(dataset):
    """Split a "{hn}_{lo}_{plot}" dataset ID into its drone ("{hn}_{lo}") and plot parts."""
    drone_id, plot_id = dataset.rsplit("_", 1)
    return drone_id, plot_id


def read_yuba_datasets():
    """Return the set of "{hn}_{lo}_{plot}" dataset IDs in the North Yuba pairings."""
    yuba_df = pd.read_csv(
        paths.yuba_ground_plot_drone_mission_matches_file,
        index_col=0,
        dtype={"plot_id": str, "mission_id_hn": str, "mission_id_lo": str},
    )
    return set(
        yuba_df["mission_id_hn"].str.zfill(6)
        + "_"
        + yuba_df["mission_id_lo"].str.zfill(6)
        + "_"
        + yuba_df["plot_id"].str.zfill(4)
    )


def write_lines(path: Path, lines):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{line}\n" for line in lines))


def write_train_file(path: Path, split_df):
    write_lines(path, (split_df["dataset"] + "," + split_df["split"]).tolist())
    counts = split_df["split"].value_counts()
    print(
        f"Wrote {len(split_df)} datasets ({counts.get('train', 0)} train, "
        f"{counts.get('val', 0)} val) to {path}"
    )
    if counts.get("train", 0) == 0 or counts.get("val", 0) == 0:
        print(f"WARNING: {path.name} has no train or no val datasets")


def write_eval_file(path: Path, datasets):
    lines = []
    for dataset in datasets:
        drone_id, plot_id = split_dataset_id(dataset)
        lines.append(f"{drone_id}, {plot_id}")
    write_lines(path, lines)
    print(f"Wrote {len(datasets)} datasets to {path}")


if __name__ == "__main__":
    yuba_datasets = read_yuba_datasets()

    # ----- Training -----
    split_df = pd.read_csv(
        paths.train_val_split_file, dtype={"dataset": str, "plot_id": str}
    ).sort_values("dataset")

    unassigned = split_df[~split_df["split"].isin(["train", "val"])]
    if len(unassigned) > 0:
        print(
            f"Leaving out {len(unassigned)} dataset(s) with no train/val assignment: "
            f"{unassigned['dataset'].tolist()}"
        )
    split_df = split_df[split_df["split"].isin(["train", "val"])]

    write_train_file(paths.train_datasets_file, split_df)
    write_train_file(
        paths.train_datasets_yuba_file,
        split_df[split_df["dataset"].isin(yuba_datasets)],
    )

    # Random 50% subsets of the full training datasets, drawn separately from train and val so each
    # subset keeps the same train/val ratio. The generator is shared across the loop so that the
    # subsets differ from each other but are the same on every run.
    rng = np.random.default_rng(SEED)
    for i in range(1, N_TRAIN_SUBSETS + 1):
        split_subset_df = (
            split_df.groupby("split")
            .sample(frac=0.5, random_state=rng)
            .sort_values("dataset")
        )
        write_train_file(paths.train_datasets_subset_file(i), split_subset_df)

    # ----- Evaluation -----
    all_datasets = sorted(
        d.name for d in paths.matched_trees_folder.iterdir() if d.is_dir()
    )
    withheld_plot_ids = read_withheld_plot_ids()
    eval_datasets = [
        d for d in all_datasets if split_dataset_id(d)[1] in withheld_plot_ids
    ]

    # Test plots must not also be used for training
    overlap = set(split_df["plot_id"].str.zfill(4)) & withheld_plot_ids
    if overlap:
        raise ValueError(f"Withheld plots appear in the train/val split: {sorted(overlap)}")

    plots_without_data = sorted(
        withheld_plot_ids - {split_dataset_id(d)[1] for d in eval_datasets}
    )
    if plots_without_data:
        print(
            f"Note: {len(plots_without_data)} withheld plot(s) have no dataset with matched "
            f"trees: {plots_without_data}"
        )

    write_eval_file(paths.eval_datasets_file, eval_datasets)
    write_eval_file(
        paths.eval_datasets_yuba_file,
        [d for d in eval_datasets if d in yuba_datasets],
    )
