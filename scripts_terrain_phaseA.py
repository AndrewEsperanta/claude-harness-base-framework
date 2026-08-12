# Phase A - Terrain generation (system python, numpy/scipy only)
import sys, os, json
sys.path.insert(0, "/mnt/d/VAST/Edan/PlayGround/Agentic3DARPGSceneGenerationCC/libs/terrain_toolkit")
import numpy as np
from pcg_primitives.terrain_primitives.agent_api import (
    build_scene, query_scene, modify_scene, export_game_package
)

OUT = "/mnt/d/VAST/Edan/PlayGround/Agentic3DARPGSceneGenerationCC/output/cases/case_cthulhu_cosmic_horror_01/artifacts/terrain"
os.makedirs(OUT, exist_ok=True)

# ------------------------------------------------------------------
# Landmark table: terrain coords tx=scene.x, ty=scene.z, elev=scene.y
# ------------------------------------------------------------------
LM = {
 "arkham_university":   dict(tx=1200, ty=1800, elev=35,  tt="urban",     fw=400, fl=350),
 "innsmouth_waterfront":dict(tx=2200, ty=800,  elev=2,   tt="coastal",   fw=450, fl=300),
 "devils_reef":         dict(tx=2800, ty=500,  elev=-2,  tt="coastal",   fw=200, fl=120),
 "kingsport_cliffs":    dict(tx=2500, ty=1200, elev=80,  tt="coastal",   fw=350, fl=250),
 "witch_house_woods":   dict(tx=750,  ty=2100, elev=90,  tt="forest",    fw=500, fl=450),
 "marshfield_sanitarium":dict(tx=1600,ty=2100, elev=8,   tt="wetland",   fw=200, fl=150),
 "sunken_cathedral":    dict(tx=3200, ty=200,  elev=-150,tt="underwater",fw=350, fl=300),
}

# land connection edges to carve (skip boat / underwater crossings)
PATH_EDGES = [
 ("arkham_university","innsmouth_waterfront","road"),
 ("arkham_university","witch_house_woods","track"),
 ("arkham_university","marshfield_sanitarium","rail"),
 ("arkham_university","kingsport_cliffs","road"),
 ("innsmouth_waterfront","kingsport_cliffs","trail"),
]

WORLD = 3500.0  # max(3500,3000), square world
CELLS = min(25, max(12, len(LM)*2+4))  # 7*2+4=18

# ------------------------------------------------------------------
# Step 2: build_scene instruction
# ------------------------------------------------------------------
instruction = {
  "resolution": 512,
  "world_size_m": WORLD,
  "base_height": 0.0,
  "seed": 42,
  "voronoi_cells": CELLS,
  "blend_width_m": 45.0,
  "voronoi_jitter": 0.7,
  "voronoi_relaxation": 2,
  "landmarks": [
    # Witch House Woods hills - low forested glacial ridge (~90m)
    {"type": "mountain",
     "points": [[600,1950],[750,2100],[930,2260]],
     "widths": [230,260,230], "heights": [78,90,80],
     "cross_section": "cosine", "detail_scale": 0.35, "seed": 11,
     "blend_mode": "max", "falloff_width": 60.0},
    # Kingsport granite sea-cliffs (~80m drop along the coast)
    {"type": "cliff",
     "points": [[2320,930],[2500,1200],[2670,1470]],
     "widths": [70,70,70], "height_drops": [80,88,80],
     "transition_fraction": 0.18, "detail_scale": 0.2, "seed": 22,
     "blend_mode": "max", "falloff_width": 40.0},
    # Miskatonic River valley - Arkham terrace down to Innsmouth harbour
    {"type": "river",
     "points": [[1150,1780],[1500,1420],[1850,1060],[2150,860]],
     "widths": [22,26,30,34], "depths": [4,5,6,7],
     "bank_slope": 0.12, "detail_scale": 0.2, "seed": 33,
     "blend_mode": "carve", "falloff_width": 40.0},
  ],
  "fill_styles": [
    {"preset": "gentle_meadow"},   # open farmland between Arkham and coast
    {"preset": "forest_floor"},    # inland woods approaches
    {"preset": "rolling_hills"},   # general rolling ground
    {"preset": "marshland"},       # low waterlogged fen
  ],
  "water_bodies": [
    {"type": "ocean", "level": 0.0},
  ],
  "biome_rules": [
    {"name":"abyss",        "priority":9, "height_range":[-999,-20]},
    {"name":"tidal_flat",   "priority":8, "height_range":[-20,3],  "slope_range":[0,12]},
    {"name":"granite_cliff","priority":7, "slope_range":[32,90]},
    {"name":"salt_marsh",   "priority":6, "height_range":[0,14],   "slope_range":[0,10], "moisture_range":[55,100]},
    {"name":"rocky_shore",  "priority":5, "height_range":[0,28],   "slope_range":[15,32]},
    {"name":"dark_forest",  "priority":4, "height_range":[28,130], "slope_range":[0,26]},
    {"name":"heath",        "priority":3, "height_range":[12,60],  "slope_range":[0,22]},
    {"name":"farmland",     "priority":1, "height_range":[2,42],   "slope_range":[0,15]},
    {"name":"barren_grass", "priority":0},
  ],
  "postprocess": [
    {"type": "erosion", "iterations": 20000},
    {"type": "thermal_erosion", "iterations": 50, "talus_angle_deg": 32},
  ],
}

