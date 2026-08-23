# Stage 6 Turn 2: WaterBody Terrain Generation

## Core Principle

Design natural water systems based on terrain hydrology analysis. Water follows physics — it flows downhill, accumulates in depressions, and forms drainage networks. Do NOT pre-accommodate landmarks or flatten anything for buildings. Determine water placement from the terrain's primordial natural form.

This turn does NOT modify terrain geometry. It analyzes the existing terrain to identify where water naturally exists, then outputs a water topology data structure and visualization for downstream consumption.

---

## Input Artifacts

- `{{ARTIFACT_DIR}}/terrain/terrain_config.json` — Turn 1 terrain configuration
- `{{ARTIFACT_DIR}}/terrain/terrain_baked.npy` — Pre-computed heightmap (float32, shape from metadata)
- `{{ARTIFACT_DIR}}/terrain/metadata.json` — Resolution, world_size, biome_names, height_range
- `{{ARTIFACT_DIR}}/outdoor_scene_graph.json` — World span, nodes (landmarks with terrain_types), edges
- `{{ARTIFACT_DIR}}/regions.md` — Geographic descriptions of each region

---

## Procedure

### Step 1: Load Heightmap

Use the pre-baked heightmap from Turn 1 (avoids expensive SDF re-query):

```python
import numpy as np
import json
from pathlib import Path

ARTIFACT_DIR = Path("{{ARTIFACT_DIR}}")
TERRAIN_DIR = ARTIFACT_DIR / "terrain"

# Load metadata
meta = json.load(open(TERRAIN_DIR / "metadata.json"))
resolution = meta["resolution"]  # [width, height] in pixels
world_size = meta["world_size_m"]  # [width_m, height_m]
cell_size = meta["cell_size_m"]

# Load heightmap
heightmap = np.load(TERRAIN_DIR / "terrain_baked.npy")  # shape: (H, W), float32
# heightmap[row, col] = elevation in meters; NaN where no surface
print(f"Heightmap: {heightmap.shape}, range [{np.nanmin(heightmap):.1f}, {np.nanmax(heightmap):.1f}] m")
```

If `terrain_baked.npy` does not exist, fall back to querying the SDF pipeline:

```python
import sys, os
sys.path.insert(0, '{{TERRAIN_PIPE_ROOT}}')
os.chdir('{{TERRAIN_PIPE_ROOT}}')
os.environ['OPENCV_IO_ENABLE_OPENEXR'] = '1'

from infinigen.terrain.agent_terrain_config import AgentTerrainConfig
from infinigen.terrain.agent_scene import agent_scene
from infinigen.terrain.agent_query import query_heightmap_simple

config = AgentTerrainConfig(json.load(open(TERRAIN_DIR / "terrain_config.json")))
elements, subtract_elements, _, _ = agent_scene(config, ...)
bounds = tuple(config.populated_bounds[:4])  # x_min, x_max, y_min, y_max
z_range = (config.populated_bounds[4], config.populated_bounds[5])

heightmap = query_heightmap_simple(
    union_elements=list(elements.values()),
    subtract_elements=subtract_elements,
    bounds=bounds,
    xy_resolution=256,
    z_range=z_range,
    z_samples=512,
)
```

---

### Step 2: Compute Hydrology Derivatives

Call the terrain hydrology API (pre-implemented, tested algorithms):

```python
import sys, os
sys.path.insert(0, '{{TERRAIN_PIPE_ROOT}}')
os.chdir('{{TERRAIN_PIPE_ROOT}}')

from infinigen.terrain.agent_hydrology import compute_hydrology

result = compute_hydrology(
    heightmap,
    cell_size=cell_size,
    min_depression_depth=0.5,
    min_depression_area_m2=100.0,
)

filled_heightmap = result.filled
flow_direction = result.flow_direction
flow_accumulation = result.flow_accumulation
watershed_basins = result.watershed_basins
depression_list = result.depressions  # list[Depression] with .id, .area_m2, .max_depth_m, .volume_m3, .centroid_pixel, .spill_level_m
ridge_lines = result.ridge_lines

print(f"Filled heightmap range: [{filled_heightmap.min():.1f}, {filled_heightmap.max():.1f}]")
print(f"Depressions found: {len(depression_list)}")
print(f"Max flow accumulation: {flow_accumulation.max():.0f}")
print(f"Watershed basins: {watershed_basins.max()}")
```

