# Stage 7b: Prop Placement (3D Positions)

## Context

You have the asset manifest and spatial data from previous steps:
- `{{ARTIFACT_DIR}}/asset_manifest.json`
- `{{ARTIFACT_DIR}}/scene_descriptions.json`
- `{{ARTIFACT_DIR}}/landmark_layouts.json`

## Task

Create `{{ARTIFACT_DIR}}/prop_placement.json` — assign concrete 3D positions to every object in every space, transforming the text-based position hints from scene_descriptions into actual coordinates.

### Process

1. For each space in scene_descriptions.json, read the `objects` array
2. Parse the `position` text hint (e.g., "Arranged in two rows of 3, flanking the central aisle")
3. Using the space dimensions from landmark_layouts.json, compute actual (x, y, z) positions
4. Assign rotation (y-axis degrees) based on context (facing doors, aligned with walls, etc.)
5. Reference the asset_manifest.json ID for each placed object

### Coordinate Convention

- Origin (0, 0, 0) = center of each space's floor
- X = left/right (positive = right when facing the space's primary entrance)
- Y = up (0 = floor level)
- Z = forward/back (positive = toward primary entrance)
- All coordinates in meters, relative to the space center

### Structure

```json
{
  "metadata": {
    "stage": "prop_placement",
    "coordinate_system": "per-space local, Y-up, meters",
    "total_placed_objects": 0
  },
  "spaces": [
    {
      "space_id": "rf_drowned_wall",
      "landmark_id": "reef_fortresses",
      "name": "The Drowned Wall",
      "dimensions": {"width": 25, "length": 40, "height": 8},
      "objects": [
        {
          "asset_id": "harpoon_ballista",
          "name": "Harpoon Ballista",
          "position": {"x": -8.0, "y": 0.0, "z": 15.0},
          "rotation_y": 0,
          "scale": 1.0,
          "instance_index": 1,
          "placement_notes": "Facing outward (north) toward the sea, mounted on rampart edge"
        }
      ]
    }
  ]
}
```

### Placement Rules

1. **Wall-mounted objects**: Position at x or z = ±(dimension/2 - 0.5m), facing inward
2. **Center-line objects**: Position at x = 0, distributed along z-axis
3. **Rows/grids**: Use even spacing with calculated intervals
4. **Clustered objects**: Group within a 2-3m radius with slight randomization
5. **Functional placement**: Doors at walls connecting to other spaces, light sources at regular intervals, seating near tables
6. **Y-axis**: Floor objects at y=0, wall-mounted at y=1.5-2.0, ceiling-hung at y=(height-0.5)
7. **Scale**: Default 1.0 unless the description specifies size variation

### Requirements

- Every object from scene_descriptions.json must have a placement entry
- No two objects at the same position (minimum 0.5m separation)
- Objects must be within space boundaries (position < dimension/2)
- Rotation should be logical (furniture facing center, defenses facing outward, etc.)
