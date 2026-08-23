# Stage 6 Turn 3: Terrain Meshing

## Core Principle

Convert the SDF terrain elements from Turn 1 into a 3D mesh (.blend file) at appropriate resolution. This is the bridge between the implicit SDF representation and explicit geometry that Blender can render, texture, and export.

This turn does NOT apply materials or textures — it produces geometry only (white model at final resolution).

---

## Input Artifacts

- `{{ARTIFACT_DIR}}/terrain/terrain_config.json` — Turn 1 terrain configuration
- `{{ARTIFACT_DIR}}/terrain/metadata.json` — Resolution, world_size, height_range
- `{{ARTIFACT_DIR}}/terrain/assets/` — Pre-generated tile assets from Turn 1
- `{{ARTIFACT_DIR}}/outdoor_scene_graph.json` — Landmark positions (for adaptive meshing if needed)

---

## Procedure

### Step 1: Determine Terrain Bounds and Estimate Memory

```python
import json, sys, os
import numpy as np
from pathlib import Path

ARTIFACT_DIR = Path("{{ARTIFACT_DIR}}")
TERRAIN_DIR = ARTIFACT_DIR / "terrain"

# Load config
config = json.load(open(TERRAIN_DIR / "terrain_config.json"))
meta = json.load(open(TERRAIN_DIR / "metadata.json"))

populated_bounds = config.get("populated_bounds")
if populated_bounds is None:
    ws = meta["world_size_m"]
    populated_bounds = [-ws[0]/2, ws[0]/2, -ws[1]/2, ws[1]/2, -300, 700]

x_range = populated_bounds[1] - populated_bounds[0]
y_range = populated_bounds[3] - populated_bounds[2]
z_range = populated_bounds[5] - populated_bounds[4]

print(f"Terrain extent: {x_range:.0f}m × {y_range:.0f}m × {z_range:.0f}m")
print(f"= {x_range/1000:.2f}km × {y_range/1000:.2f}km")
```

### Step 2: Choose Resolution and Meshing Strategy

Compute memory estimate for candidate subdivisions:

```python
def estimate_uniform_memory(x_range, y_range, z_range, subdivisions, upscale=3):
    """Estimate peak memory for UniformMesher."""
    voxel_size = x_range / subdivisions
    x_N = subdivisions
    y_N = int(y_range / voxel_size)
    z_N = int(z_range / voxel_size)
    
    coarse_pts = (x_N + 1) * (y_N + 1) * (z_N + 1)
    # Surface cells ~ 1.5x horizontal area (heuristic for terrain-like surfaces)
    surface_cells = int(x_N * y_N * 1.5)
    tris_per_cell = 2 * upscale * upscale
    tris = surface_cells * tris_per_cell
    verts = int(tris * 0.6)
    
    # Memory breakdown (bytes)
    coarse_sdf_mb = coarse_pts * 8 / 1e6
    fine_pts = surface_cells * (upscale + 1)**3
    fine_sdf_mb = fine_pts * 2 * 8 / 1e6
    bisection_mb = verts * 6 * 8 / 1e6
    mesh_mb = (verts * 24 + tris * 12 + verts * 20) / 1e6
    peak_mb = coarse_sdf_mb + fine_sdf_mb + bisection_mb + mesh_mb
    
    return {
        "subdivisions": subdivisions,
        "voxel_size_m": voxel_size,
        "grid": f"{x_N}×{y_N}×{z_N}",
        "triangles": tris,
        "vertices": verts,
        "peak_mb": peak_mb,
    }

# Test candidate resolutions
for sub in [64, 128, 192, 256]:
    est = estimate_uniform_memory(x_range, y_range, z_range, sub)
    print(f"  sub={sub}: voxel={est['voxel_size_m']:.1f}m, "
          f"tris={est['triangles']:,}, peak={est['peak_mb']:.0f}MB")
```

**Decision logic:**

```python
# Memory budget: 1.5 GB peak is the safe limit for most systems
MEMORY_BUDGET_MB = 1500

# Start with target resolution based on terrain size
if max(x_range, y_range) < 1000:
    target_sub = 128  # ~5m voxels for sub-1km terrains
elif max(x_range, y_range) < 2000:
    target_sub = 128  # ~10m voxels for 1-2km terrains  
else:
    target_sub = 64   # ~30m voxels for large terrains (use adaptive)

# Check if uniform fits in budget
est = estimate_uniform_memory(x_range, y_range, z_range, target_sub)
use_adaptive = est["peak_mb"] > MEMORY_BUDGET_MB

if not use_adaptive:
    # Try higher resolution if budget allows
    for higher_sub in [192, 256]:
        higher_est = estimate_uniform_memory(x_range, y_range, z_range, higher_sub)
        if higher_est["peak_mb"] < MEMORY_BUDGET_MB:
            target_sub = higher_sub
            est = higher_est

print(f"\nDecision: {'Adaptive' if use_adaptive else 'Uniform'} meshing at sub={target_sub}")
print(f"  Estimated: {est['triangles']:,} tris, {est['peak_mb']:.0f}MB peak")
```

### Step 3: Adaptive Meshing Setup (if needed)

Only if `use_adaptive == True`:

