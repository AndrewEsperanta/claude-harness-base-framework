# Stage 5c: Per-Space Scene Descriptions

## Context

You have the outdoor scene graph and landmark layouts from previous steps. Also reference:
- `{{ARTIFACT_DIR}}/fulfilled_game_topology.json`

## Task

Create `{{ARTIFACT_DIR}}/scene_descriptions.json` — for each space node across all landmarks, generate a detailed scene description.

### Structure

```json
{
  "spaces": [
    {
      "space_id": "space_id",
      "landmark_id": "landmark_id",
      "name": "Main Hall",
      "design_reasoning": {
        "purpose": "What is this space designed for in gameplay?",
        "functional_needs": ["combat space", "multiple cover positions", "boss visibility"],
        "environmental_needs": ["dramatic lighting", "warm temperature", "echo acoustics"],
        "priority_order": ["cover positions", "dramatic lighting", "boss visibility", "warm temperature"]
      },
      "objects": [
        {
          "name": "Stone Pillar",
          "count": 6,
          "role": "cover/structural",
          "position": "Arranged in two rows of 3, flanking the central aisle",
          "description": "Massive carved stone pillars, 8m tall, with erosion marks and glowing runes at the base"
        }
      ],
      "scene_description": "A grand hall stretching 30 meters in length, its vaulted ceiling lost in shadow above. Six stone pillars carved with ancient runes line a central aisle of cracked marble, their surfaces pulsing with faint blue light. The far end rises into a raised platform where a corrupted throne sits wreathed in dark mist. Shattered stained-glass windows along the east wall admit shafts of grey light that cut through the dust-laden air. The floor is littered with debris from a collapsed balcony on the west side, creating uneven terrain and natural cover positions. The temperature drops noticeably near the throne, and a low hum resonates through the stonework.",
      "spatial_properties": {
        "floor_type": "cracked marble with debris",
        "ceiling_type": "vaulted stone, 12m high",
        "wall_type": "dressed stone blocks with stained glass windows",
        "elevation_changes": "Raised platform at north end (+1.5m), collapsed debris creating 0.5m bumps",
        "natural_light": "dim, filtered through broken windows",
        "artificial_light": "glowing runes on pillars, faint and blue"
      }
    }
  ]
}
```

### Per-Space Design Process

For each space node, think through (and record in `design_reasoning`):

1. **Purpose**: What is this space for in gameplay? (Boss fight arena, rest area, puzzle room, corridor connecting two areas, treasure vault, etc.)

2. **Functional Needs**: What must this space physically provide for its gameplay purpose?
   - Combat: cover, sight lines, flanking routes, elevation differences
   - Puzzle: interactable mechanisms, visual clues, containment
   - Traversal: clear paths, visual waypoints, optional shortcuts
   - Rest/Hub: seating, merchants, visual safety cues, warmth

3. **Environmental Needs**: What does the player need to feel here?
   - Lighting: can they see? Is it moody or clear?
   - Temperature: does it affect atmosphere?
   - Sound: what ambient sounds reinforce the mood?
   - Other: air quality, supernatural effects, etc.

4. **Priority Order**: Rank all needs by importance. Objects placed must satisfy higher-priority needs first.

5. **Object Placement**: List concrete objects that satisfy the needs. For each, specify:
   - What it is
   - How many
   - Its role (functional/decorative/structural/interactive)
   - Where exactly it sits in the space (absolute position: against wall, center, hanging from ceiling, etc.)
   - Physical description (materials, size, condition, visual details)

6. **Scene Description**: A 4-8 sentence vivid paragraph integrating everything above. Write as if describing to a 3D environment artist. Include spatial dimensions, materials, lighting, atmosphere, and notable details.

7. **Spatial Properties**: Key architectural facts (floor/ceiling/wall types, elevation, lighting sources).

### Consistency Rules

- Adjacent spaces (connected in the layout graph) should be spatially coherent — if room A is "above" room B, their descriptions should reflect this
- Match the landmark's overall architectural style and era
- Match the world lore's aesthetic for this region
- Match the fulfilled topology's scene_type, terrain, lighting, atmosphere

## Output

`{{ARTIFACT_DIR}}/scene_descriptions.json`

This will be very large. Write in batches — process 3-5 spaces per Write call. Start with the most important landmarks first (spawn area, boss areas, hubs).
