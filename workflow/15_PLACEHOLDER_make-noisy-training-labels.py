"""
Purpose: Within the datasets selected for training, select a random 10% subset of trees and set
their species to a different species present in the same plot, selected at random proportionally
to the species distribution in that plot. 

The source data is on S3 at
'training_data_remote_folder'/<dataset_id>/<dataset_id>_matched-trees.gpkg. The perturbed data
should be saved to the same folder with the filename <dataset_id>_matched-trees_noisylabels-1.gpkg
through ..._noisylabels-5.gpkg. Only this file (not the chipped images) has to be modified because the
images are labeled by tree ID, which is defined in the gpkg.

This script creates perturubed-labels files for all datasets, including the eval datasets, with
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


if __name__ == "__main__":

    # From the species class crosswalk, get the list of focal species, so we
    # only perturb species that are the focus of this study. Save with it the
    # corresponding L2 species so that when we flip species, we ensure to flip
    # to a species that is different at level L2.
    crosswalk = pd.read_csv(paths.species_class_crosswalk_file, dtype=str)
    focal_species = crosswalk.loc[
        crosswalk["primary_species_l2"] == "True", ["species_code", "species_code_l2"]
    ]

    # Get the list of gpkg files from S3, as paths relative to training_data_remote_folder:
    # {dataset}/{dataset}_matched-trees.gpkg. The pattern doesn't match the _noisylabels files this
    # script writes to the same folders, and the leading "/" keeps the chip folders from being listed.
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
    gpkgs = sorted(result.stdout.splitlines())
    print(f"{len(gpkgs)} matched-trees files in {paths.training_data_remote_folder}")
    
    gpkg = gpkgs[3]

    for gpkg in gpkgs:
        print(gpkg)

        # Download to a temporary file and read to geodataframe
        with tempfile.TemporaryDirectory() as temp_folder:
            temp_file = Path(temp_folder, Path(gpkg).name)
            subprocess.run(
                [
                    "rclone",
                    "copyto",
                    f"{paths.training_data_remote_folder}/{gpkg}",
                    str(temp_file),
                ],
                check=True,
            )
            trees = gpd.read_file(temp_file)
        
        # Get all the species in the plot and the frequencies of each
        species_counts = trees["species_code"].value_counts(normalize=True)

        # Make a copy of the focal_species df with the plot-level frequencies merged into it
        focal_species_with_freq = focal_species.merge(
            species_counts.rename("frequency"), left_on="species_code", right_index=True, how="left"
        )

        # Get the number of trees to perturb: 10% of the **focal species** trees
        focal_trees = trees[trees["species_code"].isin(focal_species["species_code"])]
        num_to_perturb = round(len(focal_trees) * prop_to_perturb)

        for noisy_labels_version in range(1, num_noisy_versions + 1):
            # Start each version from the original labels
            noisy_trees = trees.copy()

            # Seed by dataset and version, so that each file's labels are reproducible regardless of
            # which other datasets are on S3. Parse filename into dataset_ids because numpy requires integers to seed the rng
            dataset_ids = [int(x) for x in Path(gpkg).parent.name.split("_")]
            rng = np.random.default_rng([random_seed, noisy_labels_version, *dataset_ids])

            # Randomly select 10% of the **focal species** trees to perturb, without replacement
            indices_to_perturb = focal_trees.sample(n=num_to_perturb, replace=False, random_state=rng).index

            for i in indices_to_perturb:
                # Get the species code of the tree to perturb
                original_species = trees.at[i, "species_code"]

                # Get the L2 species of the tree to perturb
                original_l2 = focal_species.loc[focal_species["species_code"] == original_species, "species_code_l2"].item()

                # Keep the species that are present in the plot and differ from the original at L2
                is_present = focal_species_with_freq["frequency"] > 0
                is_different_l2 = focal_species_with_freq["species_code_l2"] != original_l2
                candidate_new_species = focal_species_with_freq[is_present & is_different_l2]

                if candidate_new_species.empty:
                    # If there are no other species to choose from in the plot,
                    # randomly select a new species from the overall focal species
                    # list (crosswalk), as long as it is a different L2 species.
                    fallback_species = focal_species[focal_species["species_code_l2"] != original_l2]
                    new_species = fallback_species.sample(n=1, random_state=rng)["species_code"].item()
                else:
                    # Randomly select a new species, weighted by the frequencies in the plot
                    new_species = candidate_new_species.sample(
                        n=1, weights="frequency", random_state=rng
                    )["species_code"].item()

                # Set the new species for the tree
                noisy_trees.at[i, "species_code"] = new_species

            # Write to gpkg and upload with noisylabels suffix
            noisy_gpkg = gpkg.replace(
                "_matched-trees.gpkg", f"_matched-trees_noisylabels-{noisy_labels_version}.gpkg"
            )
            with tempfile.TemporaryDirectory() as temp_folder:
                temp_file = Path(temp_folder, Path(noisy_gpkg).name)
                noisy_trees.to_file(temp_file)
                subprocess.run(
                    [
                        "rclone",
                        "copyto",
                        str(temp_file),
                        f"{paths.training_data_remote_folder}/{noisy_gpkg}",
                    ],
                    check=True,
                )
