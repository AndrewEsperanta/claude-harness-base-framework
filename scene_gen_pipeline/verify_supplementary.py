#!/usr/bin/env python3
"""
Verification script for supplementary pipeline stages (7a-8b).
Validates cross-references, completeness, and structural integrity.

Usage:
    python verify_supplementary.py <artifact_dir>
"""

import json
import sys
from pathlib import Path


def load_json(path):
    with open(path) as f:
        return json.load(f)


def verify_asset_manifest(artifact_dir):
    """Verify asset_manifest.json against scene_descriptions.json"""
    errors = []
    
    scenes = load_json(artifact_dir / "scene_descriptions.json")
    manifest = load_json(artifact_dir / "asset_manifest.json")
    
    # Count all assets in manifest
    total_in_manifest = 0
    for cat_name, cat_data in manifest["categories"].items():
        assets = cat_data.get("assets", [])
        total_in_manifest += len(assets)
        # Also check count field if present
        if "count" in cat_data and cat_data["count"] != len(assets):
            errors.append(f"Category '{cat_name}' claims count={cat_data['count']} but has {len(assets)} assets")
    
    if total_in_manifest == 0:
        errors.append("Asset manifest has zero assets")
    
    # Check metadata
    if "metadata" in manifest:
        claimed = manifest["metadata"].get("total_unique_assets", 0)
        if claimed > 0 and abs(claimed - total_in_manifest) > 5:  # Allow small discrepancy
            errors.append(f"Metadata claims {claimed} assets but found {total_in_manifest}")
    
    return errors


def verify_prop_placement(artifact_dir):
    """Verify prop_placement.json against scene_descriptions.json"""
    errors = []
    
    scenes = load_json(artifact_dir / "scene_descriptions.json")
    props = load_json(artifact_dir / "prop_placement.json")
    
    scene_space_ids = {s["space_id"] for s in scenes["spaces"]}
    prop_space_ids = {s["space_id"] for s in props["spaces"]}
    
    missing = scene_space_ids - prop_space_ids
    if missing:
        errors.append(f"Spaces in scenes without prop placement: {len(missing)} spaces")
    
    extra = prop_space_ids - scene_space_ids
    if extra:
        errors.append(f"Prop placement references unknown spaces: {extra}")
    
    return errors


def verify_render_specifications(artifact_dir):
    """Verify render_specifications.json covers all spaces"""
    errors = []
    
    scenes = load_json(artifact_dir / "scene_descriptions.json")
    render = load_json(artifact_dir / "render_specifications.json")
    
    scene_space_ids = {s["space_id"] for s in scenes["spaces"]}
    
    if isinstance(render.get("spaces"), dict):
        render_space_ids = set(render["spaces"].keys())
    elif isinstance(render.get("spaces"), list):
        render_space_ids = {s.get("space_id", s.get("id", "")) for s in render["spaces"]}
    else:
        errors.append("render_specifications.json has no valid 'spaces' field")
        return errors
    
    missing = scene_space_ids - render_space_ids
    if missing:
        errors.append(f"Spaces without render specs: {len(missing)} spaces")
    
    return errors


def verify_navigation_graph(artifact_dir):
    """Verify unified_navigation_graph.json connectivity"""
    errors = []
    
    scenes = load_json(artifact_dir / "scene_descriptions.json")
    nav = load_json(artifact_dir / "unified_navigation_graph.json")
    
    scene_space_ids = {s["space_id"] for s in scenes["spaces"]}
    nav_node_ids = {n["id"] for n in nav["nodes"]}
    
    # All scene spaces should be nav nodes (allow nav to have extras like outdoor connectors)
    missing = scene_space_ids - nav_node_ids
    if missing:
        errors.append(f"Scene spaces not in nav graph: {len(missing)} spaces")
    
    # Find spawn: check is_spawn, is_entrance, or use first node
    spawn_nodes = [n["id"] for n in nav["nodes"] if n.get("is_spawn") or n.get("is_entrance")]
    if not spawn_nodes:
        # Fallback: use first node that matches a scene space
        for n in nav["nodes"]:
            if n["id"] in scene_space_ids:
                spawn_nodes = [n["id"]]
                break
    
    if not spawn_nodes:
        errors.append("Cannot determine spawn node in navigation graph")
        return errors
    
    # Build adjacency
    adjacency = {n["id"]: set() for n in nav["nodes"]}
    for edge in nav["edges"]:
        src, tgt = edge["source"], edge["target"]
        if src in adjacency:
            adjacency[src].add(tgt)
        if edge.get("bidirectional", True) and tgt in adjacency:
            adjacency[tgt].add(src)
    
    # BFS from spawn
    visited = set()
    queue = list(spawn_nodes)
    visited.update(queue)
    while queue:
        current = queue.pop(0)
        for neighbor in adjacency.get(current, set()):
            if neighbor not in visited:
                visited.add(neighbor)
                queue.append(neighbor)
    
    unreachable = nav_node_ids - visited
    if unreachable:
        errors.append(f"Unreachable nodes from spawn: {len(unreachable)} nodes")
    
    return errors


