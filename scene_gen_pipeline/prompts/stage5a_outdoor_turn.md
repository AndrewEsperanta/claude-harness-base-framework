# Stage 5a: Outdoor Overall Scene Graph

## Context

Read the following artifacts:
- `{{ARTIFACT_DIR}}/fulfilled_game_topology.json`
- `{{ARTIFACT_DIR}}/regions.md`
- `{{ARTIFACT_DIR}}/game_intention.md`

## Task

Create `{{ARTIFACT_DIR}}/outdoor_scene_graph.json` — a spatial layout graph of the game world's major landmarks.

### Step 1: Determine World Scale

Based on the game's scope (number of regions, travel expectations, genre):
- Define `world_span`: {"width_m": X, "height_m": Y}
- This is the bounding box of the playable world **in meters**
- Follow the hard caps from the system prompt: 5-7 landmarks → max 2000×2000m, 8-12 → max 3000×2500m, etc.
- The span must be TIGHT: landmarks should fill at least 60% of it. If you place all landmarks and their bounding box is 1200×1000m, don't set span to 3000×3000m.
- After placing landmarks, compute the actual bounding box and set world_span to bbox × 1.2 (20% padding), capped at the hard limit.

### Step 2: Place Landmarks

For each major region/landmark, create a node:
```json
{
  "id": "region_id",
  "type": "landmark",
  "name": "Human-Readable Name",
  "position": {"x": 0.0, "y": 0.0, "z": 0.0},
  "terrain_type": "mountain/forest/desert/urban/coastal/underwater/etc.",
  "footprint": {"width_m": 200.0, "length_m": 150.0},
  "is_spawn": false,
  "is_end": false,
  "description": "Brief description of this landmark's visual identity from a distance"
}
```

Field definitions:
- `position.x`: East/West position in meters (must be within world_span)
- `position.z`: North/South position in meters (must be within world_span)
- `position.y`: Elevation in meters above sea level
- `footprint`: The landmark's bounding dimensions — describe freely based on the landmark's nature (a sprawling port town may be 400×300m, a lighthouse on a cliff 50×50m)

Constraint: Each landmark must have at least one other landmark within 200-600m (nearest neighbor distance).

Mark exactly one node with `"is_spawn": true` and one with `"is_end": true`.

### Step 3: Create Edges

For each pair of related landmarks, create appropriate edges:

**spatial_relationship** (required between all connected/visible pairs):
```json
{"source": "A", "target": "B", "type": "spatial_relationship", "description": "B is roughly 500m to the northeast of A, perched about 200m higher on a rocky promontory. The terrain between them is dense pine forest on a moderate uphill slope."}
```

Describe the spatial relationship as richly as possible: approximate distance, cardinal direction, relative elevation (higher/lower and roughly by how much), terrain character between them, any notable features along the way. This information drives terrain generation — the more spatial detail, the better.

**connection** (traversable paths):
```json
{"source": "A", "target": "B", "type": "connection", "path_type": "mountain trail", "description": "A winding trail through pine forests, crossing two rope bridges over a gorge. Roughly 600m of walking distance with a 150m elevation gain."}
```

**visibility** (sight lines):
```json
{"source": "A", "target": "B", "type": "visibility", "what_is_visible": "The fortress tower silhouetted against the sky", "conditions": "clear weather only"}
```

### Step 4: Verify

Write and run `{{ARTIFACT_DIR}}/verify_outdoor_scene.py`:

```python
import sys
sys.path.insert(0, "{{GRAPH_PRIMITIVES_DIR}}")
from graph_primitives import Graph, run_and_report, standard_outdoor_scene_checks

graph = Graph.from_json("{{ARTIFACT_DIR}}/outdoor_scene_graph.json")
run_and_report(graph, standard_outdoor_scene_checks())
```

Fix issues and re-verify up to {{MAX_FIX_LOOPS}} times.

## Output

`{{ARTIFACT_DIR}}/outdoor_scene_graph.json`
