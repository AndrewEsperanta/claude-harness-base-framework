# Stage 6 Turn 1: Base Terrain Generation

## Input Artifacts

Read and understand the following prior-stage artifacts before proceeding:

- `{{ARTIFACT_DIR}}/outdoor_scene_graph.json` — contains world_span, node positions (landmarks with terrain types and elevations), edges (spatial relationships describing terrain transitions)
- `{{ARTIFACT_DIR}}/regions.md` — detailed geographic descriptions of each region (flora, terrain character, elevation)
- `{{ARTIFACT_DIR}}/story.md` — narrative context for understanding the world

Focus on the **outdoor_scene_graph.json** for spatial data and **regions.md** for terrain character.

---

## Coordinate Mapping Reminder

- Terrain pipe `x` = scene_graph `position.x` (East-West)
- Terrain pipe `y` = scene_graph `position.z` (North-South)
- Terrain pipe `z` (height) = scene_graph `position.y` (elevation)
- `world_span.width_m` → terrain x extent
- `world_span.height_m` → terrain y extent

---

## Procedure

### Step 0: Compile Agent Elements

First, ensure the Agent terrain element .so files are compiled:

```bash
ls {{TERRAIN_PIPE_ROOT}}/infinigen/terrain/lib/cpu/elements/agent_river.so && echo "Already compiled" || echo "Need compilation"
```

If compilation is needed, follow the compilation steps in the system prompt's "Compilation Prerequisite" section.

Verify that `agent_mountain.so`, `agent_river.so`, `agent_lake.so`, `agent_voronoi_rocks.so`, `agent_warped_rocks.so`, `agent_upsidedown_mountains.so`, `agent_water_river.so`, `agent_water_lake.so` all exist.

---

### Step 1: Determine Scene Parameters

1. Read `outdoor_scene_graph.json` and extract:
   - `world_span.width_m` and `world_span.height_m`
   - All node positions and terrain types
   - Spatial relationship edges for terrain transition descriptions

2. Compute terrain bounds:
   - `x_min = -(width_m / 2)`, `x_max = width_m / 2`
   - `y_min = -(height_m / 2)`, `y_max = height_m / 2`
   - `z_min` = lowest elevation - 50m margin
   - `z_max` = highest elevation + 50m margin

3. Choose and record a **seed** (use value `42` unless the scene demands otherwise)

4. Set tile_size = 200, compute `frequency = 1 / (200 * 0.67) ≈ 0.00746`

5. Write and run a Python script to enumerate Voronoi cells:

```python
import sys, os
sys.path.insert(0, '{{TERRAIN_PIPE_ROOT}}')
os.chdir('{{TERRAIN_PIPE_ROOT}}')

from infinigen.terrain.voronoi_assignment import enumerate_voronoi_cells

seed = 42
frequency = 1 / (200 * 0.67)
bounds = (x_min, x_max, y_min, y_max)

cells = enumerate_voronoi_cells(seed=seed, frequency=frequency, randomness=1.0, bounds=bounds)
for i, cell in enumerate(cells):
    print(f"cell_id={i}, world_pos=({cell.world_pos[0]:.1f}, {cell.world_pos[1]:.1f})")
```

Record the output — you will need each cell's `world_pos` to assign tile types.

---

### Step 2: Assign Voronoi Cells

For each enumerated cell, determine its tile type and parameters based on its position relative to the scene graph nodes and terrain descriptions.

**Assignment logic**:
- Determine which landmark/region each cell is nearest to or overlaps with
- Use the terrain_type and regions.md descriptions to select parameters
- Cells in sea/underwater areas → `Coast` with appropriate `direction_deg` and `sea_depth`
- All other cells → `MultiMountains` with params reflecting the terrain character
- Apply `height_offset` to match the elevation profile from the scene graph

**Key terrain-type mappings** (adjust based on actual scene content):
- Urban terraced hills → `MultiMountains(min_freq=0.0008, max_freq=0.002, height=50, coverage=0.4)`
- Dense forest hills → `MultiMountains(min_freq=0.0006, max_freq=0.002, height=80, coverage=0.6)`
- Flat marsh/wetland → `MultiMountains(min_freq=0.0003, max_freq=0.0008, height=12, coverage=0.3)`
- Dramatic cliffs → `MultiMountains(min_freq=0.002, max_freq=0.005, height=150, coverage=0.7)`
- Coastal (sea-facing) → `Coast(direction_deg=<toward_sea>, beach_size=75, sea_depth=<from_graph>)`

**Important**: 
- Coast tiles are ONLY for the actual coastline edge — the strip of cells where land meets sea
- `height_offset` should approximate the base elevation at that cell's position as indicated by the scene graph
- Don't try to create exact elevation matches — the Voronoi tile noise is procedural; `height_offset` provides the baseline

---

### Step 3: Query & Verify Base LandTile Heightmap

Build the initial config JSON with `voronoi_params` + `voronoi_cells` (no features yet):

