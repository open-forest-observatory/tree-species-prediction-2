"""
Load the tables that define the training and evaluation runs: train-runs.csv and eval-runs.csv at
the repo root. To add, remove or change a run, edit those files. Used by 30, 40 and 41.

train-runs.csv, one row per model to train:
  train_run: the run's name. Its folders are named train-<run>.
  train_datasets: datasets to train on: full, yuba or subset-N
  train_class_level: classes the model predicts: l2 or l4
  labels: tree labels to train on: original or noisylabels-N
  train_mission_type: drone images to train on: all (nadir and oblique), nadir or oblique

eval-runs.csv, one row per evaluation of a trained model. A model can have several.
  eval_run: the run's name, passed to 41. Its folders are named eval-<run>.
  train_run: the run in train-runs.csv whose model is evaluated
  eval_datasets: test datasets to evaluate on: full or yuba
  eval_class_level: classes to score at: l2 or l4. Can be coarser than the model's (an l2 model
    scored at l4), but not finer.
  eval_mission_type: drone images to predict from: all, nadir or oblique. Can differ from the images
    the model was trained on.
The evaluation always uses the original labels.

Imported by the scripts in workflow/ as utils.run_tables, like argo_utils.py.
"""

import re

import pandas as pd

from path_config import N_NOISY_LABELS_VERSIONS, N_TRAIN_SUBSETS, paths

# The values allowed in each column, and what each stands for
TRAIN_DATASETS_FILES = {
    "full": paths.train_datasets_file,
    "yuba": paths.train_datasets_yuba_file,
    **{f"subset-{i}": paths.train_datasets_subset_file(i) for i in range(1, N_TRAIN_SUBSETS + 1)},
}
EVAL_DATASETS_FILES = {
    "full": paths.eval_datasets_file,
    "yuba": paths.eval_datasets_yuba_file,
}
# Class level: file mapping the reference species codes to it
REFERENCE_REMAPPING_FILES = {
    "l2": paths.class_remapping_reference_to_l2_file,
    "l4": paths.class_remapping_reference_to_l4_file,
}
# (Class level the model predicts, class level to score at): file mapping the predictions from one to
# the other. Not needed when the two are the same.
PREDICTION_REMAPPING_FILES = {
    ("l2", "l4"): paths.class_remapping_l2_to_l4_file,
}
# End of the matched trees' file names, after {dataset}
LABELS_FILE_SUFFIXES = {
    "original": "_matched-trees.gpkg",
    **{
        f"noisylabels-{i}": paths.noisy_labels_file_suffix(i)
        for i in range(1, N_NOISY_LABELS_VERSIONS + 1)
    },
}

# Which images of each nadir/oblique mission pair to use. These are the values the workflows'
# MISSION_TYPE parameter accepts.
MISSION_TYPES = ("all", "nadir", "oblique")


def _load_table(path, name_column, allowed):
    """
    Read a run table and check it.

    Args:
        path: the CSV file
        name_column: the column with the run's name, which must be the first
        allowed: dict of column name to its allowed values, for every other column

    Returns:
        dict of run name to a dict of the run's other columns, in the file's order
    """
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    columns = [name_column, *allowed]
    if list(table.columns) != columns:
        raise ValueError(f"{path} must have the columns {columns}, not {list(table.columns)}")

    errors = []
    for name in table.loc[table[name_column].duplicated(), name_column].unique():
        errors.append(f"{name_column} {name!r} is listed more than once")
    for row in table.to_dict("records"):
        name = row[name_column]
        # Run names are used in folder names and on the command line
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", name):
            errors.append(f"{name_column} {name!r} may only have letters, digits, - and _")
        for column, values in allowed.items():
            if row[column] not in values:
                errors.append(
                    f"{name_column} {name!r}: {column} is {row[column]!r}, must be one of "
                    f"{', '.join(values)}"
                )
    if errors:
        raise ValueError(f"Problems in {path}:\n  " + "\n  ".join(errors))

    return table.set_index(name_column).to_dict("index")


def load_train_runs():
    """Return the training runs, as a dict of run name to its columns in train-runs.csv."""
    return _load_table(
        paths.train_runs_file,
        "train_run",
        {
            "train_datasets": TRAIN_DATASETS_FILES,
            "train_class_level": REFERENCE_REMAPPING_FILES,
            "labels": LABELS_FILE_SUFFIXES,
            "train_mission_type": MISSION_TYPES,
        },
    )


def load_eval_runs():
    """
    Return the evaluation runs, as a dict of run name to its columns in eval-runs.csv, plus
    train_class_level, the class level its model was trained at.
    """
    train_runs = load_train_runs()
    runs = _load_table(
        paths.eval_runs_file,
        "eval_run",
        {
            "train_run": train_runs,
            "eval_datasets": EVAL_DATASETS_FILES,
            "eval_class_level": REFERENCE_REMAPPING_FILES,
            "eval_mission_type": MISSION_TYPES,
        },
    )
    for name, run in runs.items():
        run["train_class_level"] = train_runs[run["train_run"]]["train_class_level"]
        if run["train_class_level"] == "l4" and run["eval_class_level"] == "l2":
            raise ValueError(
                f"{paths.eval_runs_file}: eval_run {name!r} scores an l4 model at l2, but l4 classes "
                "can't be split into l2 classes"
            )
    return runs
