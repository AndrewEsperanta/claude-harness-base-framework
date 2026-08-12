import json
import sys
from pathlib import Path

ARTIFACT_DIR = Path("../output/cases/case_cthulhu_cosmic_horror_01/artifacts")
seg_path = ARTIFACT_DIR / "terrain" / "voronoi_segmentation.json"

with open(seg_path) as f:
    data = json.load(f)

errors = []

wb = data.get("world_bounds", {})
W = wb.get("width_m", 0)
H = wb.get("height_m", 0)
if W <= 0 or H <= 0:
    errors.append(f"Invalid world_bounds: {wb}")

layers = data.get("layers", {})
for layer_name in ("layer1", "layer2", "layer3"):
    if layer_name not in layers:
        errors.append(f"Missing layer: {layer_name}")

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

L2_TYPES = {"Canyon", "Canyons", "Default"}
l2 = layers.get("layer2", {})
l2_cells = l2.get("cells", [])
l1_ids = {c["id"] for c in l1_cells}
for cell in l2_cells:
    if cell["terrain_type"] not in L2_TYPES:
        errors.append(f"Layer 2 cell {cell['id']} has invalid type: {cell['terrain_type']}")
    if cell.get("parent_id") not in l1_ids:
        errors.append(f"Layer 2 cell {cell['id']} has invalid parent_id: {cell.get('parent_id')}")

L3_TYPES = {"Cliff", "Mesa", "Mountain", "River", "Volcano", "Default"}
l3 = layers.get("layer3", {})
l3_cells = l3.get("cells", [])
l2_ids = {c["id"] for c in l2_cells}
for cell in l3_cells:
    if cell["terrain_type"] not in L3_TYPES:
        errors.append(f"Layer 3 cell {cell['id']} has invalid type: {cell['terrain_type']}")
    if cell.get("parent_id") not in l2_ids:
        errors.append(f"Layer 3 cell {cell['id']} has invalid parent_id: {cell.get('parent_id')}")

meta = data.get("metadata", {})
elev_range = meta.get("elevation_range", {})
if elev_range:
    if elev_range.get("max_m", 0) - elev_range.get("min_m", 0) < 50:
        errors.append(f"Elevation range too flat: {elev_range}")

for png in ["voronoi_layer1.png", "voronoi_layer2.png", "voronoi_layer3.png", "voronoi_combined.png"]:
    if not (ARTIFACT_DIR / "terrain" / png).exists():
        errors.append(f"Missing visualization: {png}")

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
