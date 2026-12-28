"""
Make the class remapping files for the training (step 30) and evaluation (step 40) workflows, one
for each class level the models are trained at (l2 and l4). They are passed as CLASS_REMAPPING_FILE
to training, and as REFERENCE_CLASS_REMAPPING_FILE to evaluation.

Each file is a JSON object mapping an original species_code to the lumped class the model is
trained to predict. Both workflows drop trees whose species_code is not a key.

Both files keep the same species: those flagged as primary at KEEP_LEVEL in the species class
crosswalk. This is the rule 12_create-train-val-split.py uses to choose the trees it balances the
split on, so the l2 and l4 models are trained and evaluated on the same trees, and the l2 model's
predictions can later be mapped to l4 classes and compared with the l4 model's. Species that are
primary at l4 but not at l2 are left out of the l4 file too.

Outputs: paths.class_remapping_l2_file and paths.class_remapping_l4_file
"""

import json

import pandas as pd

from path_config import paths

# Species kept in every file: those primary at this level. Must match LUMP_LEVEL in
# 12_create-train-val-split.py.
KEEP_LEVEL = "l2"

# Class level of each output file
OUTPUT_FILES = {
    "l2": paths.class_remapping_l2_file,
    "l4": paths.class_remapping_l4_file,
}


def make_remapping(kept, level):
    """
    Map each kept species_code to its class at the given level.

    Args:
        kept: crosswalk rows of the species to keep
        level: class level, e.g. "l4"

    Returns:
        dict of species_code -> class, both as strings
    """
    class_col = f"species_code_{level}"

    # Every kept species needs a class at this level
    missing = kept.loc[kept[class_col].isna(), "species_code"].tolist()
    if missing:
        raise ValueError(f"These species codes have no {class_col} value: {missing}")

    # A species_code mapped to two different classes would make the mapping ambiguous
    conflicts = kept.groupby("species_code")[class_col].nunique()
    conflicts = conflicts[conflicts > 1]
    if len(conflicts) > 0:
        raise ValueError(
            f"These species codes map to more than one {class_col} value: "
            f"{conflicts.index.tolist()}"
        )

    # The workflows compare keys and values as strings
    return {
        str(species): str(lumped)
        for species, lumped in sorted(
            zip(kept["species_code"], kept[class_col]), key=lambda x: str(x[0])
        )
    }


if __name__ == "__main__":
    crosswalk = pd.read_csv(paths.species_class_crosswalk_file)

    # Keep the species that are primary at KEEP_LEVEL. Compare to True as
    # 12_create-train-val-split.py does, so that a blank flag is treated as not primary.
    kept = crosswalk[crosswalk[f"primary_species_{KEEP_LEVEL}"] == True]  # noqa: E712

    dropped = sorted(set(crosswalk["species_code"].astype(str)) - set(kept["species_code"].astype(str)))
    print(f"Keeping {len(kept)} species codes (primary at {KEEP_LEVEL})")
    print(f"Species codes left out (not primary at {KEEP_LEVEL}): {dropped}")

    for level, output_file in OUTPUT_FILES.items():
        remapping = make_remapping(kept, level)

        output_file.parent.mkdir(parents=True, exist_ok=True)
        with open(output_file, "w") as f:
            json.dump(remapping, f, indent=2)
            f.write("\n")

        print(
            f"\n{level}: mapped {len(remapping)} species codes to {len(set(remapping.values()))} "
            f"classes: {sorted(set(remapping.values()))}"
        )
        print(f"Wrote {output_file}")
