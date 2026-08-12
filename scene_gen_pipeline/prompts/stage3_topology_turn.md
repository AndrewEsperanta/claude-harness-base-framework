# Stage 3: Raw Game Topology Design

## Context

Read the following artifacts:
- `{{ARTIFACT_DIR}}/world_lore.md`
- `{{ARTIFACT_DIR}}/regions.md`
- `{{ARTIFACT_DIR}}/story.md`
- `{{ARTIFACT_DIR}}/game_intention.md`

## Graph Primitives Library

A Python library is available for graph validation. To use it in your verification scripts:

```python
import sys
sys.path.insert(0, "{{GRAPH_PRIMITIVES_DIR}}")
from graph_primitives import (
    Graph, run_and_report, standard_topology_checks,
    fsm_reachable, find_isolated_nodes, shortest_path
)
```

Key functions:
- `Graph.from_json(path)` — load your topology
- `standard_topology_checks()` — returns checks for: spawn/end exist, no isolated nodes, FSM reachability
- `run_and_report(graph, checks)` — runs all checks, prints feedback
- `fsm_reachable(graph, start, end)` — tests if end is reachable considering variable state
- `find_isolated_nodes(graph)` — finds nodes with no edges
- You may also create custom assertion functions if needed (save them in `{{ARTIFACT_DIR}}/`)

## Task

### Step 1: Design the Game Topology

Based on the game intention's gameplay segments, design a directed graph and save it as `{{ARTIFACT_DIR}}/raw_game_topology.json`.

Structure:
```json
{
  "variables": [
    {"name": "has_key", "value_type": "bool", "initial_value": false, "description": "Player obtained the dungeon key"}
  ],
  "nodes": [
    {"id": "start_village", "type": "start", "region": "Ashford Village", "operations": [], "description": "Game begins here"}
  ],
  "edges": [
    {"source": "start_village", "target": "forest_path", "condition": null},
    {"source": "locked_door", "target": "throne_room", "condition": {"variable": "has_key", "op": "==", "value": true}}
  ]
}
```

Design Guidelines:
- Map each gameplay segment from game_intention to one or more nodes
- Use variables to gate progression (keys, defeated bosses, completed quests)
- Ensure the critical path from start to end is completable
- Side content should branch and rejoin without blocking the main path
- Mark one node as type "start" (with is_spawn: true in properties) and one as type "end" (with is_end: true)

### Step 2: Verify

Write `{{ARTIFACT_DIR}}/verify_topology.py`:
```python
import sys
sys.path.insert(0, "{{GRAPH_PRIMITIVES_DIR}}")
from graph_primitives import Graph, run_and_report, standard_topology_checks

graph = Graph.from_json("{{ARTIFACT_DIR}}/raw_game_topology.json")
run_and_report(graph, standard_topology_checks())
```

Run it. If issues are reported, fix `raw_game_topology.json` and re-run. Up to {{MAX_FIX_LOOPS}} fix iterations.

### Step 3: Additional Assertions (Optional)

Based on the specific game design, write and run additional assertions. For example:
- All regions from the story must appear in at least one node
- Boss nodes should only be reachable after collecting required items
- The critical path should visit regions in a sensible narrative order

If you need primitives not in the library, create them in `{{ARTIFACT_DIR}}/custom_primitives.py`.

## Output

`{{ARTIFACT_DIR}}/raw_game_topology.json`
