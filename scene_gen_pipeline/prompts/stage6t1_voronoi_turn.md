# Stage 6 Turn 1: Raw Terrain Voronoi Segmentation

## Context

Read the following artifacts from prior stages:
- `{{ARTIFACT_DIR}}/outdoor_scene_graph.json` — contains `world_span`, landmark nodes (positions, terrain_types, elevations), and spatial_relationship edges describing terrain between landmarks
- `{{ARTIFACT_DIR}}/regions.md` — prose descriptions of each region's geography, flora, terrain character

## Task

Create a hierarchical 3-layer Voronoi 2D terrain segmentation of the game world. Output:
- `{{ARTIFACT_DIR}}/terrain/voronoi_segmentation.json` — the full cell hierarchy with terrain type and elevation assignments
- `{{ARTIFACT_DIR}}/terrain/voronoi_layer1.png` — Layer 1 visualization (colored by terrain type, cell boundaries visible)
- `{{ARTIFACT_DIR}}/terrain/voronoi_layer2.png` — Layer 2 visualization
- `{{ARTIFACT_DIR}}/terrain/voronoi_layer3.png` — Layer 3 visualization
- `{{ARTIFACT_DIR}}/terrain/voronoi_combined.png` — Combined resolved view (color = resolved terrain type, brightness/contour = elevation)

Create the output directory first: `mkdir -p {{ARTIFACT_DIR}}/terrain`

### Step 0: Read and Understand Input Data

Read the scene graph JSON. Extract:
- `world_span` → `{"width_m": W, "height_m": H}` — this defines the terrain XZ plane from (0,0) to (W,H)
- All nodes: their `id`, `position` (x, y, z), `terrain_type`, `footprint`
- All edges with `type: "spatial_relationship"` — their `description` fields contain terrain character between landmarks

Read `regions.md` for additional geographic context (climate, geology, water features).

### Step 1: Generate Layer 1 — Coarse Cells (~600m)

1. Compute a jittered grid of Voronoi seed points:
   - Grid spacing = ~600m in both X and Z
   - Number of columns = ceil(W / 600), number of rows = ceil(H / 600)
   - For each grid position, add random jitter of ±150m in X and Z (keep within world bounds)
   - This gives roughly 5×5 = 25-30 cells for a 3500×3000m world

2. Compute the Voronoi tessellation using `scipy.spatial.Voronoi`

3. Clip each Voronoi cell polygon to the world bounds rectangle [0, W] × [0, H] using `shapely`

4. **Assign terrain types** — for each Layer 1 cell, determine its type from `{MultiMountains, Coast, Ground}`:
   - Find which landmark nodes are nearest to (or contained within) the cell
   - Use the scene graph's spatial_relationship edge descriptions to understand what terrain lies in each region:
     - Mentions of "coast", "harbor", "sea level", "tidal", "shore", "reef", "ocean", "beach" → `Coast`
     - Mentions of "mountain", "ridge", "peak", "cliff", "high elevation", "glacial hills" → `MultiMountains`
     - Mentions of "farmland", "marsh", "plains", "urban", "terrace", "fenland", "flat" → `Ground`
   - Cells near the world boundary facing open water should be `Coast`
   - Underwater areas (where node elevation is negative) should be `Coast`
   - Ensure geographic coherence: `Coast` cells should form connected coastal strips, `MultiMountains` should cluster, `Ground` fills the interior

5. **Assign base elevations** — for each Layer 1 cell, compute elevation using inverse-distance weighting (IDW) from landmark node positions:
   ```
   For cell center (cx, cz):
     For each landmark node with position (nx, ny, nz):
       distance = sqrt((cx - nx)² + (cz - nz)²)
       weight = 1 / (distance + epsilon)²
     base_elevation = sum(weight_i * node_y_i) / sum(weight_i)
   ```
   Use epsilon = 50.0 to avoid division by zero. This ensures cells near coastal nodes get near-sea-level elevations, cells near mountain nodes get higher elevations, etc.