with open(os.path.join(OUT,"instruction.json"),"w") as f:
    json.dump(instruction, f, indent=2)
print("=== Step 2: instruction saved ===  voronoi_cells=",CELLS)

# ------------------------------------------------------------------
# Step 3: build & validate
# ------------------------------------------------------------------
state = build_scene(instruction)
desc = query_scene(state, [{"type":"describe"}])
print("\n=== Step 3: describe (post-build) ===")
print(desc[0].get("text", desc[0]))

print("\n--- landmark elevation check (post-build) ---")
for lid,d in LM.items():
    r = query_scene(state, [{"type":"point","x":d["tx"],"y":d["ty"]}])[0]
    print(f"{lid:24s} expected={d['elev']:6.1f}  actual={r['height']:7.2f}  biome={r.get('biome')}")

# ------------------------------------------------------------------
# Step 4: modify_scene refinement  (accumulate for Blender replay)
# ------------------------------------------------------------------
all_mods = []
def apply(mods, label):
    global state, all_mods
    if not mods: return
    state = modify_scene(state, mods)
    all_mods.extend(mods)
    print(f"  applied {len(mods)} mods: {label}")

print("\n=== Step 4: refinement ===")

# deep trench for the Sunken Cathedral (-150m) - crater below the SE sea
apply([{"type":"crater","center":[3200,200],"radius_m":220,"depth_m":150,"rim_height_m":0.0}],
      "sunken cathedral trench (-150m)")

# Devil's Reef - raise a small jagged rock so it breaks the surface at low tide
apply([{"type":"stamp","center":[2800,500],"radius_m":60,"height_offset":9.0}],
      "devil's reef outcrop")

# 4a. shape landmark footprints (level = circular flatten to target height)
mods4a = []
# Arkham urban river-terrace -> 35m (broad pad + inner flatten)
mods4a.append({"type":"stamp","center":[1200,1800],"radius_m":340,"height_offset":30.0})
mods4a.append({"type":"level","center":[1200,1800],
               "radius_m":max(LM['arkham_university']['fw'],LM['arkham_university']['fl'])/2.2,
               "target_height":35.0})
# Kingsport clifftop -> 80m (bring cliff top up to headland height)
mods4a.append({"type":"level","center":[2500,1200],"radius_m":150,"target_height":80.0})
# Marshfield fen pad -> ~7m (isolated rise on the marsh)
mods4a.append({"type":"level","center":[1600,2100],"radius_m":110,"target_height":7.0})
# Innsmouth waterfront pad -> ~2.5m (just above tide line)
mods4a.append({"type":"level","center":[2200,800],"radius_m":150,"target_height":2.5})
apply(mods4a, "shape Arkham / Kingsport / Marshfield / Innsmouth")

print("\n--- landmark elevation check (post-4a) ---")
for lid,d in LM.items():
    r = query_scene(state, [{"type":"point","x":d["tx"],"y":d["ty"]}])[0]
    dev = r['height']-d['elev']
    flag = "  <-- >30m" if (abs(dev)>30 and d['elev']>=0) else ""
    print(f"{lid:24s} expected={d['elev']:6.1f}  actual={r['height']:7.2f}  dev={dev:+6.1f}{flag}")

# 4b. carve connection paths + ramps on steep links
def pos(lid): return [LM[lid]['tx'], LM[lid]['ty']]
def elev(lid): return LM[lid]['elev']
# NOTE: cell_size = 3500/512 = 6.84m. A walkable corridor must span >=5 cells
# (~34m) so its interior cells don't all fail the 3m step-height test against
# the surrounding terrain. So ramps on steep links are made wide; the visible
# "road" carve stays narrow (visual), the ramp guarantees traversability.
mods4b = []
for src,tgt,kind in PATH_EDGES:
    w = 8.0
    if kind in ("track","trail"): w = 4.0
    elif kind == "rail": w = 6.0
    # ramp first (broad, guarantees a walkable graded corridor), then carve the road on top
    if abs(elev(src)-elev(tgt)) > 20:
        mods4b.append({"type":"ramp","start":pos(src),"end":pos(tgt),"width_m":40.0})
    mods4b.append({"type":"path","waypoints":[pos(src),pos(tgt)],"width_m":w,"depth_m":0.5})
apply(mods4b, "connection ramps + road carves")

