# Stage 7a: Asset Manifest

## Context

You have the scene descriptions from the previous step:
- `{{ARTIFACT_DIR}}/scene_descriptions.json`
- `{{ARTIFACT_DIR}}/landmark_layouts.json`
- `{{ARTIFACT_DIR}}/game_intention.md`

## Task

Create `{{ARTIFACT_DIR}}/asset_manifest.json` — a categorized inventory of all unique assets needed for the game, derived from the objects listed in scene_descriptions.json.

### Process

1. Read all `objects` entries across all 58 spaces in scene_descriptions.json
2. De-duplicate: objects with the same name/type across spaces → single asset entry
3. Categorize each asset into one of the standard categories
4. Count total instances (how many times each asset appears across all spaces)
5. Assign production metadata (estimated poly budget, material count, LOD needs)

### Structure

```json
{
  "metadata": {
    "stage": "asset_manifest",
    "total_unique_assets": 0,
    "total_instances": 0,
    "categories": {}
  },
  "categories": {
    "architecture": {
      "count": 0,
      "total_instances": 0,
      "assets": [
        {
          "id": "snake_case_id",
          "name": "Display Name",
          "description": "Brief visual/functional description",
          "source_spaces": ["space_id_1", "space_id_2"],
          "instance_count": 5,
          "estimated_triangles": 5000,
          "materials": 2,
          "lod_levels": 3,
          "tags": ["static", "large", "modular"]
        }
      ]
    },
    "props_decorative": { ... },
    "props_interactive": { ... },
    "furniture": { ... },
    "lighting": { ... },
    "npcs": { ... },
    "environmental": { ... },
    "terrain_features": { ... },
    "vegetation": { ... },
    "water_effects": { ... }
  }
}
```

### Category Definitions

- **architecture**: Structural elements (walls, floors, ceilings, arches, columns, bridges, towers)
- **props_decorative**: Non-interactive visual props (barrels, crates, statues, paintings, rugs)
- **props_interactive**: Objects players can interact with (doors, levers, chests, breakables)
- **furniture**: Chairs, tables, beds, shelves, workbenches
- **lighting**: Light sources (torches, braziers, lanterns, candles, bioluminescent sources)
- **npcs**: Character models (named NPCs + generic background characters)
- **environmental**: Natural elements (rocks, coral, crystals, ice formations)
- **terrain_features**: Ground-level elements (paths, stairs, ramps, platforms)
- **vegetation**: Plants (trees, moss, kelp, vines, grass patches)
- **water_effects**: Water-related (pools, fountains, waterfalls, puddles, drips)

### Requirements

- Every object from scene_descriptions.json must appear in exactly one category
- IDs must be unique and use snake_case
- Estimated triangles should follow these guidelines:
  - Small prop: 200-1000
  - Medium prop: 1000-5000
  - Large prop/furniture: 3000-10000
  - Architecture module: 3000-8000
  - Hero piece: 10000-25000
  - Character: 5000-30000
- Count total instances accurately (one object appearing in 5 spaces = 5 instances)