6. Assign each cell an ID: `L1_00`, `L1_01`, ..., `L1_NN` (zero-padded two digits)

### Step 2: Generate Layer 2 — Medium Subcells (~200m)

For each Layer 1 cell:

1. Generate subcell seed points within the cell's polygon:
   - Compute the cell's bounding box
   - Create a jittered grid with spacing ~200m, jitter ±50m
   - Keep only seeds that fall inside the cell polygon
   - Aim for roughly 9 subcells per Layer 1 cell (a 600m cell fits ~3×3 at 200m)

2. Compute Voronoi tessellation of these seeds, clip to the parent cell polygon

3. **Assign terrain types** from `{Canyon, Canyons, Default}`:
   - Most subcells should be `Default` (the common case — inherit parent type)
   - Only assign `Canyon` or `Canyons` where the scene graph spatial_relationship descriptions explicitly mention canyon, gorge, ravine, gully, trench, or similar erosion features
   - A `Canyon` is a single major cut; `Canyons` is a network of smaller ones
   - If no canyon features are described for this region, ALL subcells in this Layer 1 cell should be `Default`

4. **Assign elevation offsets**:
   - `Default` → offset = 0
   - `Canyon` → negative offset (e.g., -20 to -50m, representing a gorge cut into the terrain)
   - `Canyons` → smaller negative offset (e.g., -10 to -30m)

5. Assign IDs: `L2_PP_SS` where PP = parent Layer 1 index, SS = subcell index within parent

### Step 3: Generate Layer 3 — Fine Subsubcells (~50m)

For each Layer 2 subcell:

1. Generate subsubcell seed points within the subcell polygon:
   - Jittered grid with spacing ~50m, jitter ±12m
   - Keep only seeds inside the subcell polygon
   - Roughly 16 subsubcells per subcell (a 200m subcell fits ~4×4 at 50m)

2. Compute Voronoi tessellation, clip to parent subcell polygon

3. **Assign terrain types** from `{Cliff, Mesa, Mountain, River, Volcano, Default}`:
   - Most subsubcells should be `Default`
   - Assign specific types only where justified by scene graph descriptions:
     - "cliff", "escarpment", "bluff", "steep face" → `Cliff`
     - "mesa", "flat-topped", "plateau" → `Mesa`
     - "peak", "summit", "ridge" (single feature) → `Mountain`
     - "river", "stream", "creek", "channel", "riverbed" → `River`
     - "volcano", "crater", "lava" → `Volcano`
   - Trace rivers as connected chains of `River` subsubcells following the described flow direction
   - Place `Cliff` subsubcells at terrain type transitions (e.g., where Coast meets MultiMountains)

4. **Assign elevation offsets**:
   - `Default` → 0
   - `Cliff` → 0 (the cliff is a terrain shape, not an elevation change at its base)
   - `Mesa` → +10 to +30m (elevated flat top)
   - `Mountain` → +20 to +60m (peak rises above surroundings)
   - `River` → -5 to -15m (riverbed depression)
   - `Volcano` → +30 to +80m (cone rises)

5. Assign IDs: `L3_PP_SS_FF` where PP = Layer 1 parent index, SS = Layer 2 parent index, FF = subsubcell index

### Step 4: Compute Combined Resolution

For each Layer 3 subsubcell, compute:
- **Resolved terrain type**: If own type ≠ Default → use own type. Else if parent Layer 2 type ≠ Default → use parent type. Else → use grandparent Layer 1 type.
- **Resolved elevation**: Layer 1 base_elevation + Layer 2 offset + Layer 3 offset

### Step 5: Generate Visualizations

Write a Python script that produces 4 PNG images using `matplotlib`:

