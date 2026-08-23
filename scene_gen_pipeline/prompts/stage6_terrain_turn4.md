# Stage 6 Turn 4: Terrain Derivative Maps

## Core Principle

Compute all terrain derivative maps from the combined heightmap. These maps encode physical terrain properties (slope, roughness, curvature, erosion patterns, solar exposure, etc.) that drive material assignment in Turn 5 and vegetation placement in later stages.

All derivatives MUST be computed on the **final combined heightmap** (all Turn 1 elements merged) — never on individual elements or partial terrain.

This turn does NOT modify terrain geometry or apply materials. It produces analysis rasters only.

---

## Input Artifacts

- `{{ARTIFACT_DIR}}/terrain/terrain_baked.npy` — Combined heightmap from Turn 1 (float32, H×W)
- `{{ARTIFACT_DIR}}/terrain/metadata.json` — Resolution, world_size, cell_size_m, height_range
- `{{ARTIFACT_DIR}}/terrain/terrain_config.json` — Seed, populated_bounds
- Turn 2 hydrology products:
  - `{{ARTIFACT_DIR}}/terrain/flow_accumulation.npy` — D8 flow accumulation
  - `{{ARTIFACT_DIR}}/terrain/water_mask.npy` — Water body locations (uint8)
  - `{{ARTIFACT_DIR}}/terrain/filled_heightmap.npy` — Depression-free heightmap
  - `{{ARTIFACT_DIR}}/terrain/watershed_basins.npy` — Basin labels

---

## Procedure

### Step 1: Load Heightmap and Metadata

```python
import numpy as np
import json
from pathlib import Path

ARTIFACT_DIR = Path("{{ARTIFACT_DIR}}")
TERRAIN_DIR = ARTIFACT_DIR / "terrain"

meta = json.load(open(TERRAIN_DIR / "metadata.json"))
cell_size = meta["cell_size_m"]
seed = meta.get("seed", 42)

heightmap = np.load(TERRAIN_DIR / "terrain_baked.npy")  # float32 (H, W)
print(f"Heightmap: {heightmap.shape}, cell_size={cell_size:.2f}m")
print(f"Height range: [{np.nanmin(heightmap):.1f}, {np.nanmax(heightmap):.1f}] m")
```

If `terrain_baked.npy` does not exist, fall back to querying the SDF pipeline (see Turn 1 fallback).

### Step 2: Compute Terrain Derivatives

Call the terrain derivative API:

```python
import sys, os
sys.path.insert(0, '{{TERRAIN_PIPE_ROOT}}')
os.chdir('{{TERRAIN_PIPE_ROOT}}')

from infinigen.terrain.agent_terrain_maps import compute_terrain_derivatives

result = compute_terrain_derivatives(
    heightmap,
    cell_size=cell_size,
    sun_azimuth_deg=180.0,       # south-facing primary sun
    sun_elevation_deg=45.0,      # mid-latitude afternoon angle
    roughness_radius=3,          # 7×7 window (±3 pixels = ±10m at 3.28m/px)
    erosion_iterations=50000,    # 50k particles for moderate erosion detail
    erosion_seed=seed,
    occlusion_directions=8,      # 8 directions for AO
    occlusion_distance=32,       # ~100m ray length
    peak_radius=5,               # 11×11 window for peak detection
    peak_min_percentile=75.0,    # peaks must be above 75th percentile
)

print(f"Slope: [{result.slope_deg.min():.1f}°, {result.slope_deg.max():.1f}°]")
print(f"Altitude norm: [{result.altitude_norm.min():.3f}, {result.altitude_norm.max():.3f}]")
print(f"Curvature: [{result.curvature.min():.4f}, {result.curvature.max():.4f}]")
print(f"Roughness: [{result.roughness.min():.3f}, {result.roughness.max():.3f}]")
print(f"Solar: [{result.solar_exposure.min():.3f}, {result.solar_exposure.max():.3f}]")
print(f"Peaks: {result.peak_mask.sum()} pixels")
print(f"Wear: [{result.wear_map.min():.4f}, {result.wear_map.max():.4f}]")
print(f"Sediment: [{result.sediment_map.min():.4f}, {result.sediment_map.max():.4f}]")
print(f"Occlusion: [{result.occlusion.min():.3f}, {result.occlusion.max():.3f}]")
```

### Step 3: Incorporate Turn 2 Hydrology Products