# 4c. localized erosion on cliff / mountain landmarks
mods4c = []
for lid in ("kingsport_cliffs","witch_house_woods"):
    d = LM[lid]; cx,cy = d['tx'],d['ty']; r = max(d['fw'],d['fl'])/2
    mods4c.append({"type":"localized_erosion",
        "outline":[[cx-r,cy-r],[cx+r,cy-r],[cx+r,cy+r],[cx-r,cy+r]],
        "iterations":50000,"edge_falloff_width":60.0})
apply(mods4c, "localized erosion (cliffs/woods)")

# 4d. micro-variation noise
apply([{"type":"noise","scale":1.5,"octaves":3,"freq":0.04}], "micro noise")

# ------------------------------------------------------------------
# Step 5a: walkable path verification
# ------------------------------------------------------------------
print("\n=== Step 5a: walkable path verification ===")
failed = []
for src,tgt,kind in PATH_EDGES:
    r = query_scene(state, [{"type":"walkable_path","start":pos(src),"end":pos(tgt)}])[0]
    ok = r.get("exists")
    print(f"  {src} -> {tgt}: exists={ok} len={r.get('length_m')}")
    if not ok: failed.append((src,tgt,kind))

if failed:
    fix = []
    for src,tgt,kind in failed:
        # broad ramp guarantees a graded, walkable corridor across steep ground
        fix.append({"type":"ramp","start":pos(src),"end":pos(tgt),"width_m":50.0})
        fix.append({"type":"path","waypoints":[pos(src),pos(tgt)],"width_m":10.0,"depth_m":1.0})
    apply(fix, "path fixes (wide ramps)")
    print("  re-check after fixes:")
    for src,tgt,kind in list(failed):
        r = query_scene(state, [{"type":"walkable_path","start":pos(src),"end":pos(tgt)}])[0]
        print(f"    {src} -> {tgt}: exists={r.get('exists')}")

# save modifications for Blender replay
with open(os.path.join(OUT,"modifications.json"),"w") as f:
    json.dump(all_mods, f, indent=2)
print(f"\nsaved modifications.json ({len(all_mods)} ops)")

# ------------------------------------------------------------------
# Step 5b: export game package
# ------------------------------------------------------------------
print("\n=== Step 5b: export_game_package ===")
export_game_package(state, OUT)

# ------------------------------------------------------------------
# Step 5c: terrain_meta.json
# ------------------------------------------------------------------
H,W = state.terrain.data.shape
meta = {
  "resolution":[int(W),int(H)],
  "world_size_m":instruction["world_size_m"],
  "height_range_m":[float(state.terrain.data.min()), float(state.terrain.data.max())],
  "seed":instruction["seed"],
  "sea_level_m":0.0,
  "landmarks_count":len(LM),
  "voronoi_cells":instruction["voronoi_cells"],
}
with open(os.path.join(OUT,"terrain_meta.json"),"w") as f:
    json.dump(meta, f, indent=2)
print("terrain_meta:", json.dumps(meta))

# ------------------------------------------------------------------
# Step 5d: EXR maps
# ------------------------------------------------------------------
import imageio.v2 as imageio
def save_exr(arr, name):
    a = np.nan_to_num(np.asarray(arr, dtype=np.float32), nan=0.0)
    p = os.path.join(OUT, name)
    imageio.imwrite(p, a, format="EXR-FI")
    print(f"  {name}: shape={a.shape} size={os.path.getsize(p)}")

# Bake final terrain array so Phase B (Blender / Windows python) can rebuild a
# SceneState WITHOUT the Linux-only FFI .so files (which build_scene needs).
np.save(os.path.join(OUT, "terrain_baked.npy"), state.terrain.data.astype(np.float32))
wm = state.water_map
if wm is not None:
    np.save(os.path.join(OUT, "water_baked.npy"), np.asarray(wm, dtype=np.float32))
print("saved terrain_baked.npy", state.terrain.data.shape)

print("\n=== Step 5d: EXR maps ===")
save_exr(state.terrain.data, "heightmap.exr")

# flow accumulation via the analysis module (context has no flow attr directly)
from pcg_primitives.terrain_primitives.analysis import compute_flow_accumulation
flow = compute_flow_accumulation(state.terrain)
save_exr(flow, "flow_map.exr")

# wear / deposition: run one final hydraulic pass capturing before/after maps,
# so the analysis maps reflect real erosion on the finished terrain.
from pcg_primitives.terrain_primitives.erosion import hydraulic
_, ero_maps = hydraulic(state.terrain, iterations=20000, return_maps=True)
wear = np.asarray(ero_maps.get("wear"), dtype=np.float32)
dep  = np.asarray(ero_maps.get("deposition"), dtype=np.float32)
save_exr(np.clip(wear, 0, None), "wear_map.exr")
save_exr(np.clip(dep,  0, None), "deposition_map.exr")

print("\n=== PHASE A DONE ===")