Save intermediate outputs for downstream use and debugging:
```python
np.save(TERRAIN_DIR / "filled_heightmap.npy", filled_heightmap)
np.save(TERRAIN_DIR / "flow_direction.npy", flow_direction)
np.save(TERRAIN_DIR / "flow_accumulation.npy", flow_accumulation)
np.save(TERRAIN_DIR / "watershed_basins.npy", watershed_basins)

import json
dep_dicts = [{"id": d.id, "area_m2": d.area_m2, "max_depth_m": d.max_depth_m,
              "volume_m3": d.volume_m3, "centroid_pixel": list(d.centroid_pixel),
              "spill_level_m": d.spill_level_m} for d in depression_list]
json.dump(dep_dicts, open(TERRAIN_DIR / "depression_list.json", "w"), indent=2)
```

---

### Step 3: Water Density Decision

Determine how much water the scene should have based on biome and narrative context.

#### Biome Water Density Reference Table

| Biome / World Type | water_coverage | river_threshold | lake_area_threshold_m2 | stream_density_per_km2 | has_ocean | liquid |
|---|---|---|---|---|---|---|
| Coastal/Maritime | 0.15–0.35 | top 5% accum | 2000 | 3–6 | likely | water |
| Temperate Forest | 0.05–0.15 | top 3% accum | 5000 | 2–4 | no | water |
| Alpine/Mountain | 0.03–0.08 | top 2% accum | 3000 | 1–3 | no | water |
| Swamp/Marsh | 0.25–0.50 | top 8% accum | 1000 | 5–10 | no | water |
| Volcanic | 0.02–0.10 | top 2% accum | 3000 | 0–2 | no | lava |
| Desert/Arid | 0.00–0.03 | top 1% accum | 10000 | 0–1 | no | water |
| Lovecraftian Coastal | 0.20–0.40 | top 5% accum | 2000 | 2–4 | yes | water |
| Japanese Mountain | 0.05–0.12 | top 3% accum | 4000 | 3–5 | possible | water |
| Dark Medieval Coastal | 0.15–0.30 | top 4% accum | 3000 | 2–4 | yes | water |

#### Decision Process

1. Read `outdoor_scene_graph.json` — check node `terrain_type` fields for water references (coastal, water, underwater, marsh, etc.)
2. Read `regions.md` — look for mentions of rivers, lakes, ocean, flooding, tides
3. Read `metadata.json` — check `biome_names` for water-associated biomes
4. Cross-reference with the table above to set:
   - `target_water_coverage`: float (fraction of total area)
   - `flow_accumulation_threshold`: percentile of flow accumulation for river classification
   - `lake_area_threshold_m2`: minimum depression area to count as a lake
   - `stream_density_target`: streams per km²
   - `has_ocean`: bool (if true, determine sea_level)
   - `dominant_liquid`: "water" or "lava"

---

### Step 4: Water Topology Planning

Execute in this strict order: Sea → Lakes → Rivers → Streams.

#### 4a. Sea Placement

If `has_ocean` is true:
1. Determine `sea_level` from scene context (often 0.0, check node elevations for coastal nodes)
2. Sea mask = all pixels where `heightmap < sea_level`
3. Verify sea area is reasonable (5%–50% of map depending on biome)
4. Record: `{"level": sea_level, "liquid_type": dominant_liquid, "area_m2": ...}`

#### 4b. Lake Placement

1. Filter `depression_list` by `area_m2 >= lake_area_threshold_m2`
2. Exclude depressions that are already below sea level (those are part of the sea)
3. For each qualifying depression:
   - `water_level` = `spill_level` (the level at which it overflows)
   - `liquid_type` = determined by local biome (check if near volcanic features → lava)
   - Lake mask = all pixels in the depression where `heightmap < water_level`
4. Sort by area (largest first), select top N lakes based on scene needs
5. Record each lake with id, center, level, area, liquid_type

#### 4c. River Routing

1. Compute river threshold: `river_accum_min = np.percentile(flow_accumulation, 100 - river_percentile)`
   where `river_percentile` comes from Step 3 (e.g., top 4% → percentile 96)
2. River mask = `flow_accumulation >= river_accum_min`
3. Trace river paths:
   - Find connected components in river mask
   - For each component, trace from highest point downstream following flow_direction
   - Stop at sea level, lake, or map boundary