```python
# Load flow accumulation from Turn 2 (already computed on same heightmap)
flow_accum_path = TERRAIN_DIR / "flow_accumulation.npy"
if flow_accum_path.exists():
    flow_accumulation = np.load(flow_accum_path)
    # Normalize to [0,1] using log1p scaling
    flow_log = np.log1p(flow_accumulation)
    flow_norm = flow_log / max(np.percentile(flow_log, 99), 1e-6)
    flow_norm = np.clip(flow_norm, 0.0, 1.0).astype(np.float32)
    print(f"Flow (from Turn 2): log range [{flow_log.min():.2f}, {flow_log.max():.2f}]")
else:
    # Fallback: compute from agent_hydrology
    from infinigen.terrain.agent_hydrology import compute_hydrology
    hydro = compute_hydrology(heightmap, cell_size=cell_size)
    flow_log = np.log1p(hydro.flow_accumulation)
    flow_norm = (flow_log / max(np.percentile(flow_log, 99), 1e-6)).clip(0, 1).astype(np.float32)
    print(f"Flow (computed): log range [{flow_log.min():.2f}, {flow_log.max():.2f}]")

# Load water mask from Turn 2 (for liquid_covered condition in materials)
water_mask_path = TERRAIN_DIR / "water_mask.npy"
if water_mask_path.exists():
    water_mask = np.load(water_mask_path)
    print(f"Water mask: {water_mask.sum()} pixels covered ({water_mask.mean()*100:.1f}%)")
else:
    water_mask = np.zeros(heightmap.shape, dtype=np.uint8)
    print("No water mask found — assuming no water coverage")
```

### Step 4: Save All Derivative Maps

Save in formats compatible with downstream consumers (Turn 5 material rules, scatter, game engine export):

```python
H, W = heightmap.shape

# --- .raw format (flat float32 binary, matches Turn 1 convention) ---
# Slope in radians (for backward compatibility with existing format)
slope_rad = np.radians(result.slope_deg)
slope_rad.astype(np.float32).tofile(TERRAIN_DIR / "slope_map.raw")

# Flow map (log1p normalized)
flow_log.astype(np.float32).tofile(TERRAIN_DIR / "flow_map.raw")

# Normals (H,W,3 flattened)
result.normals.astype(np.float32).tofile(TERRAIN_DIR / "normals_map.raw")

# Wear and sediment
result.wear_map.astype(np.float32).tofile(TERRAIN_DIR / "wear_map.raw")
result.sediment_map.astype(np.float32).tofile(TERRAIN_DIR / "sediment_map.raw")

# Heightmap raw (for terrain_primitives compatibility)
heightmap.astype(np.float32).tofile(TERRAIN_DIR / "heightmap.raw")

# Walkability (slope < 35° and not underwater)
walkable = (result.slope_deg < 35.0) & (water_mask == 0)
walkable.astype(np.uint8).tofile(TERRAIN_DIR / "walkability.raw")

# --- .npy format (for high-precision access in Turn 5) ---
np.save(TERRAIN_DIR / "roughness_map.npy", result.roughness)
np.save(TERRAIN_DIR / "curvature_map.npy", result.curvature)
np.save(TERRAIN_DIR / "solar_map.npy", result.solar_exposure)
np.save(TERRAIN_DIR / "peak_mask.npy", result.peak_mask)
np.save(TERRAIN_DIR / "occlusion_map.npy", result.occlusion)
np.save(TERRAIN_DIR / "altitude_norm.npy", result.altitude_norm)
np.save(TERRAIN_DIR / "flow_norm.npy", flow_norm)

print("\nSaved all derivative maps:")
for f in sorted(TERRAIN_DIR.glob("*.raw")):
    print(f"  {f.name}: {f.stat().st_size / 1024:.0f} KB")
for f in sorted(TERRAIN_DIR.glob("*_map.npy")) + sorted(TERRAIN_DIR.glob("*_mask.npy")) + sorted(TERRAIN_DIR.glob("*_norm.npy")):
    print(f"  {f.name}: {f.stat().st_size / 1024:.0f} KB")
```

### Step 5: Update Metadata

