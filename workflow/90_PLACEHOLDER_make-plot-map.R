# Purpose: Make a map figure of the study area with the locations of the plots used for training,
# validation and testing.
#   - Train and val plots: from the train/val split written by 12_create-train-val-split.py
#   - Test plots: the withheld plots with data, from the eval DATASETS_FILE written by
#     14_make-train-eval-datasets-files.py
#
# Paths come from path_config.py through `python -m path_config`, so the repo must be installed
# (`pip install -e .`) in the Python environment this script calls. That is `python` on the PATH,
# or the one named by the PYTHON environment variable.

library(rnaturalearth)
library(ggspatial)
library(patchwork)
library(ceramic)
library(tidyterra)
library(tidyverse)
library(sf)

get_path = function(name) {
  python = Sys.getenv("PYTHON", "python")
  path = system2(python, c("-m", "path_config", name), stdout = TRUE)
  if (!is.null(attr(path, "status"))) {
    stop("Could not get the path '", name, "' from path_config with ", python)
  }
  path
}

TRAIN_VAL_SPLIT_FILEPATH = get_path("train_val_split_file")
EVAL_DATASETS_FILEPATH = get_path("eval_datasets_file")
YUBA_AREA_FILEPATH = get_path("north_yuba_area_file")
PLOTS_METADATA_FILEPATH = get_path("ground_reference_plots_file")
MAP_FIGURE_FILEPATH = get_path("plot_map_figure_file")

# Inset map extent (regional context), degrees WGS84 -- tweak these to adjust the inset view
INSET_XMIN = -121.3
INSET_XMAX = -119.8
INSET_YMIN = 38.5
INSET_YMAX = 40


# Train and val plots. Read every column as text so plot IDs keep their zero padding. Datasets that
# 12 could not assign to a split (blank split) are left out, as 14 leaves them out of training.
train_val_split = read_csv(TRAIN_VAL_SPLIT_FILEPATH, col_types = cols(.default = col_character()))
train_val_plots = train_val_split |>
  filter(split %in% c("train", "val")) |>
  transmute(plot_id, type = split)

# Test plots. Each line of the eval DATASETS_FILE is "{hn}_{lo}, {plot}".
eval_lines = read_lines(EVAL_DATASETS_FILEPATH)
eval_lines = eval_lines[str_trim(eval_lines) != ""]
test_plots = tibble(plot_id = str_trim(str_remove(eval_lines, "^.*,")), type = "test")

# One row per plot (a plot with several datasets appears once). 14 checks that no plot is in both
# the split and the test set.
datasets = bind_rows(train_val_plots, test_plots) |>
  distinct(plot_id, type)


plots_metadata = st_read(PLOTS_METADATA_FILEPATH)

# Bind type onto the plots, keeping only plots in the train, val or test set
plots_metadata = plots_metadata |>
  inner_join(datasets, by = "plot_id")


# Get centroids
plots_centroids = st_centroid(plots_metadata)



# Get state/province boundaries (US states + Canadian provinces)
us_states = ne_states(country = "united states of america", returnclass = c("sf"))
ca_provinces = ne_states(country = "canada", returnclass = c("sf"))
states = bind_rows(us_states, ca_provinces)

# Get Yuba area polygon
yuba_area = st_read(YUBA_AREA_FILEPATH) |> st_transform(4326)

# Transform plot centroids to WGS84 for plotting
plots_centroids_wgs84 = st_transform(plots_centroids, 4326)

# Get bbox of plot centroids with buffer
footprints_bbox = st_bbox(plots_centroids_wgs84)
bbox_buffer = 1 # degrees (~100 km)

# Create a bbox polygon for the main map extent to show in the inset
main_extent_bbox = st_bbox(c(
  xmin = as.numeric(footprints_bbox["xmin"]) - bbox_buffer,
  ymin = as.numeric(footprints_bbox["ymin"]) - bbox_buffer,
  xmax = as.numeric(footprints_bbox["xmax"]) + bbox_buffer,
  ymax = as.numeric(footprints_bbox["ymax"]) + bbox_buffer
), crs = st_crs(4326)) |> 
  st_as_sfc()

# Create a bbox polygon for the inset map extent
inset_extent_bbox = st_bbox(c(
  xmin = INSET_XMIN,
  ymin = INSET_YMIN,
  xmax = INSET_XMAX,
  ymax = INSET_YMAX
), crs = st_crs(4326)) |>
  st_as_sfc()

# Prepare data for basemaps (transform to Web Mercator EPSG:3857)
plots_centroids_3857 = st_transform(plots_centroids_wgs84, 3857) |>
  mutate(type = factor(type, levels = c("train", "val", "test"),
                       labels = c("Train", "Validate", "Test")))
main_extent_3857 = st_transform(main_extent_bbox, 3857)
inset_extent_3857 = st_transform(inset_extent_bbox, 3857)

# Get basemap for main map
basemap_ca = ceramic::cc_location(loc = main_extent_3857, type = "mapbox.satellite")

# Get basemap for inset map
basemap_inset = ceramic::cc_location(loc = inset_extent_3857, type = "mapbox.satellite")