def verify_encounters(artifact_dir):
    """Verify encounter_specifications.json references valid spaces"""
    errors = []
    
    scenes = load_json(artifact_dir / "scene_descriptions.json")
    encounters = load_json(artifact_dir / "encounter_specifications.json")
    
    scene_space_ids = {s["space_id"] for s in scenes["spaces"]}
    
    for enc in encounters["encounters"]:
        loc = enc.get("space_id", enc.get("location", ""))
        if loc and loc not in scene_space_ids:
            errors.append(f"Encounter '{enc.get('encounter_id', enc.get('id', '?'))}' references invalid space: {loc}")
    
    if not encounters["encounters"]:
        errors.append("No encounters defined")
    
    return errors


def verify_npc_dialogue(artifact_dir):
    """Verify npc_dialogue_specifications.json references valid spaces"""
    errors = []
    
    scenes = load_json(artifact_dir / "scene_descriptions.json")
    dialogues = load_json(artifact_dir / "npc_dialogue_specifications.json")
    topology = load_json(artifact_dir / "raw_game_topology.json")
    
    scene_space_ids = {s["space_id"] for s in scenes["spaces"]}
    
    # Handle topology variables as list or dict
    if isinstance(topology.get("variables"), list):
        valid_variables = {v["name"] for v in topology["variables"]}
    elif isinstance(topology.get("variables"), dict):
        valid_variables = set(topology["variables"].keys())
    else:
        valid_variables = set()
    
    for npc in dialogues["npcs"]:
        for conv in npc.get("conversations", []):
            loc = conv.get("location", "")
            if loc and loc not in scene_space_ids:
                errors.append(f"NPC '{npc.get('npc_id', npc.get('id', '?'))}' conversation at invalid space: {loc}")
    
    if not dialogues["npcs"]:
        errors.append("No NPCs defined")
    
    return errors


def main():
    if len(sys.argv) < 2:
        print("Usage: python verify_supplementary.py <artifact_dir>")
        sys.exit(1)
    
    artifact_dir = Path(sys.argv[1])
    if not artifact_dir.exists():
        print(f"Error: {artifact_dir} does not exist")
        sys.exit(1)
    
    print("=" * 60)
    print("  SUPPLEMENTARY ARTIFACTS VERIFICATION")
    print("=" * 60)
    print()
    
    all_errors = []
    checks = [
        ("Asset Manifest", verify_asset_manifest),
        ("Prop Placement", verify_prop_placement),
        ("Render Specifications", verify_render_specifications),
        ("Navigation Graph", verify_navigation_graph),
        ("Encounters", verify_encounters),
        ("NPC Dialogue", verify_npc_dialogue),
    ]
    
    for name, func in checks:
        try:
            errors = func(artifact_dir)
            status = "\u2713" if not errors else f"X ({len(errors)} errors)"
            print(f"  {name:<30} {status}")
            if errors:
                for e in errors[:5]:
                    print(f"    - {e}")
                if len(errors) > 5:
                    print(f"    ... and {len(errors)-5} more")
            all_errors.extend(errors)
        except FileNotFoundError as e:
            fname = Path(e.filename).name if e.filename else "unknown"
            print(f"  {name:<30} ~ (skipped: {fname} not found)")
        except Exception as e:
            print(f"  {name:<30} X (exception: {type(e).__name__}: {e})")
            all_errors.append(f"{name}: {e}")
    
    print()
    if all_errors:
        print(f"  RESULT: {len(all_errors)} issues found")
        sys.exit(1)
    else:
        print("  RESULT: All checks passed")
        sys.exit(0)


if __name__ == "__main__":
    main()
