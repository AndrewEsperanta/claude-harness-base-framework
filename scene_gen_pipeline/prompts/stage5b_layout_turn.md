# Stage 5b: Per-Landmark Inner Layout Scene Graphs

## Context

You have the outdoor scene graph from the previous step. Also reference:
- `{{ARTIFACT_DIR}}/fulfilled_game_topology.json`
- `{{ARTIFACT_DIR}}/game_intention.md`

## Task

Create `{{ARTIFACT_DIR}}/landmark_layouts.json` — for each landmark in the outdoor scene graph, define its internal spatial structure.

### Structure

```json
{
  "landmarks": {
    "landmark_id": {
      "name": "Human Name",
      "description": "Expanded description of this landmark (architecture, scale, style, purpose, condition, orientation — be very detailed, 100+ words)",
      "estimated_dimensions": {"width_m": 200, "depth_m": 150, "height_m": 30},
      "spaces": [
        {
          "id": "space_id",
          "name": "Main Hall",
          "type": "room/corridor/platform/open_area/entrance/courtyard",
          "is_outside": false,
          "connect_with_outside": false,
          "estimated_size": {"width_m": 20, "depth_m": 30, "height_m": 8},
          "description": "Brief description of this space"
        }
      ],
      "connections": [
        {
          "source": "space_a",
          "target": "space_b",
          "type": "doorway/passage/stairs/ladder/elevator/open/bridge/tunnel",
          "bidirectional": true,
          "spatial_relationship": "space_b is directly above space_a",
          "description": "A worn stone staircase spiraling upward"
        }
      ]
    }
  }
}
```

### Rules

1. **Outside nodes**: For each connection edge in the outdoor scene graph that connects TO this landmark, create a space with `"is_outside": true`. These represent the arrival points from other landmarks.

2. **Connect-with-Outside nodes**: At least one non-outside space must have `"connect_with_outside": true`. These are the "entrances" — interior spaces directly accessible from outside.

3. **Entrance linking**: Every `is_outside` space must connect (via a connection) to at least one `connect_with_outside` space. And vice versa.

4. **No isolated spaces**: Every space must have at least one connection to another space.

5. **Internal reachability**: From any `connect_with_outside` space, all other non-outside spaces must be reachable (treating connections as undirected).

6. **Complexity scaling**: Important landmarks (boss areas, hubs, major plot locations) should have 5-10 spaces. Minor waypoints can have 2-4.

### Per-Landmark Workflow

For each landmark:
1. Write a detailed description of the landmark itself (architecture, layout philosophy, condition)
2. Identify the outside connection points
3. Design the internal space network
4. Create connections between spaces with spatial relationships

### Verification

Write and run `{{ARTIFACT_DIR}}/verify_layouts.py`:

```python
import sys
sys.path.insert(0, "{{GRAPH_PRIMITIVES_DIR}}")
from graph_primitives import Graph, run_and_report, standard_layout_checks

import json
data = json.loads(open("{{ARTIFACT_DIR}}/landmark_layouts.json").read())

all_errors = []
for landmark_id, landmark_data in data["landmarks"].items():
    # Convert to Graph format for checking
    nodes_list = [{"id": s["id"], "type": s["type"], "is_outside": s.get("is_outside", False), "connect_with_outside": s.get("connect_with_outside", False)} for s in landmark_data["spaces"]]
    edges_list = []
    for c in landmark_data["connections"]:
        edges_list.append({"source": c["source"], "target": c["target"], "type": c["type"]})
        if c.get("bidirectional", True):
            edges_list.append({"source": c["target"], "target": c["source"], "type": c["type"]})
    
    graph = Graph.from_dict({"nodes": nodes_list, "edges": edges_list, "variables": []})
    passed, errors = run_checks(graph, standard_layout_checks())
    if errors:
        all_errors.extend([f"[{landmark_id}] {e}" for e in errors])

if all_errors:
    print(f"FAILED — {len(all_errors)} issues:")
    for e in all_errors:
        print(f"  - {e}")
else:
    print("ALL CHECKS PASSED.")
```

Fix and re-verify up to {{MAX_FIX_LOOPS}} times.

## Output

`{{ARTIFACT_DIR}}/landmark_layouts.json`

Write in segments — process landmarks one by one or in small batches.
