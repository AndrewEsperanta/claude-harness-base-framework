# Stage 6 Turn 5: Material Application

## Core Principle

Apply PBR materials to the terrain mesh using derived terrain maps as conditions. The material assignment must produce **naturalistic, continuous textures** with no visible Voronoi cell boundaries or hard edges. Rules are functions of continuous terrain properties (slope, altitude, flow, roughness) — never of cell IDs or element ownership.

This turn produces a fully textured `.blend` scene with packed textures, ready for rendering.

---

## Input Artifacts

- `{{ARTIFACT_DIR}}/terrain/terrain_mesh.blend` — Meshed terrain geometry from Turn 3
- `{{ARTIFACT_DIR}}/terrain/terrain_config.json` — Terrain configuration
- `{{ARTIFACT_DIR}}/terrain/metadata.json` — Includes `analysis_maps` section from Turn 4
- Turn 4 derivative maps: `slope_map.raw`, `flow_map.raw`, `normals_map.raw`, `wear_map.raw`, `sediment_map.raw`, `roughness_map.npy`, `curvature_map.npy`, `solar_map.npy`, `occlusion_map.npy`, `altitude_norm.npy`, `flow_norm.npy`
- Turn 2 water products: `water_mask.npy`, `water_topology.json`
- `{{ARTIFACT_DIR}}/regions.md` — Geographic/biome descriptions
- `{{ARTIFACT_DIR}}/outdoor_scene_graph.json` — Landmark terrain_types

---

## Texture Library

Location: `{{TERRAIN_TEXTURES}}`

Categories (807 PBR assets, 2048×2048 PNG, CC0):
- `grass/` (36) — grassland, meadow, forest floor
- `soil/` (535) — dirt, clay, bark, mixed ground
- `sand/` (71) — beach, desert, dune
- `gravel/` (83) — pebbles, rubble, crushed stone
- `snow/` (21) — snow, ice, frost
- `mud/` (6) — wet soil, swamp
- `rock_surface/` (55) — cliff faces, bare rock

Each asset contains: Color, NormalGL, Roughness, Displacement, AO (all 2K PNG).

---

## Procedure

### Step 1: Read Scene Context

```python
import json, sys, os
import numpy as np
from pathlib import Path

ARTIFACT_DIR = Path("{{ARTIFACT_DIR}}")
TERRAIN_DIR = ARTIFACT_DIR / "terrain"
TEXTURE_LIB = Path("{{TERRAIN_TEXTURES}}")

meta = json.load(open(TERRAIN_DIR / "metadata.json"))
config = json.load(open(TERRAIN_DIR / "terrain_config.json"))

# Read scene description for biome/theme context
regions_text = open(ARTIFACT_DIR / "regions.md").read()
scene_graph = json.load(open(ARTIFACT_DIR / "outdoor_scene_graph.json"))

# Extract unique terrain types and biome names
terrain_types = set()
for node in scene_graph.get("nodes", []):
    tt = node.get("terrain_type", "")
    if tt:
        terrain_types.add(tt)

biome_names = meta.get("biome_names", [])
height_range = meta.get("height_range_m", [0, 500])

print(f"Biomes: {biome_names}")
print(f"Terrain types: {terrain_types}")
print(f"Height range: {height_range[0]:.0f}m to {height_range[1]:.0f}m")
```

### Step 2: Select Textures Based on Theme

Browse the texture library and choose 5–8 textures that match the scene:

```python
# List available textures per category
for category in sorted(os.listdir(TEXTURE_LIB)):
    cat_path = TEXTURE_LIB / category
    if cat_path.is_dir() and category != "AGENT_GUIDE.md":
        assets = sorted(os.listdir(cat_path))
        print(f"{category}/: {len(assets)} assets")
        # Print first few for selection
        for a in assets[:5]:
            print(f"  {category}/{a}")
```

**Selection logic** (adapt based on scene theme):
- Dark/gothic themes → darker grass (Ground013, Ground003), dark rock (Rock036), dark soil
- Tropical/lush → bright grass (Grass001-008), mud
- Arid/desert → sand, gravel, light rock
- Snow/alpine → snow + rock + sparse grass
- Volcanic → dark rock, gravel (dark), soil (scorched)

