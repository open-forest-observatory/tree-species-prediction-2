"""
Report the size distribution of the tree chips, and recommend a model input size from it.

The size of a chip is its long edge, in pixels. The recommended input size is the 75th percentile of
the training split, rounded up to a multiple of 32.

The chips are in zip files on S3, about 150 GB in total:
    {training_data_remote_folder}/{hn}_{lo}_{plot}/chips/{mission}_images.zip
Nothing is saved to disk. Each zip is streamed over HTTPS, and only the width and height at the
start of each PNG are kept.

Only the chips of trees used by the split in 12_create-train-val-split.py are counted: predicted
live, and of a primary species. A chip is named by the unique_ID of its tree in the dataset's
matched-trees file. Train and val datasets come from the split file, and test datasets are those of
the withheld plots.

"""

import http.client
import io
import struct
import time
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import PurePosixPath
from urllib.parse import quote, urlencode
from xml.etree import ElementTree

import geopandas as gpd
import numpy as np
import pandas as pd

from path_config import paths

# Address of the S3 server behind the js2s3: rclone remote
S3_HOST = "js2.jetstream-cloud.org"
S3_PORT = 8001
# Must match LUMP_LEVEL in 12_create-train-val-split.py
LUMP_LEVEL = "l2"
INPUT_SIZE_PERCENTILE = 75
INPUT_SIZE_MULTIPLE = 32
PERCENTILES = {"min": 0, "p25": 25, "p50": 50, "p75": 75, "p90": 90, "p95": 95, "p99": 99, "max": 100}
SPLITS = ["train", "val", "test"]
# Number of zips streamed at the same time
N_WORKERS = 8
MAX_ATTEMPTS = 5
STREAM_BLOCK_BYTES = 1024 * 1024
# Bytes read from the start of each PNG to get its size. The size is in the first 24 bytes, but the
# zip compression can put a table of a few hundred bytes before them.
PNG_START_BYTES = 1024


# Reading from S3


def s3_get(url_path, start=None, end=None):
    """Start a GET request, optionally for a byte range. Returns the connection and response."""
    headers = {}
    if start is not None:
        headers["Range"] = f"bytes={start}-{'' if end is None else end}"
    connection = http.client.HTTPSConnection(S3_HOST, S3_PORT, timeout=60)
    try:
        connection.request("GET", url_path, headers=headers)
        response = connection.getresponse()
        expected_status = 200 if start is None else 206
        if response.status != expected_status:
            raise OSError(f"HTTP {response.status} for {url_path}")
    except BaseException:
        connection.close()
        raise
    return connection, response