4. **Monotone descent check**: for each river path, verify `heightmap[path[i+1]] <= heightmap[path[i]]`
   - If violated, skip that segment or reroute along filled_heightmap gradient
5. Determine river width: `width_m = base_width * log2(local_accumulation / river_accum_min + 1)`
   - Typical base_width = 3–8m depending on scene scale
6. Record each river with source, path (polyline in world coords), width, liquid_type

#### 4d. Stream Generation

1. Identify ridge pixels: watershed basin boundary pixels (where neighboring pixels have different basin IDs)
2. For each target stream:
   - Pick a random ridge pixel as source
   - Follow steepest descent (flow_direction) until hitting a river or lake
   - Record the path
3. Control count: `target_streams = stream_density_target * total_area_km2`
4. Distribute stream sources evenly across ridge lines (avoid clustering)
5. Stream width: typically 1–3m (fixed or slightly varying)
6. Record each stream with source, path, width, liquid_type

---

### Step 5: Validation & Density Check

Write a validation script that:

```python
# Compute actual water coverage
total_pixels = (~np.isnan(heightmap)).sum()
sea_pixels = (sea_mask).sum() if has_ocean else 0
lake_pixels = sum(lake_mask.sum() for lake_mask in lake_masks)
river_pixels = sum(estimate_river_area(r) for r in rivers)  # width * length / cell_size²
stream_pixels = sum(estimate_stream_area(s) for s in streams)

actual_coverage = (sea_pixels + lake_pixels + river_pixels + stream_pixels) / total_pixels

print(f"Target coverage: {target_water_coverage:.3f}")
print(f"Actual coverage: {actual_coverage:.3f}")
print(f"  Sea: {sea_pixels/total_pixels:.3f}")
print(f"  Lakes: {lake_pixels/total_pixels:.3f}")
print(f"  Rivers: {river_pixels/total_pixels:.3f}")
print(f"  Streams: {stream_pixels/total_pixels:.3f}")

# Check if within tolerance
tolerance = 0.5  # allow 50% deviation from target
if abs(actual_coverage - target_water_coverage) / max(target_water_coverage, 0.01) > tolerance:
    print("WARNING: Water coverage deviates significantly from target")
    print("Adjusting thresholds...")
    # If too little water: lower lake_area_threshold, lower river_percentile
    # If too much water: raise thresholds
```

Run the validation loop (max 3 iterations). Each iteration adjusts:
- `lake_area_threshold_m2` (lower = more lakes)
- `flow_accumulation_threshold` percentile (lower = more rivers)
- `stream_density_target` (higher = more streams)

---

### Step 6: Output

#### 6a. Water Topology JSON

Save `{{ARTIFACT_DIR}}/terrain/water_topology.json`:

```json
{
  "sea": {
    "level_m": 0.0,
    "liquid_type": "water",
    "area_m2": 125000.0
  },
  "lakes": [
    {
      "id": 0,
      "name": "auto_lake_0",
      "centroid_world": [x, y],
      "water_level_m": 45.2,
      "area_m2": 8500.0,
      "max_depth_m": 12.3,
      "liquid_type": "water"
    }
  ],
  "rivers": [
    {
      "id": 0,
      "name": "auto_river_0",
      "source_world": [x, y],
      "path_world": [[x,y], ...],
      "avg_width_m": 8.0,
      "length_m": 450.0,
      "liquid_type": "water"
    }
  ],
  "streams": [
    {
      "id": 0,
      "source_world": [x, y],
      "path_world": [[x,y], ...],
      "width_m": 2.0,
      "length_m": 180.0,
      "liquid_type": "water"
    }
  ],
  "density_stats": {
    "target_water_coverage": 0.18,
    "actual_water_coverage": 0.16,
    "sea_fraction": 0.08,
    "lake_fraction": 0.04,
    "river_fraction": 0.03,
    "stream_fraction": 0.01,
    "lake_count": 3,
    "river_count": 2,
    "stream_count": 12
  },
  "_metadata": {
    "pipeline_version": "stage6_turn2",
    "heightmap_source": "terrain_baked.npy",
    "resolution_pixels": [512, 366],
    "cell_size_m": 3.28
  }
}
```

#### 6b. Water Mask Raster

Save `{{ARTIFACT_DIR}}/terrain/water_mask.npy` (uint8, same shape as heightmap):
- 0 = no water
- 1 = sea
- 2 = lake
- 3 = river
- 4 = stream

