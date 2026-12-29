"""
Make the class remapping files for the training (step 30) and evaluation (step 40) workflows. Each is
a JSON object mapping original values to lumped classes.

The reference-to-l2 and reference-to-l4 files map a tree's original species_code to its class at each
level the models are trained at. They are passed as CLASS_REMAPPING_FILE to training, and as
REFERENCE_CLASS_REMAPPING_FILE to evaluation. Both workflows drop trees whose species_code is not a
key.

The l2-to-l4 file maps each l2 class to its l4 class. It is passed as PREDICTION_CLASS_REMAPPING_FILE
to evaluations that score an l2 model at l4, to convert the model's predictions.

All the files keep the same species: those flagged as primary at KEEP_LEVEL in the species class
crosswalk. This is the rule 12_create-train-val-split.py uses to choose the trees it balances the
split on, so the l2 and l4 models are trained and evaluated on the same trees, and the l2 model's
predictions, mapped to l4 classes, can be compared with the l4 model's. Species that are primary at
l4 but not at l2 are left out of the l4 files too.

Outputs: paths.class_remapping_reference_to_l2_file, paths.class_remapping_reference_to_l4_file and
paths.class_remapping_l2_to_l4_file
"""

import json

import pandas as pd

from path_config import paths

# Species kept in every file: those primary at this level. Must match LUMP_LEVEL in
# 12_create-train-val-split.py.
KEEP_LEVEL = "l2"

# Crosswalk columns each output file maps from and to
OUTPUT_FILES = {
    paths.class_remapping_reference_to_l2_file: ("species_code", "species_code_l2"),
    paths.class_remapping_reference_to_l4_file: ("species_code", "species_code_l4"),
    paths.class_remapping_l2_to_l4_file: ("species_code_l2", "species_code_l4"),
}


def make_remapping(kept, from_col, to_col):
    """
    Map each value of one crosswalk column to its value in another.

    Args:
        kept: crosswalk rows of the species to keep
        from_col: column with the original values, e.g. "species_code"
        to_col: column with the classes to map them to, e.g. "species_code_l4"

    Returns:
        dict of original value -> class, both as strings
    """
    # Every kept species needs a value in both columns
    for col in (from_col, to_col):
        missing = kept.loc[kept[col].isna(), "species_code"].tolist()
        if missing:
            raise ValueError(f"These species codes have no {col} value: {missing}")

    # A value mapped to two different classes would make the mapping ambiguous
    conflicts = kept.groupby(from_col)[to_col].nunique()
    conflicts = conflicts[conflicts > 1]
    if len(conflicts) > 0:
        raise ValueError(
            f"These {from_col} values map to more than one {to_col} value: "
            f"{conflicts.index.tolist()}"
        )

    # The workflows compare keys and values as strings
    return {
        str(original): str(lumped)
        for original, lumped in sorted(
            zip(kept[from_col], kept[to_col]), key=lambda x: str(x[0])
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

    for output_file, (from_col, to_col) in OUTPUT_FILES.items():
        remapping = make_remapping(kept, from_col, to_col)

        output_file.parent.mkdir(parents=True, exist_ok=True)
        with open(output_file, "w") as f:
            json.dump(remapping, f, indent=2)
            f.write("\n")

        print(
            f"\nMapped {len(remapping)} {from_col} values to {len(set(remapping.values()))} "
            f"{to_col} classes: {sorted(set(remapping.values()))}"
        )
        print(f"Wrote {output_file}")
