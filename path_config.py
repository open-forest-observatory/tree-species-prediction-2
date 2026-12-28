"""
Paths used by the scripts in this repo.

Import with `from path_config import paths`. To change a path, edit it here. The paths in the
project data tree are built from data_root_folder, so changing it moves them all.

For a path under argo_input_host_folder or argo_output_host_folder, to_pod_path() gives the same
path as the Argo pods see it.
"""

from dataclasses import dataclass
from pathlib import Path

# Root of this repo
REPO_ROOT = Path(__file__).resolve().parent

# Number of random 50% subsets of the training datasets that 14 writes, and that 30a and 40a
# stage as runs (subset-1, subset-2, ...)
N_TRAIN_SUBSETS = 5

# Number of noisy versions of the tree labels that 15 makes, and that 30a and 40a stage as runs
# (noisylabels-1, noisylabels-2, ...)
N_NOISY_LABELS_VERSIONS = 5


# ----- Paths -----


@dataclass
class Paths:
    # ===== Project data tree =====
    # All data lives under data_root_folder, in numbered folders that follow the flow of the work.
    # This path can be edited if working with a copy of the data.
    data_root_folder: Path = Path("/ofo-share/project-data/species-prediction-project_2")
    # Files maintained by hand or copied in from elsewhere
    inputs_provided_folder: Path = Path(data_root_folder, "0_inputs-provided")
    # Files written by scripts and read by later scripts
    data_prep_intermediate_folder: Path = Path(data_root_folder, "1_data-prep-intermediate")
    # Files written by scripts for the Argo workflows. Copied to an Argo run folder (below) before
    # each run.
    argo_inputs_generated_folder: Path = Path(data_root_folder, "2_argo-inputs-generated")
    # Holds only a README: the data prep workflow's outputs (chips and matched trees) are on S3, at
    # training_data_remote_folder
    argo_outputs_data_prep_folder: Path = Path(data_root_folder, "3_argo-outputs-data-prep")
    # Outputs of the evaluation workflow, copied from the Argo volume by
    # 40c_copy-eval-results.py. One subfolder per run, named like the Argo run folders below (e.g.
    # eval-full). The training workflow's outputs (model weights, config and logs) stay on S3, where
    # 40a_stage-evaluate-classification-model-inputs.py downloads the model from.
    eval_results_folder: Path = Path(data_root_folder, "4_argo-outputs-model-eval")
    # Tables and figures computed from the evaluation results
    eval_summaries_folder: Path = Path(data_root_folder, "5_eval-summaries")

    # ----- 0: Provided inputs -----
    ground_reference_folder: Path = Path(inputs_provided_folder, "ground-reference")
    # Also defines the test set: plots with withhold_from_training == True are withheld from
    # training and used for evaluation (read by 12 and 14)
    ground_reference_plots_file: Path = Path(
        ground_reference_folder, "ofo_ground-reference_plots.gpkg"
    )
    ground_reference_trees_file: Path = Path(
        ground_reference_folder, "ofo_ground-reference_trees.gpkg"
    )
    # Curated high-nadir/low-oblique drone mission pairs ("composites"). One polygon per mission,
    # two missions per composite. Copied from
    # ofo-public/drone/mission-composites_01/selected-composites-polygons.gpkg
    selected_composites_file: Path = Path(
        inputs_provided_folder, "selected-composites-polygons.gpkg"
    )
    # Boundary of the North Yuba study area
    north_yuba_area_file: Path = Path(inputs_provided_folder, "north-yuba-area.kml")
    # Species class crosswalk: one row per species_code used in the paper, with its l2 class
    # (species_code_l2) and l4 class (species_code_l4). Species not listed are dropped from the
    # split (12) and from training and evaluation (13). primary_species_l2 is True on every row; 12
    # and 13 read it to choose the species kept. Made by hand from the full l1-l4 crosswalk,
    # keeping the 8 l2 classes of the January 2026 models.
    species_class_crosswalk_file: Path = Path(
        inputs_provided_folder, "species-lumping-crosswalk.csv"
    )
    # Models used as Argo inputs. The species config is written by hand (its resize size comes from
    # 18_PLACEHOLDER_determine-75th-percentile-chip-size.py); the live/dead model comes from an earlier
    # project and is used as-is.
    # The files in this folder start out as PLACEHOLDER_<name>; remove the prefix when the real
    # file is in place.
    models_provided_folder: Path = Path(inputs_provided_folder, "models-and-model-configs")
    species_model_config_file: Path = Path(
        models_provided_folder, "species-model-config.py"
    )
    live_dead_model_config_file: Path = Path(
        models_provided_folder, "dead-live-model-config.py"
    )
    live_dead_model_weights_file: Path = Path(models_provided_folder, "dead-live-model.pth")

    # ----- 1: Data prep intermediate files -----
    # Output of 04_pair-drone-with-ground.py
    ground_plot_drone_mission_matches_file: Path = Path(
        data_prep_intermediate_folder, "ground-plot-drone-mission-matches_full.csv"
    )
    # Output of 05_subset-pairings-to-yuba.py: the matches above whose plots fall in the North
    # Yuba area
    yuba_ground_plot_drone_mission_matches_file: Path = Path(
        data_prep_intermediate_folder, "ground-plot-drone-mission-matches_yuba.csv"
    )
    # Local copy of the registration shift files of the paired missions, downloaded by
    # 06_make-multiview-data-prep-datasets-file.py
    registration_shifts_folder: Path = Path(
        data_prep_intermediate_folder, "registration-shifts"
    )
    # Output of 06_make-multiview-data-prep-datasets-file.py: one row per drone-plot pair with its
    # registration status
    pair_registration_status_file: Path = Path(
        data_prep_intermediate_folder, "pair-registration-status.csv"
    )
    # Local copy of the _matched-trees.gpkg files from training_data_remote_folder, downloaded
    # by 11_download-matched-trees.py
    matched_trees_folder: Path = Path(data_prep_intermediate_folder, "matched-trees")
    # Outputs of 12_create-train-val-split.py
    train_val_split_file: Path = Path(
        data_prep_intermediate_folder, "train-val-split_l2.csv"
    )
    train_val_split_gpkg_file: Path = Path(
        data_prep_intermediate_folder, "train-val-split-vis_l2.gpkg"
    )
    # Also written by 12_create-train-val-split.py, for inspection only: the tree count of each
    # species per plot (summed over the plot's datasets), and figures of the split
    species_distribution_matrix_file: Path = Path(
        data_prep_intermediate_folder, "species-distribution-matrix_weighted_l2.csv"
    )
    train_val_split_map_figure_file: Path = Path(
        data_prep_intermediate_folder, "train-val-split-map_l2.png"
    )
    train_val_split_species_figure_file: Path = Path(
        data_prep_intermediate_folder, "train-val-split-species_l2.png"
    )

    # ----- 2: Generated Argo inputs -----
    # Output of 06_make-multiview-data-prep-datasets-file.py: the DATASETS_FILE for the multiview data prep
    # workflow
    data_prep_datasets_file: Path = Path(
        argo_inputs_generated_folder, "data-prep-datasets.txt"
    )
    # Outputs of 13_make-class-remapping-files.py: the CLASS_REMAPPING_FILE for the training and
    # evaluation workflows, one per class level. Each maps the species_codes kept (those primary at
    # l2, the level 12 balances the split on) to their lumped class at that level; species left out
    # are dropped by those workflows. Both files keep the same species, so l2 and l4 models are
    # trained and evaluated on the same trees.
    class_remapping_l2_file: Path = Path(
        argo_inputs_generated_folder, "class-remapping_l2.json"
    )
    class_remapping_l4_file: Path = Path(
        argo_inputs_generated_folder, "class-remapping_l4.json"
    )
    # Outputs of 14_make-train-eval-datasets-files.py: the DATASETS_FILE for the training workflow
    # ("{hn}_{lo}_{plot},train|val" lines) and the evaluation workflow ("{hn}_{lo}, {plot}" lines),
    # for all datasets and for those in the North Yuba area only
    train_datasets_file: Path = Path(argo_inputs_generated_folder, "train-datasets_full.txt")
    train_datasets_yuba_file: Path = Path(
        argo_inputs_generated_folder, "train-datasets_yuba.txt"
    )
    eval_datasets_file: Path = Path(argo_inputs_generated_folder, "eval-datasets_full.txt")
    eval_datasets_yuba_file: Path = Path(
        argo_inputs_generated_folder, "eval-datasets_yuba.txt"
    )

    # Also from 14: random 50% subsets of the full training datasets, numbered from 1, for
    # sensitivity testing
    def train_datasets_subset_file(self, subset: int) -> Path:
        return Path(
            self.argo_inputs_generated_folder, f"train-datasets_subset-{subset}.txt"
        )

    # ----- 5: Summaries and figures -----
    # Output of 90_PLACEHOLDER_make-plot-map.R: map of the train, val and test plots
    plot_map_figure_file: Path = Path(eval_summaries_folder, "plots-centroids-map.png")

    # ===== S3 =====
    # Remote folder with one subfolder per {hn}_{lo}_{plot} dataset, written by the
    # multiview-training-data-prep workflow. Each has the dataset's chips and a
    # {dataset}_matched-trees.gpkg with field trees matched to drone crowns and a live/dead
    # prediction per tree.
    training_data_remote_folder: str = "js2s3:ofo-public/drone/training-data_01"

    # Output of 15_make-noisy-training-labels.py, next to each {dataset}_matched-trees.gpkg above:
    # copies of it with some species labels changed, numbered from 1. This is the end of the file
    # name, after {dataset}.
    def noisy_labels_file_suffix(self, version: int) -> str:
        return f"_matched-trees_noisylabels-{version}.gpkg"

    # OFO catalog folder of processed drone missions. The registration shift of each drone-plot
    # pair is at
    # {missions_remote_folder}/{hn}_{lo}/{photogrammetry_id}/ground-reference-shifts/{hn}_{lo}_{plot}_ground-reference-shift.csv
    missions_remote_folder: str = "js2s3:ofo-public/drone/mission-composites_01"
    # Photogrammetry run whose products the multiview data prep workflow uses. Passed to that
    # workflow as its PHOTOGRAMMETRY_ID parameter.
    photogrammetry_id: str = "photogrammetry_01"
    # Folder the training workflow uploads each trained model to, in a subfolder named by the run
    # (e.g. train-full). Passed to that workflow as MODEL_UPLOAD_DIR_S3.
    # TODO: PLACEHOLDER: choose the folder. 30a refuses to run while this contains "PLACEHOLDER".
    trained_models_remote_folder: str = "js2s3:PLACEHOLDER-bucket/PLACEHOLDER-folder"

    # ===== Argo run folders =====
    # The Argo pods can't read the project data folder, so each run's input files are copied into a
    # run folder under argo_input_host_folder before the run is submitted. Inside the pods, the same
    # folder is at argo_input_pod_folder, so workflow parameters must use that path (get it with
    # to_pod_path()).
    # The b steps (10b, 30b, 40b) are shell scripts that hardcode the run folders' location, so if
    # you change it here, change it there too.
    argo_input_host_folder: Path = Path("/ofo-share/argo-data/argo-input")
    argo_input_pod_folder: Path = Path("/data/argo-input")
    argo_project_input_folder: Path = Path(argo_input_host_folder, "species-prediction-2")
    # One folder per kind of run. Rerunning the same kind of run overwrites its files.
    argo_data_prep_run_folder: Path = Path(argo_project_input_folder, "data-prep")
    argo_train_full_run_folder: Path = Path(argo_project_input_folder, "train-full")
    argo_train_yuba_run_folder: Path = Path(argo_project_input_folder, "train-yuba")
    argo_eval_full_run_folder: Path = Path(argo_project_input_folder, "eval-full")
    argo_eval_yuba_run_folder: Path = Path(argo_project_input_folder, "eval-yuba")
    # l4 runs: the full datasets, with species lumped to l4 classes
    argo_train_full_l4_run_folder: Path = Path(argo_project_input_folder, "train-full-l4")
    argo_eval_full_l4_run_folder: Path = Path(argo_project_input_folder, "eval-full-l4")

    # Subset runs: models trained on the random 50% subsets, numbered from 1, each evaluated on
    # the full test set. Each subset has its own folders, so its model and results are kept apart.
    def argo_train_subset_run_folder(self, subset: int) -> Path:
        return Path(self.argo_project_input_folder, f"train-subset-{subset}")

    def argo_eval_subset_run_folder(self, subset: int) -> Path:
        return Path(self.argo_project_input_folder, f"eval-subset-{subset}")

    # Noisy-labels runs: models trained on the full datasets with each noisy version of the labels,
    # numbered from 1 as in the labels' file names, each evaluated on the full test set with the
    # original labels
    def argo_train_noisy_labels_run_folder(self, version: int) -> Path:
        return Path(self.argo_project_input_folder, f"train-noisylabels-{version}")

    def argo_eval_noisy_labels_run_folder(self, version: int) -> Path:
        return Path(self.argo_project_input_folder, f"eval-noisylabels-{version}")

    # The evaluation workflow writes its results to the Argo volume, under the RESULTS_FOLDER
    # parameter. Each eval run gets its own results folder here, inside which the workflow makes
    # one subfolder per workflow (named by Argo, e.g. evaluate-classification-model-abc12), so
    # reruns don't overwrite each other. Inside the pods, the same folder is at
    # argo_output_pod_folder.
    argo_output_host_folder: Path = Path("/ofo-share/argo-data/argo-output")
    argo_output_pod_folder: Path = Path("/data/argo-output")
    argo_project_output_folder: Path = Path(argo_output_host_folder, "species-prediction-2")
    argo_eval_full_results_folder: Path = Path(argo_project_output_folder, "eval-full")
    argo_eval_yuba_results_folder: Path = Path(argo_project_output_folder, "eval-yuba")
    argo_eval_full_l4_results_folder: Path = Path(argo_project_output_folder, "eval-full-l4")

    def argo_eval_subset_results_folder(self, subset: int) -> Path:
        return Path(self.argo_project_output_folder, f"eval-subset-{subset}")

    def argo_eval_noisy_labels_results_folder(self, version: int) -> Path:
        return Path(self.argo_project_output_folder, f"eval-noisylabels-{version}")


paths = Paths()


def to_pod_path(host_path: Path) -> Path:
    """Convert a path under argo_input_host_folder or argo_output_host_folder to the same path as
    the Argo pods see it."""
    host_path = Path(host_path)
    for host_root, pod_root in [
        (paths.argo_input_host_folder, paths.argo_input_pod_folder),
        (paths.argo_output_host_folder, paths.argo_output_pod_folder),
    ]:
        if host_path.is_relative_to(host_root):
            return Path(pod_root, host_path.relative_to(host_root))
    raise ValueError(
        f"{host_path} is not under argo_input_host_folder ({paths.argo_input_host_folder}) or "
        f"argo_output_host_folder ({paths.argo_output_host_folder}), so the Argo pods can't see it"
    )

