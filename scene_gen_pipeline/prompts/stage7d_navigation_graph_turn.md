# Stage 7d: Unified Navigation Graph

## Context

You have the spatial layout data:
- `{{ARTIFACT_DIR}}/landmark_layouts.json`
- `{{ARTIFACT_DIR}}/outdoor_scene_graph.json`
- `{{ARTIFACT_DIR}}/scene_descriptions.json`

## Task

Create `{{ARTIFACT_DIR}}/unified_navigation_graph.json` — a complete navigation graph connecting all spaces within and between landmarks. This defines where the player can walk, swim, climb, and travel by boat.

### Process

1. Read landmark_layouts.json — extract all spaces and their `connections` within each landmark
2. Read outdoor_scene_graph.json — extract inter-landmark connections (edges between landmark nodes)
3. Map each inter-landmark edge to specific space-to-space connections (which space in landmark A connects to which space in landmark B)
4. Build a unified graph of all 58 spaces as nodes with edges representing traversable paths

### Structure

```json
{
  "metadata": {
    "stage": "unified_navigation_graph",
    "total_nodes": 58,
    "total_edges": 0,
    "internal_edges": 0,
    "cross_landmark_edges": 0,
    "reachable_from_spawn": true
  },
  "nodes": [
    {
      "id": "rf_drowned_wall",
      "landmark_id": "reef_fortresses",
      "name": "The Drowned Wall",
      "is_spawn": true,
      "is_safe_zone": false,
      "has_merchant": false,
      "has_encounter": true,
      "traversal_type": "ground",
      "hazards": ["choir_proximity"],
      "tags": ["tutorial", "combat", "outdoor"]
    }
  ],
  "edges": [
    {
      "source": "rf_drowned_wall",
      "target": "rf_salt_stores",
      "type": "walk",
      "bidirectional": true,
      "distance_m": 15,
      "traversal_time_s": 8,
      "hazards": [],
      "requires": null,
      "notes": "Short corridor from wall to stores"
    },
    {
      "source": "rf_coral_shallows",
      "target": "bc_channel_entry",
      "type": "boat",
      "bidirectional": true,
      "distance_m": 200,
      "traversal_time_s": 60,
      "hazards": ["choir_water", "current"],
      "requires": "has_boat",
      "notes": "Cross-landmark boat connection: Coralkeep to Blackwater Channels"
    }
  ]
}
```

### Edge Types

- **walk**: Standard ground traversal (corridors, paths, open areas)
- **climb**: Vertical traversal via ladders or iron rungs (one-way up unless stated bidirectional)
- **boat**: Water traversal in skiff (always has choir_water hazard)
- **swim**: Underwater traversal (requires breath management)
- **stair**: Significant elevation change via stairs (slower than walk)
- **bridge**: Exposed crossing (may have wind hazard)
- **shaft**: Vertical connection via rope/pulley system

### Hazard Tags

- **choir_proximity**: Near water, choir meter fills
- **choir_water**: On water, choir meter fills faster
- **wind**: Lateral push force (Vharn Span)
- **current**: Water current affects boat movement
- **fall_risk**: Narrow path with lethal drop
- **underwater_breath**: Requires breath management
- **exposure_cold**: Cold damage accumulates (Caldera depths)
- **enemy_patrol**: Enemies may be present on this edge

### Requirements

- Every space from landmark_layouts.json must appear as a node
- Every connection from landmark_layouts.json must appear as an edge
- Every inter-landmark connection from outdoor_scene_graph.json must have a corresponding cross-landmark edge
- The graph must be fully connected (every node reachable from spawn via some path)
- Distance estimates should be consistent with space dimensions
- Traversal times: walk ~2m/s, climb ~1m/s, boat ~3-5m/s, swim ~2m/s
