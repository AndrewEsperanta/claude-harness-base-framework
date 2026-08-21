# Stage 6 Turn 2: WaterBody Terrain Generation

## Core Principle

Add water features (riverbeds, lakebeds) to the **existing Turn 1 terrain**. The terrain from Turn 1 represents the primordial natural landform — this turn carves water channels and lake basins into it.

**Important constraints:**
- Do NOT pre-accommodate landmarks — terrain should remain natural/primordial
- Only use `AgentRiver` and `AgentLake` elements (terrain carving)
- Water surface meshes (`water_bodies` section) are added at the end once all carving is verified
- Must query current heightmap FIRST, then decide water feature placement based on actual terrain shape
- Each feature gets a unique `name` field (e.g. `"main_river"`, `"crater_lake"`) for traceability

**"Water" is broadly defined** — this turn handles ANY fluid-containing terrain depression:
- Rivers, streams, creeks (flowing water)
- Lakes, ponds, reservoirs (still water)
- Lava rivers, lava channels (flowing lava — same carving, different visual)
- Crater lakes, lava lakes (still lava/acid — same carving)
- Hot springs, geysers (small depressions)
- Underground rivers emerging at surface (partial riverbed)

All use the same `AgentRiver`/`AgentLake` subtract elements — the difference is visual (material/shader), not geometric.

---

## Input Artifacts

Read and understand the following before proceeding:

- `{{ARTIFACT_DIR}}/terrain/terrain_config.json` — Turn 1 output: voronoi cells, mountains, rocks (the base terrain)
- `{{ARTIFACT_DIR}}/outdoor_scene_graph.json` — world_span, node positions, edges with terrain descriptions
- `{{ARTIFACT_DIR}}/regions.md` — geographic descriptions including water bodies
- `{{ARTIFACT_DIR}}/story.md` — narrative context (which rivers/lakes exist and why)

Focus on the **scene graph edges** for water-related spatial relationships (e.g., "river flows between X and Y", "lake at the foot of Z") and **regions.md** for water body character.

---

## Coordinate Mapping Reminder

- Terrain pipe `x` = scene_graph `position.x` (East-West)
- Terrain pipe `y` = scene_graph `position.z` (North-South)
- Terrain pipe `z` (height) = scene_graph `position.y` (elevation)
- `world_span.width_m` → terrain x extent
- `world_span.height_m` → terrain y extent

---

## Procedure

### Step 0: Load Turn 1 Config & Query Current Heightmap

```python
import sys, os, json, numpy as np
sys.path.insert(0, '{{TERRAIN_PIPE_ROOT}}')
os.chdir('{{TERRAIN_PIPE_ROOT}}')
os.environ['OPENCV_IO_ENABLE_OPENEXR'] = '1'

from infinigen.terrain.agent_terrain_config import AgentTerrainConfig
from infinigen.terrain.agent_scene import agent_scene
from infinigen.terrain.agent_query import query_heightmap_simple

# Load Turn 1 config
with open('{{ARTIFACT_DIR}}/terrain/terrain_config.json', 'r') as f:
    config_dict = json.load(f)

config = AgentTerrainConfig(config_dict)
seed = config_dict.get("seed", 42)

# Build elements (no water features yet)
elements, subtract_elements, _, _ = agent_scene(
    config, seed=seed,
    on_the_fly_asset_folder='{{ARTIFACT_DIR}}/terrain/assets',
    reused_asset_folder='',
    device='cpu',
)

# Query full heightmap at moderate resolution
x_min, x_max = config_dict["populated_bounds"][0], config_dict["populated_bounds"][1]
y_min, y_max = config_dict["populated_bounds"][2], config_dict["populated_bounds"][3]
z_min, z_max = config_dict["populated_bounds"][4], config_dict["populated_bounds"][5]

heightmap = query_heightmap_simple(
    union_elements=list(elements.values()),
    subtract_elements=subtract_elements,
    bounds=(x_min, x_max, y_min, y_max),
    xy_resolution=64,
    z_range=(z_min, z_max),
    z_samples=256,
)

print(f"Terrain range: {np.nanmin(heightmap):.1f}m to {np.nanmax(heightmap):.1f}m")
print(f"Mean elevation: {np.nanmean(heightmap):.1f}m")
```