```python
# Load landmark positions for high-detail regions
scene_graph = json.load(open(ARTIFACT_DIR / "outdoor_scene_graph.json"))
landmarks = scene_graph.get("nodes", [])

# Build resolution mask
# Mask covers the terrain bounds, each cell = (x_range/N) × (y_range/N) world meters
MASK_N = 8  # 8×8 grid
resolution_mask = np.zeros((MASK_N, MASK_N), dtype=np.int32)  # level 0 = coarse

# Mark landmark cells as high-detail
cell_x = x_range / MASK_N
cell_y = y_range / MASK_N
x_min, y_min = populated_bounds[0], populated_bounds[2]

for node in landmarks:
    pos = node.get("position", {})
    wx = pos.get("x", 0)
    wy = pos.get("z", 0)  # scene_graph z → terrain y
    
    # Convert to mask cell indices
    ci = int((wx - x_min) / cell_x)
    ri = int((wy - y_min) / cell_y)
    ci = np.clip(ci, 0, MASK_N - 1)
    ri = np.clip(ri, 0, MASK_N - 1)
    
    # Mark 3×3 around landmark as level 2 (fine)
    for dr in range(-1, 2):
        for dc in range(-1, 2):
            r, c = ri + dr, ci + dc
            if 0 <= r < MASK_N and 0 <= c < MASK_N:
                if dr == 0 and dc == 0:
                    resolution_mask[r, c] = 2  # fine
                else:
                    resolution_mask[r, c] = max(resolution_mask[r, c], 1)  # medium transition

resolution_map = {0: 64, 1: 128, 2: 256}

print("Resolution mask:")
print(resolution_mask)
```

Then use the AdaptiveMesher's `estimate_memory()` to validate:

```python
sys.path.insert(0, '{{TERRAIN_PIPE_ROOT}}')
os.chdir('{{TERRAIN_PIPE_ROOT}}')

from infinigen.terrain.mesher import AdaptiveMesher

mesher = AdaptiveMesher(
    bounds=tuple(populated_bounds),
    resolution_mask=resolution_mask,
    resolution_map=resolution_map,
    verbose=True,
)

mem_est = mesher.estimate_memory()
print(f"\nAdaptive memory estimate:")
print(f"  Peak: {mem_est['peak_mb']:.0f} MB")
print(f"  Triangles: {mem_est['triangles']:,}")
print(f"  Breakdown:")
for region in mem_est['breakdown']:
    print(f"    {region['region']}: {region['triangles']:,} tris, "
          f"{region['peak_mb']:.0f}MB, voxel={region['fine_voxel_m']:.1f}m")

# If still too much, reduce fine level
if mem_est['peak_mb'] > MEMORY_BUDGET_MB:
    resolution_map[2] = 192  # reduce fine from 256 to 192
    # ... re-estimate ...
```

### Step 4: Execute Meshing

Run the mesh via Blender:

```bash
export LD_LIBRARY_PATH="$HOME/blender36/lib:/tmp/gcc-local/usr/lib/x86_64-linux-gnu:$LD_LIBRARY_PATH"

~/blender36/blender --background --python {{TERRAIN_PIPE_ROOT}}/export_white_model.py \
    -- "{{ARTIFACT_DIR}}/terrain/terrain_config.json" \
       "{{ARTIFACT_DIR}}/terrain/terrain_mesh.blend" \
    --subdivisions {target_sub} \
    --reused-assets "{{ARTIFACT_DIR}}/terrain/assets"
```

If using AdaptiveMesher, write a custom mesh script that instantiates AdaptiveMesher instead of UniformMesher:

```python
# Custom meshing script (run via Blender --python)
# ... [setup same as export_white_model.py] ...

from infinigen.terrain.mesher import AdaptiveMesher

mesher = AdaptiveMesher(
    bounds=tuple(populated_bounds),
    resolution_mask=resolution_mask,
    resolution_map=resolution_map,
    upscale=3,
    verbose=True,
)

mesh = mesher(opaque_elements, subtract_kernels=subtract_kernels)
obj = mesh.export_blender("terrain_mesh")
# ... apply white material, save ...
```

### Step 5: Verify and Record

After meshing completes, verify the output:

```python
# Verify the .blend was created
mesh_path = TERRAIN_DIR / "terrain_mesh.blend"
assert mesh_path.exists(), f"Mesh file not found: {mesh_path}"
print(f"Mesh file: {mesh_path.stat().st_size / 1024 / 1024:.1f} MB")

# Save mesh metadata
mesh_meta = {
    "subdivisions": target_sub,
    "meshing_mode": "adaptive" if use_adaptive else "uniform",
    "estimated_peak_mb": est["peak_mb"] if not use_adaptive else mem_est["peak_mb"],
    "estimated_triangles": est["triangles"] if not use_adaptive else mem_est["triangles"],
    "populated_bounds": populated_bounds,
    "voxel_size_m": est["voxel_size_m"] if not use_adaptive else None,
}
if use_adaptive:
    mesh_meta["resolution_mask"] = resolution_mask.tolist()
    mesh_meta["resolution_map"] = resolution_map

json.dump(mesh_meta, open(TERRAIN_DIR / "mesh_metadata.json", "w"), indent=2)
print("Saved mesh_metadata.json")
```

---

## Success Criteria

1. `terrain/terrain_mesh.blend` exists and is a valid Blender file
2. `terrain/mesh_metadata.json` exists with correct fields
3. Estimated peak memory is under 1.5 GB
4. Mesh has reasonable triangle count (100k–5M depending on terrain size)
5. Voxel resolution is ≤10m for terrains under 1km (captures terrain detail)

---

## Notes

- Always try UniformMesher first — it's simpler and produces cleaner meshes
- Use `--reused-assets` flag to skip slow tile asset regeneration (assets from Turn 1)
- If mesh takes >10 minutes, consider reducing subdivisions
- The mesh from this turn is used by Turn 5 (Material Application) — geometry quality matters
- Do NOT apply materials in this turn — that's Turn 5's responsibility