def with_retries(function):
    """Call a function, trying again if the connection fails."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return function()
        except (OSError, http.client.HTTPException):
            if attempt == MAX_ATTEMPTS:
                raise
            time.sleep(2**attempt)


def s3_read(url_path, start=None, end=None):
    """Return the bytes of an object, or of a range of it."""

    def read():
        connection, response = s3_get(url_path, start, end)
        try:
            return response.read()
        finally:
            connection.close()

    return with_retries(read)


def list_chip_zips():
    """Return a DataFrame of the chip zips on S3, with dataset, key and size (bytes) columns."""
    bucket, prefix = paths.training_data_remote_folder.split(":", 1)[1].split("/", 1)
    prefix = prefix.rstrip("/") + "/"

    zips = []
    token = None
    while True:
        query = {"list-type": 2, "prefix": prefix}
        if token:
            query["continuation-token"] = token
        root = ElementTree.fromstring(s3_read(f"/{bucket}?{urlencode(query)}"))
        for item in root.findall("{*}Contents"):
            key = item.findtext("{*}Key")
            if key.endswith("_images.zip"):
                zips.append(
                    {
                        "dataset": key[len(prefix) :].split("/")[0],
                        "url_path": f"/{bucket}/{quote(key)}",
                        "size": int(item.findtext("{*}Size")),
                    }
                )
        token = root.findtext("{*}NextContinuationToken")
        if not token:
            return pd.DataFrame(zips, columns=["dataset", "url_path", "size"])


class S3File(io.RawIOBase):
    """A read-only, seekable S3 object, so that zipfile can read a zip's list of files without
    reading the rest of the zip."""

    def __init__(self, url_path, size):
        self.url_path = url_path
        self.size = size
        self.position = 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=io.SEEK_SET):
        base = {io.SEEK_SET: 0, io.SEEK_CUR: self.position, io.SEEK_END: self.size}
        self.position = base[whence] + offset
        return self.position

    def readinto(self, buffer):
        end = min(self.position + len(buffer), self.size)
        if end <= self.position:
            return 0
        data = s3_read(self.url_path, self.position, end - 1)
        buffer[: len(data)] = data
        self.position += len(data)
        return len(data)


# Chip sizes


def parse_long_edge(entry_bytes, compress_type, name):
    """Return the long edge of a PNG, from the bytes at the start of its entry in a zip."""
    # A zip entry starts with a 30-byte header, then its name and an extra field, then the file
    name_length, extra_length = struct.unpack("<HH", entry_bytes[26:30])
    data = entry_bytes[30 + name_length + extra_length :]
    if compress_type == zipfile.ZIP_DEFLATED:
        data = zlib.decompressobj(-zlib.MAX_WBITS).decompress(data, 24)
    elif compress_type != zipfile.ZIP_STORED:
        raise ValueError(f"Unsupported zip compression for {name}")
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        raise ValueError(f"Not a PNG: {name}")
    width, height = struct.unpack(">II", data[16:24])
    return max(width, height)


def read_exactly(response, n_bytes):
    data = response.read(n_bytes)
    if len(data) != n_bytes:
        raise OSError("Connection closed early")
    return data


def read_zip_chip_sizes(url_path, size, tree_ids):
    """
    Stream a zip and return the long edge of each chip whose tree is in tree_ids.

    Args:
        url_path: Path of the zip on the S3 server
        size: Size of the zip in bytes
        tree_ids: Set of tree IDs to read the chips of

    Returns:
        Tuple of (list of (tree_id, long_edge), number of chips in the zip)
    """
    with zipfile.ZipFile(io.BufferedReader(S3File(url_path, size), 256 * 1024)) as z:
        chips = [i for i in z.infolist() if i.filename.lower().endswith(".png")]

    wanted = sorted(
        (c for c in chips if PurePosixPath(c.filename).stem in tree_ids),
        key=lambda c: c.header_offset,
    )
    results = []

    def stream_remaining():
        # After a dropped connection, this continues from the first chip not yet read
        if len(results) == len(wanted):
            return
        position = wanted[len(results)].header_offset
        connection, response = s3_get(url_path, position)
        try:
            for chip in wanted[len(results) :]:
                # Skip to this chip
                while position < chip.header_offset:
                    n_bytes = min(STREAM_BLOCK_BYTES, chip.header_offset - position)
                    read_exactly(response, n_bytes)
                    position += n_bytes
                header = read_exactly(response, 30)
                name_length, extra_length = struct.unpack("<HH", header[26:30])
                n_bytes = name_length + extra_length + min(PNG_START_BYTES, chip.compress_size)
                entry_bytes = header + read_exactly(response, n_bytes)
                position += len(entry_bytes)
                results.append(
                    (
                        PurePosixPath(chip.filename).stem,
                        parse_long_edge(entry_bytes, chip.compress_type, chip.filename),
                    )
                )
        finally:
            connection.close()

    with_retries(stream_remaining)
    return results, len(chips)


def read_chip_sizes(datasets, trees):
    """
    Read the long edge of every chip of the given trees.

    Args:
        datasets: DataFrame with dataset and split columns
        trees: DataFrame with dataset, tree_id and species columns

    Returns:
        DataFrame with one row per chip: dataset, tree_id, long_edge, split and species columns
    """
    zips = list_chip_zips()
    missing = sorted(set(datasets["dataset"]) - set(zips["dataset"]))
    if missing:
        print(f"WARNING: {len(missing)} dataset(s) have no chip zips on S3: {missing}")
    # Start the largest zips first. The zips are read in parallel, so if a large one started last, the
    # other workers would finish and sit idle while it was still being read. This would make the run longer.
    zips = zips[zips["dataset"].isin(datasets["dataset"])].sort_values("size", ascending=False)
    tree_ids = trees.groupby("dataset")["tree_id"].agg(set).to_dict()

    print(f"Streaming {len(zips)} zips ({zips['size'].sum() / 1e9:.0f} GB). Nothing is saved to disk.")
    start_time = time.time()
    chips = []
    n_chips_in_zips = 0
    done_bytes = 0
    executor = ThreadPoolExecutor(N_WORKERS)
    try:
        futures = {
            executor.submit(
                read_zip_chip_sizes, z.url_path, z.size, tree_ids.get(z.dataset, set())
            ): z
            for z in zips.itertuples(index=False)
        }
        for n_done, future in enumerate(as_completed(futures), start=1):
            z = futures[future]
            results, n_chips = future.result()
            chips.extend((z.dataset, tree_id, long_edge) for tree_id, long_edge in results)
            n_chips_in_zips += n_chips
            done_bytes += z.size
            if n_done % 10 == 0 or n_done == len(zips):
                print(
                    f"  {n_done}/{len(zips)} zips, {done_bytes / zips['size'].sum():.0%} of data, "
                    f"{(time.time() - start_time) / 60:.1f} min",
                    flush=True,
                )
    finally:
        # If a zip failed, don't start the ones still waiting
        executor.shutdown(cancel_futures=True)

    print(
        f"Chips in these zips: {n_chips_in_zips:,}. Used: {len(chips):,}. Left out (tree not live, "
        f"not a primary species, or not in the matched trees): {n_chips_in_zips - len(chips):,}"
    )
    chips = pd.DataFrame(chips, columns=["dataset", "tree_id", "long_edge"])
    chips = chips.merge(datasets, on="dataset", validate="many_to_one")
    return chips.merge(trees, on=["dataset", "tree_id"], validate="many_to_one")


# Inputs

def read_withheld_plot_ids():
    """Return the IDs of the withheld test plots, found the same way as in 12 and 14."""
    plots = gpd.read_file(
        paths.ground_reference_plots_file,
        columns=["plot_id", "withhold_from_training"],
        ignore_geometry=True,
    )
    flag = plots["withhold_from_training"].astype(str).str.strip().str.lower()
    withheld = plots[flag.isin(["true", "1", "1.0"])]
    return set(withheld["plot_id"].astype(str).str.zfill(4))


def read_datasets():
    """Return a DataFrame of dataset and split (train, val or test)."""
    split_df = pd.read_csv(paths.train_val_split_file, dtype=str)
    unassigned = split_df.loc[~split_df["split"].isin(["train", "val"]), "dataset"].tolist()
    if unassigned:
        print(f"Leaving out {len(unassigned)} dataset(s) with no train/val assignment: {unassigned}")
    split_df = split_df.loc[split_df["split"].isin(["train", "val"]), ["dataset", "split"]]

    withheld_plot_ids = read_withheld_plot_ids()
    test_datasets = sorted(
        d.name
        for d in paths.matched_trees_folder.iterdir()
        if d.is_dir() and d.name.rsplit("_", 1)[1] in withheld_plot_ids
    )
    overlap = set(split_df["dataset"]) & set(test_datasets)
    if overlap:
        raise ValueError(f"Withheld datasets appear in the train/val split: {sorted(overlap)}")

    test_df = pd.DataFrame({"dataset": test_datasets, "split": "test"})
    return pd.concat([split_df, test_df], ignore_index=True)


def read_trees(dataset_names):
    """Return the live trees of primary species, with dataset, tree_id and species columns."""
    crosswalk = pd.read_csv(paths.species_class_crosswalk_file)
    primary = crosswalk[crosswalk[f"primary_species_{LUMP_LEVEL}"] == True]  # noqa: E712
    species_mapping = dict(zip(primary["species_code"], primary[f"species_code_{LUMP_LEVEL}"]))

    trees_list = []
    for name in dataset_names:
        trees = gpd.read_file(
            paths.matched_trees_folder / name / f"{name}_matched-trees.gpkg",
            columns=["unique_ID", "species_code", "live_dead_prediction"],
            ignore_geometry=True,
        )
        trees["dataset"] = name
        trees_list.append(trees)
    trees = pd.concat(trees_list, ignore_index=True)

    trees["species"] = trees["species_code"].map(species_mapping)
    trees["tree_id"] = trees["unique_ID"].astype(str)
    trees = trees[(trees["live_dead_prediction"] == "Live") & trees["species"].notna()]
    return trees[["dataset", "tree_id", "species"]]


# Report

def summarize(chips, group_col, groups, input_size):
    """
    Return one row per group with its number of trees and chips, long-edge percentiles, and the
    percentage of chips that resizing to input_size would downsample and upsample.
    """
    rows = {}
    for group in groups:
        group_chips = chips[chips[group_col] == group]
        long_edges = group_chips["long_edge"].to_numpy()
        if len(long_edges) == 0:
            print(f"WARNING: no chips for {group}")
            continue
        row = {
            "trees": len(group_chips[["dataset", "tree_id"]].drop_duplicates()),
            "chips": len(long_edges),
        }
        for label, percentile in PERCENTILES.items():
            row[label] = round(float(np.percentile(long_edges, percentile)))
        row["downsampled_%"] = round(100 * float((long_edges > input_size).mean()), 1)
        row["upsampled_%"] = round(100 * float((long_edges < input_size).mean()), 1)
        rows[group] = row
    return pd.DataFrame.from_dict(rows, orient="index")


def report(chips):
    # Perecentile computation happens here
    train_chips = chips[chips["split"] == "train"]
    if len(train_chips) == 0:
        raise ValueError("No training chips found")
    train_percentile = float(np.percentile(train_chips["long_edge"], INPUT_SIZE_PERCENTILE))
    input_size = int(np.ceil(train_percentile / INPUT_SIZE_MULTIPLE) * INPUT_SIZE_MULTIPLE)

    print("\nLong edge of the chips (pixels), by split:")
    print(summarize(chips, "split", SPLITS, input_size).to_string())

    species = train_chips["species"].value_counts().index
    print("\nLong edge of the chips (pixels), by species, training split only:")
    print(summarize(train_chips, "species", species, input_size).to_string())

    print(f"\nTraining p{INPUT_SIZE_PERCENTILE} long edge: {train_percentile:.1f} pixels")
    print(
        f"RECOMMENDED INPUT SIZE: {input_size} (p{INPUT_SIZE_PERCENTILE} rounded up to a multiple of "
        f"{INPUT_SIZE_MULTIPLE})"
    )
    print(
        f"downsampled_% and upsampled_% are the chips with a long edge above and below {input_size}. "
        "Any remainder is exactly that size."
    )


if __name__ == "__main__":
    datasets = read_datasets()
    print(f"Datasets: {datasets['split'].value_counts().to_dict()}")
    trees = read_trees(datasets["dataset"])
    report(read_chip_sizes(datasets, trees))