Choose textures and assign them to material IDs:
```python
# Example selection — ADAPT to actual scene theme based on regions.md and biome_names
selected_materials = {
    "base_grass": "grass/Grass004",           # general low-slope ground
    "transition_gravel": "gravel/Gravel001",  # mid-slope transition
    "steep_rock": "rock_surface/Rock013",     # steep cliffs
    "high_altitude": "snow/Snow003",          # high elevation (if applicable)
    "valley_soil": "soil/Ground054",          # low-altitude valleys
    "flow_channel": "mud/brown_mud_leaves",   # drainage channels
    "ridge_rock": "rock_surface/Rock036",     # ridge tops and peaks
    "eroded": "gravel/Gravel012",             # heavily eroded areas
}
```

### Step 3: Write Material Rules

Design rules based on continuous terrain properties. **Critical**: rules must NEVER reference cell_id or element name — only slope, altitude, flow, roughness, curvature, solar_exposure.

```python
material_rules = {
    "texture_library": str(TEXTURE_LIB),
    "uv_scale": 0.08,  # world-space tiling (smaller = more tiling, larger = stretched)
    "rules": []
}

# --- Rule design principles ---
# 1. Last matching rule wins (highest index = highest priority)
# 2. blend_width controls soft transition (smoothstep at condition boundaries)
# 3. Conditions are AND-combined; strength = product of all condition strengths
# 4. Use wide blend_width (5-10°) for natural gradients
# 5. Overlap conditions between rules to ensure no "gaps" in coverage

# Base rule (catches everything not matched by higher-priority rules)
material_rules["rules"].append({
    "material": selected_materials["base_grass"],
    "conditions": {"slope_deg": [0, 25], "altitude_norm": [0.0, 0.6]},
    "blend_width": 8.0,
})

# Valley/lowland soil — low altitude, relatively flat
material_rules["rules"].append({
    "material": selected_materials["valley_soil"],
    "conditions": {"altitude_norm": [0.0, 0.15], "slope_deg": [0, 15]},
    "blend_width": 8.0,
})

# Flow channels — high flow accumulation areas (drainage paths)
material_rules["rules"].append({
    "material": selected_materials["flow_channel"],
    "conditions": {"flow_norm": [0.4, 1.0], "slope_deg": [0, 30]},
    "blend_width": 6.0,
})

# Eroded areas — high wear from hydraulic erosion
material_rules["rules"].append({
    "material": selected_materials["eroded"],
    "conditions": {"roughness_norm": [0.5, 1.0], "slope_deg": [15, 45]},
    "blend_width": 6.0,
})

# Mid-slope transition gravel
material_rules["rules"].append({
    "material": selected_materials["transition_gravel"],
    "conditions": {"slope_deg": [20, 45]},
    "blend_width": 8.0,
})

# Steep rock — high slope cliffs
material_rules["rules"].append({
    "material": selected_materials["steep_rock"],
    "conditions": {"slope_deg": [38, 90]},
    "blend_width": 5.0,
})

# Ridge/peak rock — high altitude, convex curvature
material_rules["rules"].append({
    "material": selected_materials["ridge_rock"],
    "conditions": {"altitude_norm": [0.7, 1.0], "slope_deg": [10, 70]},
    "blend_width": 6.0,
})

# High altitude (snow line, if applicable to scene)
# Only add if scene has high mountains and is not tropical/volcanic
if height_range[1] - height_range[0] > 400:
    material_rules["rules"].append({
        "material": selected_materials["high_altitude"],
        "conditions": {"altitude_norm": [0.85, 1.0], "slope_deg": [0, 50]},
        "blend_width": 5.0,
    })

print(f"Material rules: {len(material_rules['rules'])} rules, "
      f"{len(set(r['material'] for r in material_rules['rules']))} unique materials")
```

### Step 4: Inject Rules into Config and Apply Materials

Write the material rules to a standalone JSON file and update the terrain config:

```python
# Save rules for reproducibility
json.dump(material_rules, open(TERRAIN_DIR / "material_rules.json", "w"), indent=2)

# Update terrain_config.json with material_rules section
config["material_rules"] = material_rules
json.dump(config, open(TERRAIN_DIR / "terrain_config.json", "w"), indent=2)
print("Saved material_rules.json and updated terrain_config.json")
```