# Get basemap for main map
main_map_extent = st_as_sf(main_extent_bbox)
main_map_extent_3857 = st_transform(main_map_extent, 3857)
basemap_main = ceramic::cc_elevation(loc = main_map_extent_3857)

# Transform states for plotting
states_3857 = st_transform(states, 3857)

# Shared color scale for both panels: plot types (3 stops along the viridis scale) plus the two
# extent polygons, so a single legend covers everything
type_colors = viridisLite::viridis(3, begin = 0.0, end = 0.8)
# Navy: between the pure blue formerly used for the bbox in (a) and the near-black panel border
# of (b); used for both so they read as the same area
inset_color = "#0000B3"
yuba_color = "#CC0000"
legend_colors = c(
  "Train" = type_colors[1],
  "Validate" = type_colors[2],
  "Test" = type_colors[3],
  "Detail area" = inset_color,
  "North Yuba area" = yuba_color
)

shared_color_scale = scale_color_manual(
  name = NULL,
  values = legend_colors,
  limits = names(legend_colors),
  guide = guide_legend(
    override.aes = list(
      shape = c(1, 1, 1, NA, NA),
      size = c(2, 2, 2, NA, NA),
      stroke = c(1, 1, 1, NA, NA),
      linetype = c("blank", "blank", "blank", "solid", "solid"),
      linewidth = c(NA, NA, NA, 0.8, 0.8),
      fill = NA,
      alpha = 1
    )
  )
)

# Inset map: regional context
ca_inset = ggplot() +
  geom_spatraster_rgb(data = basemap_inset, alpha = 0.4, maxcell = Inf) +
  geom_sf(data = yuba_area, aes(color = "North Yuba area"), fill = NA, linewidth = 0.8) +
  geom_sf(data = states_3857, fill = NA, linewidth = 0.4, color = "black") +
  # Invisible layer (alpha = 0; restored to visible in the legend by override.aes) so this
  # panel's legend gets a key for the inset-area box that is drawn in panel (a)
  geom_sf(data = inset_extent_3857, aes(color = "Detail area"), fill = NA,
          linewidth = 0.8, alpha = 0) +
  # geom_sf(data = plots_centroids_3857, color = "white", shape = 1, size = 1, stroke = 1.5) +
  geom_sf(data = plots_centroids_3857, aes(color = type), shape = 19, size = 1, stroke = 0.7) +
  shared_color_scale +
  coord_sf(crs = 4326, expand = FALSE,
           xlim = c(INSET_XMIN, INSET_XMAX),
           ylim = c(INSET_YMIN, INSET_YMAX)) +
  scale_x_continuous(breaks = scales::breaks_width(0.5)) +
  theme_bw(11) +
  theme(panel.grid = element_blank(),
        axis.title = element_blank(),
        # Match the panel outline to the bbox showing this panel's extent in panel (a); 2x the
        # bbox linewidth because the half of the border outside the panel edge is clipped
        panel.border = element_rect(color = inset_color, fill = NA, linewidth = 1.6),
        plot.title = element_text(margin = margin(t = 0))) +
  labs(title = "(b)")

# Main map of plot centroids with basemap
plots_centroids_map = ggplot() +
  geom_spatraster_rgb(data = basemap_ca, alpha = 0.4, maxcell = Inf) +
  scale_fill_viridis_c(name = "Elev. (m)", breaks = seq(0, 3500, 500)) +
  geom_sf(data = inset_extent_3857, aes(color = "Detail area"), fill = NA, linewidth = 0.8) +
  geom_sf(data = states_3857, fill = NA, linewidth = 0.4, color = "black") +
  # geom_sf(data = plots_centroids_3857, color = "white", shape = 1, size = 1, stroke = 1.5) +
  geom_sf(data = plots_centroids_3857, aes(color = type), shape = 19, size = 1, stroke = 0.7) +
  shared_color_scale +
  coord_sf(crs = 4326, expand = FALSE,
           xlim = c(footprints_bbox["xmin"] - bbox_buffer, footprints_bbox["xmax"] + bbox_buffer),
           ylim = c(footprints_bbox["ymin"] - bbox_buffer, footprints_bbox["ymax"] + bbox_buffer)) +
#   scale_y_continuous(breaks = seq(39.35, 39.85, 0.1)) +
  scale_x_continuous(breaks = scales::breaks_width(4)) +
  theme_bw(11) +
#   annotation_scale(pad_x = unit(0.6, "cm"),
#                    pad_y = unit(0.6, "cm"), 
#                    location = "tr", 
#                    text_cex = 1, 
#                    bar_cols = c("black", "black"),
#                    height = unit(0.01, "cm")) +
  theme(panel.grid = element_blank(),
        plot.title = element_text(margin = margin(t = 0)),
        # Suppress this panel's legend; the shared legend is built in panel (b) and
        # collected by patchwork for the whole figure
        legend.position = "none") +
  labs(title = "(a)")

combined_map = plots_centroids_map + ca_inset +
  plot_layout(widths = c(1, 2), guides = "collect")

dir.create(dirname(MAP_FIGURE_FILEPATH), recursive = TRUE, showWarnings = FALSE)
png(MAP_FIGURE_FILEPATH,
    res = 500, width = 3000, height = 1800)
print(combined_map)
dev.off()

