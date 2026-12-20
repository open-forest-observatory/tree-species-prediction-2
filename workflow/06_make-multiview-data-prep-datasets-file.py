"""
Make the DATASETS_FILE for the multiview training data prep workflow (step 10).

The pairings from 04_pair-drone-with-ground.py are filtered to those with a usable registration
shift in the OFO catalog. The data prep workflow fails on a pair whose shift file is missing or has
an empty x shift, y shift or CRS, which is what is written for pairs reviewed as having no viable
shift.

For each pair, every shift file under any photogrammetry run of its {hn}_{lo} mission is
downloaded, but only the one under paths.photogrammetry_id counts, since the data prep
workflow reads the shift from that run.

Outputs:
    - paths.data_prep_datasets_file: the usable pairs, one "{hn}_{lo}, {plot}" line each, with
      no header, as the data prep workflow expects
    - paths.pair_registration_status_file: every pair with its registration status, and any
      other photogrammetry runs that have a usable shift for it
"""

import shutil
import subprocess
import tempfile
from pathlib import Path

import pandas as pd

from path_config import paths

SHIFT_COLUMNS = ["estimated_shift_x", "estimated_shift_y", "shift_CRS"]

# Registration statuses
USABLE = "usable"
NO_VIABLE_SHIFT = "no viable shift"  # shift file present, but a shift value or the CRS is empty
INVALID = "invalid"  # shift file present, but missing one of SHIFT_COLUMNS
MISSING = "missing"  # no shift file under paths.photogrammetry_id


def shift_file_name(pair_name):
    return f"{pair_name}_ground-reference-shift.csv"


def download_shift_files(pairs_df):
    """
    Download every shift file of the given pairs, under any photogrammetry run, to
    paths.registration_shifts_folder. Its previous contents are deleted first, so shifts
    removed from S3 are not left behind.

    Args:
        pairs_df: DataFrame with dataset_id ({hn}_{lo}) and pair_name ({hn}_{lo}_{plot}) columns
    """
    if paths.registration_shifts_folder.exists():
        shutil.rmtree(paths.registration_shifts_folder)
    paths.registration_shifts_folder.mkdir(parents=True)

    # Include only these pairs' shift files, so only their mission folders are searched
    rules = [
        f"+ /{row.dataset_id}/*/ground-reference-shifts/{shift_file_name(row.pair_name)}"
        for row in pairs_df.itertuples()
    ]
    rules.append("- **")

    with tempfile.NamedTemporaryFile("w", suffix=".txt") as filter_file:
        filter_file.write("\n".join(rules) + "\n")
        filter_file.flush()
        subprocess.run(
            [
                "rclone",
                "copy",
                paths.missions_remote_folder,
                str(paths.registration_shifts_folder),
                "--filter-from",
                filter_file.name,
            ],
            check=True,
        )


def get_shift_status(shift_file):
    """Return the registration status of a downloaded shift file."""
    shift = pd.read_csv(shift_file)
    if not set(SHIFT_COLUMNS).issubset(shift.columns) or len(shift) == 0:
        return INVALID
    if shift[SHIFT_COLUMNS].iloc[0].isna().any():
        return NO_VIABLE_SHIFT
    return USABLE


def get_pair_status(row):
    """
    Return the registration status of a pair under paths.photogrammetry_id, its "method"
    value if the shift file has one, and the other photogrammetry runs with a usable shift.
    """
    status = MISSING
    method = None
    other_usable_runs = []

    shift_files = paths.registration_shifts_folder.glob(
        f"{row.dataset_id}/*/ground-reference-shifts/{shift_file_name(row.pair_name)}"
    )
    for shift_file in sorted(shift_files):
        run_id = shift_file.parent.parent.name
        run_status = get_shift_status(shift_file)
        if run_id == paths.photogrammetry_id:
            status = run_status
            shift = pd.read_csv(shift_file)
            if "method" in shift.columns and len(shift) > 0:
                method = shift["method"].iloc[0]
        elif run_status == USABLE:
            other_usable_runs.append(run_id)

    return pd.Series(
        {
            "registration_status": status,
            "method": method,
            "other_photogrammetry_ids_with_usable_shift": ";".join(other_usable_runs),
        }
    )


if __name__ == "__main__":
    # Read IDs as text so their zero padding is kept
    pairs_df = pd.read_csv(
        paths.ground_plot_drone_mission_matches_file,
        index_col=0,
        dtype={"plot_id": str, "mission_id_hn": str, "mission_id_lo": str},
    )[["plot_id", "mission_id_hn", "mission_id_lo"]]
    pairs_df["plot_id"] = pairs_df["plot_id"].str.zfill(4)
    pairs_df["mission_id_hn"] = pairs_df["mission_id_hn"].str.zfill(6)
    pairs_df["mission_id_lo"] = pairs_df["mission_id_lo"].str.zfill(6)

    # The processed data of a composite is stored under {hn}_{lo}, with the nadir mission first
    pairs_df["dataset_id"] = pairs_df["mission_id_hn"] + "_" + pairs_df["mission_id_lo"]
    pairs_df["pair_name"] = pairs_df["dataset_id"] + "_" + pairs_df["plot_id"]
    pairs_df = (
        pairs_df.drop_duplicates("pair_name")
        .sort_values("pair_name")
        .reset_index(drop=True)
    )
    print(f"Drone-plot pairs: {len(pairs_df)}")

    download_shift_files(pairs_df)

    status_df = pd.concat([pairs_df, pairs_df.apply(get_pair_status, axis=1)], axis=1)
    paths.pair_registration_status_file.parent.mkdir(parents=True, exist_ok=True)
    status_df.to_csv(paths.pair_registration_status_file, index=False)

    print(f"\nRegistration status under {paths.photogrammetry_id}:")
    print(status_df["registration_status"].value_counts().to_string())

    # Pairs that can't be used under this run but could under another one
    elsewhere = status_df[
        (status_df["registration_status"] != USABLE)
        & (status_df["other_photogrammetry_ids_with_usable_shift"] != "")
    ]
    if len(elsewhere) > 0:
        print(
            f"\nWARNING: {len(elsewhere)} pair(s) have no usable shift under "
            f"{paths.photogrammetry_id} but do under another photogrammetry run. They are "
            "left out, since the data prep workflow uses a single run:"
        )
        print(
            elsewhere[
                [
                    "pair_name",
                    "registration_status",
                    "other_photogrammetry_ids_with_usable_shift",
                ]
            ].to_string(index=False)
        )

    usable = status_df[status_df["registration_status"] == USABLE]
    lines = (usable["dataset_id"] + ", " + usable["plot_id"]).tolist()
    paths.data_prep_datasets_file.parent.mkdir(parents=True, exist_ok=True)
    paths.data_prep_datasets_file.write_text("\n".join(lines) + "\n")

    print(f"\nWrote {len(usable)} usable pairs to {paths.data_prep_datasets_file}")
    print(f"Wrote the status of every pair to {paths.pair_registration_status_file}")