Record the heightmap statistics. You need these to place water features at correct elevations.

---

### Step 1: Plan Water Features

Based on the scene graph, regions.md, and the queried heightmap, determine which water features to add.

**Planning order: QUERY FIRST, DECIDE SECOND.** Do not propose parameters until you've queried the terrain height at the feature's intended location. The actual terrain shape from Turn 1 dictates where water can realistically flow.

**For each water body described in the scene:**
1. Identify its type (river, lake, lava river, lava lake, etc.)
2. Determine its approximate path/location from the scene graph
3. **Query the terrain height** at key positions along the intended path/center
4. Based on actual terrain elevations, decide parameters (width, depth, waypoints, radius)
5. Assign a unique `name` (e.g. `"sacred_river"`, `"volcanic_crater_lake"`)

**Water feature types and their element mapping:**
- River / Stream / Creek → `AgentRiver` (subtract element)
- Lake / Pond / Reservoir → `AgentLake` (subtract element)
- Lava river → `AgentRiver` with shallow depth + narrow width (carving only; lava surface is a visual effect)
- Lava lake / Crater lake → `AgentLake` with shallow depth (carving only)
- Waterfall → Two `AgentRiver` segments at different elevations with a gap (the fall itself is a visual element added later)
- Hot spring / Geyser → Small `AgentLake` (radius 5-15m, depth 2-5m)

**Key planning queries:**

```python
# Query elevation at specific points for water placement
def query_elevation_at(x, y):
    """Get terrain height at a single (x, y) point."""
    margin = 5.0
    hmap = query_heightmap_simple(
        union_elements=list(elements.values()),
        subtract_elements=subtract_elements,
        bounds=(x - margin, x + margin, y - margin, y + margin),
        xy_resolution=1,
        z_range=(z_min, z_max),
        z_samples=256,
    )
    val = hmap[0, 0]
    return float(val) if not np.isnan(val) else 0.0

# Query elevation along a path
def query_elevation_along_path(waypoints):
    """Get terrain height at each waypoint."""
    elevations = []
    for wp in waypoints:
        elevations.append(query_elevation_at(wp[0], wp[1]))
    return elevations
```

---

### Step 2: Add Water Features (Iteration Protocol)

For **each** water feature, follow this strict protocol:

#### Protocol: Think → Propose → Query → Verify → Adjust (max 2 loops)

**Loop iteration:**

1. **Think**: What should this water feature achieve? Where does it flow/sit? What elevation did the Step 1 query reveal at this location?

2. **Propose**: Choose specific parameters:
   - River: `name`, `waypoints`, `width`, `depth`, `elevation` (per-waypoint terrain Z from query), `noise_scale`, `noise_freq`, `max_segment_length`, `segment_overlap`, `grid_resolution`
   - Lake: `name`, `center`, `radius`, `depth`, `water_level` (terrain Z at center from query), `noise_scale`, `noise_freq`, `shore_noise_amplitude`, `grid_resolution`
   - Set `elevation`/`water_level` to `null` to let the system auto-query (recommended when you trust the terrain is correct at that point)

3. **Query**: Add the feature to the config and query heightmap in the feature's region:

```python
# For a river: add to features list
river_feature = {
    "type": "river",
    "name": "sacred_river",  # unique name for traceability
    "waypoints": [[x0, y0], [x1, y1], ...],
    "width": 15,
    "depth": 4,
    "elevation": [elev0, elev1, ...],  # queried terrain heights (or null for auto-query)
    "noise_scale": 0.3,
    "noise_freq": 0.02,
    "max_segment_length": 150.0,
    "segment_overlap": 15.0,
    "grid_resolution": 128,
    "smoothness": 0.5,
}
config_dict["features"].append(river_feature)

# Rebuild elements with the new feature
config = AgentTerrainConfig(config_dict)
elements, subtract_elements, _, _ = agent_scene(
    config, seed=seed,
    on_the_fly_asset_folder='{{ARTIFACT_DIR}}/terrain/assets',
    reused_asset_folder='',
    device='cpu',
)

# Query local region around the feature
local_bounds = (feat_x_min, feat_x_max, feat_y_min, feat_y_max)
local_hmap = query_heightmap_simple(
    union_elements=list(elements.values()),
    subtract_elements=subtract_elements,
    bounds=local_bounds,
    xy_resolution=32,
    z_range=(z_min, z_max),
    z_samples=256,
)
```