```python
# Update metadata.json with analysis_maps section
meta["analysis_maps"] = {
    "slope_map": {
        "format": "float32", "unit": "radians", "shape": [H, W],
        "file": "slope_map.raw",
    },
    "flow_map": {
        "format": "float32", "unit": "log1p_accumulation", "shape": [H, W],
        "file": "flow_map.raw",
    },
    "normals_map": {
        "format": "float32", "unit": "xyz_normalized", "shape": [H, W, 3],
        "file": "normals_map.raw",
    },
    "wear_map": {
        "format": "float32", "unit": "normalized_0_1", "shape": [H, W],
        "file": "wear_map.raw",
    },
    "sediment_map": {
        "format": "float32", "unit": "normalized_0_1", "shape": [H, W],
        "file": "sediment_map.raw",
    },
    "roughness_map": {
        "format": "float32", "unit": "normalized_0_1", "shape": [H, W],
        "file": "roughness_map.npy",
    },
    "curvature_map": {
        "format": "float32", "unit": "laplacian", "shape": [H, W],
        "file": "curvature_map.npy",
    },
    "solar_map": {
        "format": "float32", "unit": "normalized_0_1", "shape": [H, W],
        "file": "solar_map.npy",
    },
    "occlusion_map": {
        "format": "float32", "unit": "normalized_0_1", "shape": [H, W],
        "file": "occlusion_map.npy",
    },
    "peak_mask": {
        "format": "bool", "shape": [H, W],
        "file": "peak_mask.npy",
    },
}

meta["walkability_format"] = "uint8"
meta["walkability_stats"] = {
    "walkable_fraction": float(walkable.mean()),
    "max_walkable_slope_deg": 35.0,
}

json.dump(meta, open(TERRAIN_DIR / "metadata.json", "w"), indent=2)
print("Updated metadata.json")
```

### Step 6: Produce Visualization

```python
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

fig, axes = plt.subplots(3, 4, figsize=(20, 15))
fig.suptitle("Terrain Derivative Maps", fontsize=14)

panels = [
    ("Heightmap", heightmap, "terrain"),
    ("Slope (°)", result.slope_deg, "YlOrRd"),
    ("Altitude (norm)", result.altitude_norm, "viridis"),
    ("Curvature", result.curvature, "RdBu_r"),
    ("Roughness", result.roughness, "inferno"),
    ("Solar Exposure", result.solar_exposure, "YlOrBr"),
    ("Flow (log)", flow_log, "Blues"),
    ("Wear (erosion)", result.wear_map, "Oranges"),
    ("Sediment (deposit)", result.sediment_map, "Greens"),
    ("Occlusion (AO)", result.occlusion, "gray"),
    ("Peak Mask", result.peak_mask.astype(float), "Reds"),
    ("Walkability", walkable.astype(float), "RdYlGn"),
]

for ax, (title, data, cmap) in zip(axes.flat, panels):
    vmin = np.nanpercentile(data, 2) if data.dtype != bool else 0
    vmax = np.nanpercentile(data, 98) if data.dtype != bool else 1
    im = ax.imshow(data, cmap=cmap, vmin=vmin, vmax=vmax, origin='lower')
    ax.set_title(title, fontsize=10)
    ax.axis('off')
    plt.colorbar(im, ax=ax, fraction=0.046)

plt.tight_layout()
plt.savefig(TERRAIN_DIR / "terrain_analysis.png", dpi=150)
print(f"Saved terrain_analysis.png")
```

---

## Success Criteria

1. All `.raw` files exist with correct byte sizes: `H * W * 4` for float32 maps, `H * W * 3 * 4` for normals
2. All `.npy` files exist and load without error
3. `metadata.json` updated with `analysis_maps` section
4. `terrain_analysis.png` shows all 12 panels with reasonable data ranges
5. Slope values are physically reasonable (0–80° for most terrains)
6. Flow accumulation shows clear drainage patterns (not uniform)
7. Wear/sediment maps show erosion concentrated in valleys (not random)
8. Walkability fraction is reasonable (typically 60–90% for mountainous terrain)
9. All maps have the same shape as `terrain_baked.npy`

---

## Parameter Tuning Notes

- **roughness_radius=3**: Good for ~3m cell_size (7px window = ~23m). Increase to 5 for very rough terrain.
- **erosion_iterations=50000**: Moderate detail. Use 100000 for very detailed erosion patterns (takes ~2x longer).
- **sun_azimuth_deg=180**: South-facing. Adjust for scene latitude if specified in regions.md (e.g., 150° for southeast sun).
- **occlusion_distance=32**: ~100m at 3.28m/px. Increase to 64 for dramatic mountain shadows.
- **peak_min_percentile=75**: Catches top 25% as potential peaks. Use 85 for fewer, more prominent peaks.

These can be adjusted based on scene description — read `regions.md` for clues about terrain character.