### Step 5: Apply Materials via Blender

Write and execute a Blender script that:
1. Opens the meshed terrain from Turn 3
2. Computes per-vertex terrain maps
3. Evaluates material rules → per-vertex weights
4. Creates a MixShader node tree with all PBR textures
5. Assigns vertex attributes for blending
6. Packs all textures into the .blend

```bash
export LD_LIBRARY_PATH="$HOME/blender36/lib:/tmp/gcc-local/usr/lib/x86_64-linux-gnu:$LD_LIBRARY_PATH"

~/blender36/blender --background \
    "{{ARTIFACT_DIR}}/terrain/terrain_mesh.blend" \
    --python apply_materials.py \
    -- "{{ARTIFACT_DIR}}/terrain/terrain_config.json" \
       "{{ARTIFACT_DIR}}/terrain/terrain_textured.blend"
```

The `apply_materials.py` script:

```python
"""Apply PBR materials to terrain mesh using Agent material rules."""
import sys, os, json
import numpy as np
from pathlib import Path

# Setup paths
argv = sys.argv[sys.argv.index("--") + 1:]
config_path = Path(argv[0])
output_path = Path(argv[1])

sys.path.insert(0, '{{TERRAIN_PIPE_ROOT}}')
os.chdir('{{TERRAIN_PIPE_ROOT}}')

import bpy
from infinigen.terrain.materials import (
    compute_terrain_maps,
    evaluate_material_rules,
)
from infinigen.terrain.materials.pbr_loader import apply_agent_pbr_materials

# Load config
config = json.load(open(config_path))
mat_rules = config["material_rules"]

# Get terrain mesh object
obj = None
for o in bpy.data.objects:
    if o.type == 'MESH' and len(o.data.vertices) > 1000:
        obj = o
        break

if obj is None:
    raise RuntimeError("No terrain mesh found in .blend")

mesh = obj.data
mesh.calc_normals()

# Extract vertex data
N = len(mesh.vertices)
vertices = np.array([v.co for v in mesh.vertices], dtype=np.float32)
faces = np.array([p.vertices[:3] for p in mesh.polygons if len(p.vertices) >= 3], dtype=np.int32)
normals = np.array([v.normal for v in mesh.vertices], dtype=np.float32)

print(f"Mesh: {N:,} vertices, {len(faces):,} faces")

# Compute terrain maps
maps = compute_terrain_maps(vertices, faces, normals)

# Evaluate rules
material_ids, weights = evaluate_material_rules(maps, mat_rules["rules"])
print(f"Materials assigned: {material_ids}")
print(f"  Weights shape: {weights.shape}")
for i, mat_id in enumerate(material_ids):
    coverage = (weights[:, i] > 0.01).sum() / N * 100
    print(f"  {mat_id}: {coverage:.1f}% coverage")

# Apply PBR shaders
uv_scale = mat_rules.get("uv_scale", 0.1)
apply_agent_pbr_materials(
    obj, material_ids, weights,
    texture_library=mat_rules["texture_library"],
    uv_scale=uv_scale,
)

# Pack textures
bpy.ops.file.pack_all()

# Save
output_path.parent.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.save_mainfile(filepath=str(output_path))
print(f"\nSaved textured terrain: {output_path}")
print(f"  File size: {output_path.stat().st_size / 1024 / 1024:.1f} MB")
```

### Step 6: Render Verification Views

Render multiple camera angles to verify material assignment:

```python
"""Render verification views of the textured terrain."""
import bpy
import math

# Setup render
bpy.context.scene.render.engine = 'CYCLES'
bpy.context.scene.cycles.samples = 64
bpy.context.scene.render.resolution_x = 1920
bpy.context.scene.render.resolution_y = 1080
bpy.context.scene.cycles.device = 'CPU'

# Add sun light
sun = bpy.data.lights.new(name="Sun", type='SUN')
sun.energy = 3.0
sun_obj = bpy.data.objects.new("Sun", sun)
bpy.context.scene.collection.objects.link(sun_obj)
sun_obj.rotation_euler = (math.radians(45), 0, math.radians(-30))

# Camera positions: overhead + 4 landmark-focused angles
terrain_center = [
    (populated_bounds[0] + populated_bounds[1]) / 2,
    (populated_bounds[2] + populated_bounds[3]) / 2,
    0,
]
terrain_height = height_range[1]

views = [
    {
        "name": "overhead",
        "location": (terrain_center[0], terrain_center[1], terrain_height + 500),
        "rotation": (0, 0, 0),  # looking straight down
    },
    {
        "name": "perspective_NW",
        "location": (terrain_center[0] - 300, terrain_center[1] - 300, terrain_height * 0.7),
        "rotation": (math.radians(55), 0, math.radians(-45)),
    },
    {
        "name": "perspective_SE",
        "location": (terrain_center[0] + 300, terrain_center[1] + 300, terrain_height * 0.7),
        "rotation": (math.radians(55), 0, math.radians(135)),
    },
]

cam = bpy.data.cameras.new("VerifyCam")
cam.lens = 35
cam_obj = bpy.data.objects.new("VerifyCam", cam)
bpy.context.scene.collection.objects.link(cam_obj)
bpy.context.scene.camera = cam_obj

for view in views:
    cam_obj.location = view["location"]
    cam_obj.rotation_euler = view["rotation"]
    
    render_path = str(TERRAIN_DIR / f"terrain_textured_render_{view['name']}.png")
    bpy.context.scene.render.filepath = render_path
    bpy.ops.render.render(write_still=True)
    print(f"Rendered: {render_path}")
```

### Step 7: Visual Verification and Iteration

After rendering, examine the results:

```
Visual checklist:
1. ☐ No hard edges between material zones (smooth blending everywhere)
2. ☐ No visible Voronoi cell boundaries in texturing
3. ☐ Steep areas have rock texture (not grass floating on cliffs)
4. ☐ Low areas near water have appropriate wet/mud texture
5. ☐ High altitude areas have appropriate texture (snow/bare rock)
6. ☐ Flow channels are visible as darker/wetter strips
7. ☐ Texture tiling is not obviously repetitive at viewing distance
8. ☐ Overall palette matches the scene theme (dark medieval, cosmic, etc.)
```

If issues are found:
1. Identify the problematic condition range
2. Adjust `blend_width` (wider = softer transitions)
3. Adjust condition ranges to fix mismatches
4. Re-run material application (Steps 4-6)
5. Maximum 2 correction iterations

---

## Material Rule Design Guidelines

### Avoiding Hard Edges

- Use `blend_width: 8.0` or higher for primary terrain transitions (grass→rock)
- Overlapping condition ranges between adjacent rules creates natural blending
- The smoothstep function ensures gradual transitions at every boundary

### Avoiding Cell Boundary Visibility

- **NEVER** use `"element"` condition in material rules
- All conditions (slope, altitude, flow, roughness) are continuous functions of terrain geometry
- They naturally cross cell boundaries without any discontinuity
- The terrain itself may have slight ridges at cell edges (from Voronoi tile boundaries) — the slope-based rules will adapt to those naturally

### Biome Adaptation

Read `regions.md` and `biome_names` to choose appropriate textures:
- "dark_forest" → darker grass/soil tones
- "alpine_meadow" → bright grass transitioning to rock
- "granite_cliff" → more rock_surface materials
- "tidal_flat" / "salt_marsh" → sand + mud at low altitudes
- "barren_stone" / "mountain_scree" → gravel + rock dominant

### UV Scale

- `uv_scale: 0.08` — each tile covers ~12.5m × 12.5m (good for 2K textures at medium view distance)
- Increase to 0.12 for close-up scenes (less repetition visible)
- Decrease to 0.05 for aerial/far views (more tiling = less stretching)

---

## Success Criteria

1. `terrain/terrain_textured.blend` exists and contains textured terrain with packed textures
2. `terrain/material_rules.json` exists and is valid JSON
3. At least one render (`terrain_textured_render_overhead.png`) exists
4. No visible hard edges between material zones in renders
5. No visible Voronoi cell boundaries in texturing
6. Material assignments match terrain properties (rock on cliffs, grass on flats)
7. Overall color palette matches the scene's theme
8. Maximum 8 materials used (Blender MixShader limit)
9. File size reasonable (<500MB for packed textures)
