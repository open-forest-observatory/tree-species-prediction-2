"""
Purpose: Within the datasets selected for training, select a random 10% subset of trees and set
their species to a different species present in the same plot, selected at random proportionally
to the species distribution in that plot.

The source data is on S3 at
'training_data_remote_folder'/<dataset_id>/<dataset_id>_matched-trees.gpkg. The perturbed data
should be saved to the same folder with the filename <dataset_id>_matched-trees_noisylabels-1.gpkg
through ..._noisylabels-5.gpkg. Only this file (not the chipped images) has to be modified because the
images are labeled by tree ID, which is defined in the gpkg.

Next to each noisy file, a <dataset_id>_matched-trees_noisylabels-<N>_changes.csv lists the trees
whose labels were changed: their original columns (without geometry), with the original species in
species_code and the new one in species_code_noisy.

This script creates perturbed-labels files for all datasets, including the eval datasets, with
the reasoning that for eval, we can specify for the model to be evaluated only on the original,
noise-free gpkg labels.
"""

import subprocess
import tempfile
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

from path_config import paths

prop_to_perturb = 0.1
num_noisy_versions = 5  # Files made per dataset, with suffixes _noisylabels-1 to _noisylabels-5
random_seed = 42


def list_matched_trees_files():
    """
    Return the matched-trees files on S3, as paths relative to training_data_remote_folder:
    {dataset}/{dataset}_matched-trees.gpkg.

    The pattern doesn't match the _noisylabels files this script writes to the same folders, and
    the leading "/" keeps the chip folders from being listed.
    """
    result = subprocess.run(
        [
            "rclone",
            "lsf",
            paths.training_data_remote_folder,
            "--recursive",
            "--files-only",
            "--include",
            "/*/*_matched-trees.gpkg",
        ],
        check=True,
        stdout=subprocess.PIPE,
        text=True,
    )
    return sorted(result.stdout.splitlines())


def download_gpkg(relative_path):
    """Read a gpkg from training_data_remote_folder, via a temporary local copy."""
    with tempfile.TemporaryDirectory() as temp_folder:
        temp_file = Path(temp_folder, Path(relative_path).name)
        subprocess.run(
            [
                "rclone",
                "copyto",
                f"{paths.training_data_remote_folder}/{relative_path}",
                str(temp_file),
            ],
            check=True,
        )
        return gpd.read_file(temp_file)


def upload_table(table, relative_path):
    """
    Write a table to training_data_remote_folder, via a temporary local file. It is written as a
    gpkg or a CSV, depending on the extension of relative_path.
    """
    with tempfile.TemporaryDirectory() as temp_folder:
        temp_file = Path(temp_folder, Path(relative_path).name)
        if temp_file.suffix == ".gpkg":
            table.to_file(temp_file)
        else:
            table.to_csv(temp_file, index=False)
        subprocess.run(
            [
                "rclone",
                "copyto",
                str(temp_file),
                f"{paths.training_data_remote_folder}/{relative_path}",
            ],
            check=True,
        )


def make_rng(dataset_id, noisy_labels_version):
    """
    Return the random number generator for one noisy-labels file.

    It is seeded by the dataset and version, so that each file's labels are reproducible regardless
    of which other datasets are on S3. Seeds must be integers, so the dataset ID
    ("{hn}_{lo}_{plot}") is split into its three IDs.
    """
    dataset_ids = [int(x) for x in dataset_id.split("_")]
    return np.random.default_rng([random_seed, noisy_labels_version, *dataset_ids])


def choose_new_species(original_l2, present_species, focal_species, rng):
    """
    Choose the new species for one tree whose label is changed.

    Args:
        original_l2: the tree's original species, at level L2
        present_species: focal species present in the plot, with species_code, species_code_l2
            and frequency (share of the plot's trees) columns
        focal_species: all focal species, with species_code and species_code_l2 columns
        rng: random number generator

    Returns:
        The new species_code: one present in the plot and different from the original at L2,
        chosen with probability proportional to its frequency in the plot. If no species in the
        plot qualifies, a focal species different at L2: one of the other L2 classes, each
        equally likely, then one of that class's species codes, each equally likely.
    """
    candidates = present_species[present_species["species_code_l2"] != original_l2]

    if candidates.empty:
        # If there are no other species to choose from in the plot, randomly select a new L2
        # class from the other focal L2 classes (crosswalk), each equally likely, then one of its
        # species codes. Choosing the L2 class first keeps classes with several species codes
        # (e.g. PIPJ: PIJE, PIPJ, PIPO) from being chosen more often.
        other_l2 = sorted(set(focal_species["species_code_l2"]) - {original_l2})
        new_l2 = rng.choice(other_l2)
        new_l2_species = focal_species[focal_species["species_code_l2"] == new_l2]
        return new_l2_species.sample(n=1, random_state=rng)["species_code"].item()

    # Randomly select a new species, weighted by the frequencies in the plot
    return candidates.sample(n=1, weights="frequency", random_state=rng)["species_code"].item()