4. **Verify**: Check the result:
   - River channel should be lower than surrounding terrain by roughly `depth` meters
   - Lake basin center should be lower than the shore by roughly `depth` meters
   - No unexpected artifacts (river flowing uphill, lake perched above terrain)
   - Elevation at waypoints should match expected terrain slope (water flows downhill)
   - River elevation must decrease monotonically from source to mouth (enforce downhill flow)

5. **Adjust** (if needed, max 2 iterations):
   - If river is too shallow: increase `depth`
   - If river doesn't follow terrain slope: adjust `elevation` values to enforce monotonic decrease
   - If lake doesn't carve deep enough: increase `depth` or adjust `water_level`
   - If features intersect badly: adjust waypoints to avoid overlap
   - If the carve is invisible (elevation mismatch): re-query terrain at waypoints and use actual values

**Critical notes on elevation:**
- `elevation` for rivers is **auto-queried from terrain** if set to `null` — but you should still verify the result makes physical sense (water flows downhill)
- If you set `elevation` explicitly, it must match the terrain surface at each waypoint (otherwise the carve won't be visible or will float above/below terrain)
- `water_level` for lakes is **auto-queried from terrain** if set to `null` — the carve anchors to the terrain surface at the lake center
- For rivers on elevated terrain (e.g., `height_offset=200m`), the elevation values will be ~200m — this is correct, the carve is relative to that surface
- **Monotonic enforcement**: After querying terrain heights at river waypoints, if the values don't decrease monotonically from source to mouth, manually adjust them to enforce downhill flow (e.g. interpolate linearly between source and mouth elevation, or use `min(queried_elev, prev_waypoint_elev - small_drop)`)
- **Recommended approach**: Set `elevation: null` for the first iteration (auto-query), verify the result, and only set explicit values in the adjustment loop if the auto-queried values produce problems

---

### Step 3: Add Water Surface Meshes

After all terrain carving is verified, add the `water_bodies` section for transparent water surface rendering:

```python
# Build water_bodies from the verified river/lake features
water_bodies = {"rivers": [], "lakes": []}

for feat in config_dict["features"]:
    if feat["type"] == "river":
        water_bodies["rivers"].append({
            "name": feat.get("name", f"river_{len(water_bodies['rivers'])}"),
            "waypoints": feat["waypoints"],
            "width": feat["width"],
            "water_depth": 0.3,  # water surface sits 0.3m below terrain edge
            "noise_amplitude": 0.05,
            "noise_frequency": 0.02,
        })
    elif feat["type"] == "lake":
        # Query actual water_level if it was auto-computed
        center = feat["center"]
        wl = feat.get("water_level")
        if wl is None:
            wl = query_elevation_at(center[0], center[1])
        water_bodies["lakes"].append({
            "name": feat.get("name", f"lake_{len(water_bodies['lakes'])}"),
            "center": feat["center"],
            "water_level": wl,
            "radius": feat.get("radius", 50),
            "shore_noise_freq": feat.get("shore_noise_freq", 0.03),
            "shore_noise_amplitude": feat.get("shore_noise_amplitude", 0.15),
            "surface_noise_amplitude": 0.1,
            "surface_noise_frequency": 0.01,
        })

config_dict["water_bodies"] = water_bodies
```

---

### Step 4: Final Validation

After all features and water bodies are added, perform comprehensive checks:

```python
# Rebuild with everything
config = AgentTerrainConfig(config_dict)
elements, subtract_elements, _, _ = agent_scene(
    config, seed=seed,
    on_the_fly_asset_folder='{{ARTIFACT_DIR}}/terrain/assets',
    reused_asset_folder='',
    device='cpu',
)

# Full heightmap query
final_hmap = query_heightmap_simple(
    union_elements=list(elements.values()),
    subtract_elements=subtract_elements,
    bounds=(x_min, x_max, y_min, y_max),
    xy_resolution=64,
    z_range=(z_min, z_max),
    z_samples=256,
)
```

**Check conditions:**
- River channels are visible as depressions in the terrain
- River elevation decreases monotonically downstream (water flows downhill)
- Lakes are concave depressions at their centers
- No water features create impossible geometry (floating water, underground rivers)
- Water surface elements exist for all visible water bodies
- Terrain around water features remains intact (no unintended collateral damage)

If issues found, identify the problematic element and adjust (max 1 adjustment round).

---

### Step 5: Export

1. Write the final config to `{{ARTIFACT_DIR}}/terrain/terrain_config.json`:

```python
# Update metadata
config_dict["_metadata"]["pipeline_version"] = "stage6_turn2"
config_dict["_metadata"]["notes"] = "Water body terrain generation — riverbeds and lakebeds carved into base terrain"

with open('{{ARTIFACT_DIR}}/terrain/terrain_config.json', 'w') as f:
    json.dump(config_dict, f, indent=2)
```

2. Run the white-model export:

```bash
export LD_LIBRARY_PATH="$HOME/blender36/lib:/tmp/gcc-local/usr/lib/x86_64-linux-gnu:$LD_LIBRARY_PATH"
~/blender36/blender --background --python {{TERRAIN_PIPE_ROOT}}/export_white_model.py -- {{ARTIFACT_DIR}}/terrain/terrain_config.json {{ARTIFACT_DIR}}/terrain/terrain_white_model_v2.blend
```

3. Verify the export completed successfully (check for "=== DONE ===" in output)

---

### Step 6: Record Seeds

Update the `_metadata` section:

```json
{
  "_metadata": {
    "voronoi_seed": 42,
    "pipeline_version": "stage6_turn2",
    "world_span": {"width_m": ..., "height_m": ...},
    "populated_bounds": [...],
    "water_features": {
      "rivers": ["<name>: <n_waypoints> waypoints, width=<w>, depth=<d>"],
      "lakes": ["<name>: center=(<x>,<y>), radius=<r>, depth=<d>"]
    },
    "notes": "Water body terrain generation — riverbeds and lakebeds carved into base terrain"
  }
}
```

---

## Element Reference (Quick)

### AgentRiver (subtract)

Carves channel via pre-baked occupancy grid (128³ SDF volume per segment). Long rivers are split into segments automatically.

| Parameter | Type | Key Notes |
|-----------|------|-----------|
| `waypoints` | [[x,y], ...] | Min 2 points. River centerline. |
| `width` | float or [float, ...] | Per-waypoint. Widens downstream. |
| `depth` | float or [float, ...] | Per-waypoint. Deeper downstream. |
| `elevation` | float, [float,...], or null | Per-waypoint terrain Z. **null = auto-query** (recommended). |
| `noise_scale` | float (0.3) | Perlin noise amplitude on channel surface. |
| `noise_freq` | float (0.02) | Perlin noise frequency. |
| `max_segment_length` | float (150.0) | Max arc-length per grid segment (meters). |
| `segment_overlap` | float (15.0) | Overlap between adjacent segments (meters). |
| `grid_resolution` | int (128) | Voxel grid resolution N (N³ per segment). |

### AgentLake (subtract)

Carves basin via pre-baked occupancy grid (128³ SDF volume). Bowl shape with shore noise.

| Parameter | Type | Key Notes |
|-----------|------|-----------|
| `center` | [x, y] | Lake center in world coords. |
| `radius` | float or [rx, ry] | Elliptical if list. |
| `depth` | float (8) | Max depth at center. |
| `water_level` | float or null | Terrain Z at center. **null = auto-query** (recommended). |
| `noise_scale` | float (0.3) | Perlin noise amplitude on basin surface. |
| `noise_freq` | float (0.02) | Perlin noise frequency. |
| `shore_noise_amplitude` | float (0.15) | Shoreline irregularity (fraction of radius). |
| `grid_resolution` | int (128) | Voxel grid resolution N (N³). |

---

## Success Criteria

- `terrain/terrain_config.json` is valid JSON with `features` containing river/lake entries and `water_bodies` section
- `terrain/terrain_white_model_v2.blend` exists and is >1MB
- River channels are visible depressions that flow downhill
- Lake basins are concave depressions at correct elevations
- Water surface elements (transparent) align with the carved terrain
- No impossible geometry (water floating above terrain, rivers flowing uphill)
- All seeds and parameters are recorded in `_metadata`