```python
import sys, os, json, numpy as np
sys.path.insert(0, '{{TERRAIN_PIPE_ROOT}}')
os.chdir('{{TERRAIN_PIPE_ROOT}}')
os.environ['OPENCV_IO_ENABLE_OPENEXR'] = '1'

from infinigen.terrain.agent_terrain_config import AgentTerrainConfig
from infinigen.terrain.agent_scene import agent_scene
from infinigen.terrain.agent_query import query_heightmap_simple

config = AgentTerrainConfig(config_dict)
elements, subtract_elements, _, _ = agent_scene(
    config, seed=42,
    on_the_fly_asset_folder='{{ARTIFACT_DIR}}/terrain/assets',
    reused_asset_folder='',
    device='cpu',
)

heightmap = query_heightmap_simple(
    union_elements=list(elements.values()),
    subtract_elements=subtract_elements,
    bounds=(x_min, x_max, y_min, y_max),
    xy_resolution=32,
    z_range=(z_min, z_max),
    z_samples=256,
)

# Check elevation at landmark positions
# terrain_x = scene_x, terrain_y = scene_z
# heightmap[i,j] where i = (x - x_min)/(x_max-x_min)*(N-1), j = (y - y_min)/(y_max-y_min)*(N-1)
for node in nodes:
    tx = node['position']['x']
    ty = node['position']['z']  # scene z → terrain y
    expected_elev = node['position']['y']  # scene y → terrain height
    i = int((tx - x_min) / (x_max - x_min) * 31)
    j = int((ty - y_min) / (y_max - y_min) * 31)
    actual = heightmap[i, j]
    print(f"{node['id']}: expected ~{expected_elev}m, got {actual:.1f}m")
```

Review the output. The elevations should be in the right ballpark (within ~30-50m). If major discrepancies exist, adjust `height_offset` values for the affected cells and re-query.

---

### Step 4: Add Feature Elements

Add elements in **strict order**. For each element instance, follow the iteration protocol:
1. Think about what the element should achieve
2. Propose specific parameters
3. Query the heightmap in the element's region
4. Verify the result matches expectations
5. If not, adjust and re-query (max 2 adjustment loops per element)

**Order**:

#### 4a. Atmosphere (automatic — included by agent_scene)

No action needed; Atmosphere is always added.

#### 4b. Mountains (type: "mountain")

Add `AgentMountain` elements for prominent terrain features that the base Voronoi tiles don't capture well — dramatic cliffs, specific peaks, isolated mesas, volcanic formations, etc.

For each mountain:
- Choose `profile` based on description (cliff → "cliff", dramatic peak → "general_mountain", etc.)
- Set `center = [scene_x, scene_z]` in terrain coordinates
- Set `height`, `radius`, `steepness`, `elongation`, `orientation_deg` from the terrain description
- Query heightmap in a local bounds around the mountain to verify its shape

#### 4c. UpsidedownMountains (if applicable)

Only add if the scene describes floating formations, impossible geometry, or similar fantastical terrain. Use spatial mask to restrict placement.

#### 4d. Rocks (VoronoiRocks and WarpedRocks)

**Default inclusion** — these add ground-level diversity:
- `VoronoiRocks`: scattered boulders, use spatial mask to concentrate in rocky areas
- `WarpedRocks`: geological strata/ridges, use spatial mask to place in cliff/mountain zones

For each:
- Design the spatial `mask` (NxN grid) based on where rocks should appear
- Set `mask_bounds` to cover the relevant terrain area
- Adjust `mask_shift` for density (-0.3 = moderate, -0.5 = dense, 0.2 = sparse)

#### 4e. Rivers and Lakes

Add rivers/lakes described in the scene graph edges and regions:
- Rivers: trace waypoints from source to mouth using terrain coordinates `[scene_x, scene_z]`
- Width and depth should increase downstream
- `bank_slope`: 1-2 for gentle floodplain, 3+ for steep canyon
- Lakes: place at described locations with appropriate radius and depth

For each water feature:
- Query heightmap BEFORE adding (to see the terrain the water cuts through)
- Then add and query AFTER to see the carved result
- Verify the carve depth and shape are reasonable

---

### Step 5: Final Validation

After all elements are added:

1. Query the full heightmap at 64×64 resolution over the entire bounds
2. Check key conditions:
   - Inland areas above sea level (positive heights where expected)
   - Coast transitions smoothly from land to sea
   - Underwater areas at appropriate negative depths
   - River channels lower than surrounding terrain
   - No unexpected holes or spikes
3. If issues found, identify the problematic element and adjust (max 1 adjustment round)

---

### Step 6: Export

1. Write the final config to `{{ARTIFACT_DIR}}/terrain/terrain_config.json`
   - Include ALL parameters, seeds, and the `populated_bounds`
   
2. Run the white-model export:

```bash
export LD_LIBRARY_PATH="$HOME/blender36/lib:/tmp/gcc-local/usr/lib/x86_64-linux-gnu:$LD_LIBRARY_PATH"
~/blender36/blender --background --python {{TERRAIN_PIPE_ROOT}}/export_white_model.py -- {{ARTIFACT_DIR}}/terrain/terrain_config.json {{ARTIFACT_DIR}}/terrain/terrain_white_model.blend
```

3. Verify the export completed successfully (check for "=== DONE ===" in output)

---

### Step 7: Record Seeds

Document all seeds and random parameters in the final config JSON under a `"_metadata"` key:

```json
{
  "_metadata": {
    "voronoi_seed": 42,
    "pipeline_version": "stage6_turn1",
    "world_span": {"width_m": ..., "height_m": ...},
    "populated_bounds": [...],
    "notes": "Base terrain generation — all natural features, no landmark accommodation"
  }
}
```

---

## Success Criteria

- `terrain/terrain_config.json` is valid JSON matching the AgentTerrainConfig schema
- `terrain/terrain_white_model.blend` exists and is >1MB (non-empty mesh)
- The terrain elevation profile roughly matches the outdoor_scene_graph node elevations
- Coast/sea areas have negative elevation, inland areas positive
- The terrain looks like the described world (cliffs where cliffs should be, flat where flat should be)