def make_noisy_labels(trees, focal_species, prop_to_perturb, rng):
    """
    Change the species of a random subset of one dataset's focal-species trees.

    Args:
        trees: the dataset's matched trees
        focal_species: the focal species, with species_code and species_code_l2 columns
        prop_to_perturb: share of the focal-species trees to change
        rng: random number generator

    Returns:
        noisy_trees: a copy of trees, with the changed species in species_code
        changes: the changed trees' original rows (without geometry), with the new species in
            species_code_noisy
    """
    noisy_trees = trees.copy()

    # Get all the species in the plot and the frequencies of each, and keep the focal species
    # present in the plot. This depends only on the plot, so it is the same for every tree changed.
    species_counts = trees["species_code"].value_counts(normalize=True)
    focal_species_with_freq = focal_species.merge(
        species_counts.rename("frequency"), left_on="species_code", right_index=True, how="left"
    )
    present_species = focal_species_with_freq[focal_species_with_freq["frequency"] > 0]

    # Get the number of trees to perturb: 10% of the **focal species** trees
    focal_trees = trees[trees["species_code"].isin(focal_species["species_code"])]
    num_to_perturb = round(len(focal_trees) * prop_to_perturb)

    # Randomly select 10% of the **focal species** trees to perturb, without replacement
    indices_to_perturb = focal_trees.sample(n=num_to_perturb, replace=False, random_state=rng).index

    for i in indices_to_perturb:
        # Get the species code of the tree to perturb, and its L2 species
        original_species = trees.at[i, "species_code"]
        original_l2 = focal_species.loc[
            focal_species["species_code"] == original_species, "species_code_l2"
        ].item()

        noisy_trees.at[i, "species_code"] = choose_new_species(
            original_l2, present_species, focal_species, rng
        )

    changes = pd.DataFrame(trees.loc[indices_to_perturb].drop(columns="geometry"))
    changes["species_code_noisy"] = noisy_trees.loc[indices_to_perturb, "species_code"]

    return noisy_trees, changes


if __name__ == "__main__":

    # From the species class crosswalk, get the list of focal species, so we
    # only perturb species that are the focus of this study. Save with it the
    # corresponding L2 species so that when we flip species, we ensure to flip
    # to a species that is different at level L2.
    crosswalk = pd.read_csv(paths.species_class_crosswalk_file, dtype=str)
    focal_species = crosswalk.loc[
        crosswalk["primary_species_l2"] == "True", ["species_code", "species_code_l2"]
    ]

    gpkgs = list_matched_trees_files()
    print(f"{len(gpkgs)} matched-trees files in {paths.training_data_remote_folder}")

    for n, gpkg in enumerate(gpkgs, start=1):
        print(f"[{n}/{len(gpkgs)}] {gpkg}")
        dataset_id = Path(gpkg).parent.name
        trees = download_gpkg(gpkg)

        for noisy_labels_version in range(1, num_noisy_versions + 1):
            # Each version starts from the original labels, with its own generator
            rng = make_rng(dataset_id, noisy_labels_version)
            noisy_trees, changes = make_noisy_labels(trees, focal_species, prop_to_perturb, rng)

            # Upload with the noisylabels suffix, and the list of changes next to it
            noisy_gpkg = gpkg.replace(
                "_matched-trees.gpkg", f"_matched-trees_noisylabels-{noisy_labels_version}.gpkg"
            )
            upload_table(noisy_trees, noisy_gpkg)
            upload_table(changes, noisy_gpkg.replace(".gpkg", "_changes.csv"))
            print(f"  version {noisy_labels_version}: changed {len(changes)} trees")