**Color scheme for terrain types**:
- `MultiMountains` → brown (#8B4513)
- `Coast` → sandy yellow (#F4A460)
- `Ground` → green (#228B22)
- `Canyon` / `Canyons` → dark red (#8B0000)
- `Cliff` → grey (#696969)
- `Mesa` → orange (#CD853F)
- `Mountain` → dark brown (#654321)
- `River` → blue (#4169E1)
- `Volcano` → red (#DC143C)
- `Default` → inherit parent color

**voronoi_layer1.png**: Show Layer 1 cells filled with terrain type color. Draw cell boundaries in black. Label each cell with its ID and elevation. Mark landmark positions with star markers.

**voronoi_layer2.png**: Show all Layer 2 subcells filled with type color (Default subcells inherit Layer 1 parent color). Draw subcell boundaries in thin grey, Layer 1 boundaries in thick black.

**voronoi_layer3.png**: Show all Layer 3 subsubcells colored by type (Default inherits up). Thin boundaries. Layer 1 boundaries in thick black for reference.

**voronoi_combined.png**: Show resolved terrain type as fill color. Overlay elevation as contour lines (every 20m). Mark landmark positions. Add a colorbar for elevation. Title: "Combined Terrain Segmentation — {W}m × {H}m".

All images should be at least 1600×1200 pixels (use `dpi=150` with appropriate figsize).

### Step 6: Write Output JSON

Write `{{ARTIFACT_DIR}}/terrain/voronoi_segmentation.json` with this structure:

```json
{
  "world_bounds": {"width_m": <W>, "height_m": <H>},
  "layers": {
    "layer1": {
      "cell_size_target_m": 600,
      "num_cells": <N>,
      "cells": [
        {
          "id": "L1_00",
          "center": [<x>, <z>],
          "vertices": [[<x>,<z>], [<x>,<z>], ...],
          "terrain_type": "MultiMountains",
          "base_elevation_m": 80.0
        }
      ]
    },
    "layer2": {
      "cell_size_target_m": 200,
      "num_cells": <N>,
      "cells": [
        {
          "id": "L2_00_03",
          "parent_id": "L1_00",
          "center": [<x>, <z>],
          "vertices": [[<x>,<z>], ...],
          "terrain_type": "Default",
          "elevation_offset_m": 0.0
        }
      ]
    },
    "layer3": {
      "cell_size_target_m": 50,
      "num_cells": <N>,
      "cells": [
        {
          "id": "L3_00_03_07",
          "parent_id": "L2_00_03",
          "center": [<x>, <z>],
          "vertices": [[<x>,<z>], ...],
          "terrain_type": "Default",
          "elevation_offset_m": 0.0
        }
      ]
    }
  },
  "metadata": {
    "num_landmarks": <N>,
    "elevation_range": {"min_m": <min>, "max_m": <max>},
    "type_distribution": {
      "layer1": {"MultiMountains": <count>, "Coast": <count>, "Ground": <count>},
      "layer2": {"Canyon": <count>, "Canyons": <count>, "Default": <count>},
      "layer3": {"Cliff": <count>, "Mesa": <count>, "Mountain": <count>, "River": <count>, "Volcano": <count>, "Default": <count>}
    }
  }
}
```

### Step 7: Verify

Write and run `{{ARTIFACT_DIR}}/terrain/verify_voronoi.py`:

```python
import json
import sys
from pathlib import Path

ARTIFACT_DIR = Path("{{ARTIFACT_DIR}}")
seg_path = ARTIFACT_DIR / "terrain" / "voronoi_segmentation.json"

with open(seg_path) as f:
    data = json.load(f)

errors = []

# Check world bounds present
wb = data.get("world_bounds", {})
W = wb.get("width_m", 0)
H = wb.get("height_m", 0)
if W <= 0 or H <= 0:
    errors.append(f"Invalid world_bounds: {wb}")

# Check layers exist
layers = data.get("layers", {})
for layer_name in ("layer1", "layer2", "layer3"):
    if layer_name not in layers:
        errors.append(f"Missing layer: {layer_name}")

# Layer 1 checks
L1_TYPES = {"MultiMountains", "Coast", "Ground"}
l1 = layers.get("layer1", {})
l1_cells = l1.get("cells", [])
if len(l1_cells) < 10:
    errors.append(f"Layer 1 has too few cells: {len(l1_cells)} (expected ~25+)")
for cell in l1_cells:
    if cell["terrain_type"] not in L1_TYPES:
        errors.append(f"Layer 1 cell {cell['id']} has invalid type: {cell['terrain_type']}")
    if not cell.get("vertices") or len(cell["vertices"]) < 3:
        errors.append(f"Layer 1 cell {cell['id']} has invalid polygon (< 3 vertices)")
    elev = cell.get("base_elevation_m", 0)
    if elev < -200 or elev > 300:
        errors.append(f"Layer 1 cell {cell['id']} has extreme elevation: {elev}m")

# Layer 2 checks
L2_TYPES = {"Canyon", "Canyons", "Default"}
l2 = layers.get("layer2", {})
l2_cells = l2.get("cells", [])
l1_ids = {c["id"] for c in l1_cells}
for cell in l2_cells:
    if cell["terrain_type"] not in L2_TYPES:
        errors.append(f"Layer 2 cell {cell['id']} has invalid type: {cell['terrain_type']}")
    if cell.get("parent_id") not in l1_ids:
        errors.append(f"Layer 2 cell {cell['id']} has invalid parent_id: {cell.get('parent_id')}")

# Layer 3 checks
L3_TYPES = {"Cliff", "Mesa", "Mountain", "River", "Volcano", "Default"}
l3 = layers.get("layer3", {})
l3_cells = l3.get("cells", [])
l2_ids = {c["id"] for c in l2_cells}
for cell in l3_cells:
    if cell["terrain_type"] not in L3_TYPES:
        errors.append(f"Layer 3 cell {cell['id']} has invalid type: {cell['terrain_type']}")
    if cell.get("parent_id") not in l2_ids:
        errors.append(f"Layer 3 cell {cell['id']} has invalid parent_id: {cell.get('parent_id')}")

# Check elevation range reasonableness
meta = data.get("metadata", {})
elev_range = meta.get("elevation_range", {})
if elev_range:
    if elev_range.get("max_m", 0) - elev_range.get("min_m", 0) < 50:
        errors.append(f"Elevation range too flat: {elev_range}")

# Check PNG files exist
for png in ["voronoi_layer1.png", "voronoi_layer2.png", "voronoi_layer3.png", "voronoi_combined.png"]:
    if not (ARTIFACT_DIR / "terrain" / png).exists():
        errors.append(f"Missing visualization: {png}")

# Report
if errors:
    print(f"FAILED — {len(errors)} issues:")
    for e in errors:
        print(f"  - {e}")
    sys.exit(1)
else:
    print(f"PASSED — Layer 1: {len(l1_cells)} cells, Layer 2: {len(l2_cells)} subcells, Layer 3: {len(l3_cells)} subsubcells")
    print(f"  Elevation range: {elev_range.get('min_m', '?')}m to {elev_range.get('max_m', '?')}m")
    td = meta.get("type_distribution", {})
    print(f"  Layer 1 types: {td.get('layer1', {})}")
    print(f"  Layer 3 non-default: {sum(v for k,v in td.get('layer3', {}).items() if k != 'Default')} of {len(l3_cells)}")
    sys.exit(0)
```

Fix any issues and re-run up to {{MAX_FIX_LOOPS}} times.

## Output

- `{{ARTIFACT_DIR}}/terrain/voronoi_segmentation.json`
- `{{ARTIFACT_DIR}}/terrain/voronoi_layer1.png`
- `{{ARTIFACT_DIR}}/terrain/voronoi_layer2.png`
- `{{ARTIFACT_DIR}}/terrain/voronoi_layer3.png`
- `{{ARTIFACT_DIR}}/terrain/voronoi_combined.png`