#### 6c. Visualization

Generate `{{ARTIFACT_DIR}}/terrain/water_system_visualization.png`:

```python
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors

fig, ax = plt.subplots(1, 1, figsize=(14, 10))

# Terrain background (hillshade or elevation colormap)
from matplotlib.colors import LightSource
ls = LightSource(azdeg=315, altdeg=45)
hillshade = ls.hillshade(heightmap, vert_exag=2, dx=cell_size, dy=cell_size)
ax.imshow(hillshade, cmap='gray', alpha=0.7)

# Overlay elevation color
terrain_rgba = plt.cm.terrain(plt.Normalize(vmin=np.nanmin(heightmap), vmax=np.nanmax(heightmap))(heightmap))
ax.imshow(terrain_rgba, alpha=0.4)

# Water overlays
colors = {1: '#001133', 2: '#0044aa', 3: '#00aaff', 4: '#88ddff'}
for val, color in colors.items():
    mask = (water_mask == val)
    overlay = np.zeros((*heightmap.shape, 4))
    r, g, b = mcolors.to_rgb(color)
    overlay[mask] = [r, g, b, 0.7]
    ax.imshow(overlay)

# Ridge lines (thin red)
ridge_mask = compute_ridge_mask(watershed_basins)
ridge_overlay = np.zeros((*heightmap.shape, 4))
ridge_overlay[ridge_mask] = [1, 0, 0, 0.3]
ax.imshow(ridge_overlay)

# Labels
ax.set_title(f"Water System — {len(lakes)} lakes, {len(rivers)} rivers, {len(streams)} streams")
ax.set_xlabel(f"X (cell_size={cell_size:.1f}m)")
ax.set_ylabel(f"Y")

# Legend
from matplotlib.patches import Patch
legend_elements = [
    Patch(facecolor='#001133', label='Sea'),
    Patch(facecolor='#0044aa', label='Lake'),
    Patch(facecolor='#00aaff', label='River'),
    Patch(facecolor='#88ddff', label='Stream'),
    Patch(facecolor='red', alpha=0.3, label='Ridge Line'),
]
ax.legend(handles=legend_elements, loc='upper right')

plt.tight_layout()
plt.savefig(TERRAIN_DIR / "water_system_visualization.png", dpi=150)
print(f"Saved visualization to {TERRAIN_DIR / 'water_system_visualization.png'}")
```

---

## Coordinate Mapping Reminder

Heightmap pixel `[row, col]` maps to world coordinates:
- `world_x = col * cell_size + x_offset` (East-West)
- `world_y = row * cell_size + y_offset` (North-South, terrain pipe Y)

Where offsets come from the scene graph world span and landmark positions. Check `metadata.json` for the exact mapping used in Turn 1.

When outputting `path_world` in the topology JSON, convert pixel coordinates back to world meters.

---

## Special Cases

### Lava Rivers / Lava Lakes

If the scene involves volcanic terrain (check `terrain_type` = "volcanic", biome contains "volcanic", or regions.md mentions lava/magma):
- Set `liquid_type = "lava"` for water bodies in volcanic areas
- Lava lakes form in volcanic craters (check instruction.json for crater features)
- Lava rivers flow from volcanic vents downhill
- Lava has higher viscosity — rivers are wider but shorter

### Ocean/Coastal Scenes

If the scene is coastal:
- Sea level is typically 0.0m (check instruction.json `water_bodies` section)
- Coastal areas below sea level are submerged
- Rivers flow INTO the sea (downstream direction check)
- Tidal flats exist in the narrow band around sea level

### Underground Water

If nodes have `terrain_type = "underwater_ruins"` or similar:
- These represent submerged areas
- They should appear as deep ocean or lake areas in the topology
- Their depth = sea_level - terrain_elevation at that point

---

## Success Criteria

1. `terrain/water_topology.json` exists and is valid JSON with all required fields
2. `terrain/water_mask.npy` exists with correct shape and dtype (uint8)
3. `terrain/water_system_visualization.png` exists and shows intelligible water layout
4. Water coverage is within 50% of biome target (or justification provided)
5. All rivers flow monotonically downhill (no uphill segments)
6. No rivers/streams start below sea level
7. Lakes have positive depth and area above threshold
8. Hydrology derivative files saved (filled_heightmap, flow_direction, flow_accumulation, etc.)
