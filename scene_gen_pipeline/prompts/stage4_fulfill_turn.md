# Stage 4: Fulfilled Game Topology

## Context

Read the following artifacts:
- `{{ARTIFACT_DIR}}/game_intention.md`
- `{{ARTIFACT_DIR}}/raw_game_topology.json`
- `{{ARTIFACT_DIR}}/world_lore.md`
- `{{ARTIFACT_DIR}}/regions.md`
- `{{ARTIFACT_DIR}}/story.md`

## Task

Create `{{ARTIFACT_DIR}}/fulfilled_game_topology.json` by taking the raw topology and enriching it with detailed descriptive content. The graph structure (nodes, edges, variables, conditions, operations) stays EXACTLY the same. You are filling in rich metadata.

### For each Node, add/expand:

- `"description"`: 3-5 sentences describing what happens here narratively
- `"scene_type"`: "outdoor_open" / "outdoor_enclosed" / "indoor_large" / "indoor_small" / "underground" / "elevated" / "transitional"
- `"terrain"`: Terrain description (rocky cliff, grassy plain, marble floor, wooden boards, sand, water, etc.)
- `"architecture_style"`: If man-made structures exist, their style (gothic cathedral, rustic village, ancient temple, high-tech lab, etc.)
- `"lighting"`: Lighting conditions (bright sunlight, dim torchlight, bioluminescent glow, overcast, pitch dark, etc.)
- `"atmosphere"`: Mood and ambient details (oppressive silence, howling wind, distant chanting, dripping water, etc.)
- `"weather"`: If outdoor, weather conditions (clear, foggy, rainy, snowing, ash fall, etc.)
- `"key_objects"`: List of notable interactive or visual objects present in this space
- `"npcs_present"`: List of NPCs the player encounters here (with brief role note)
- `"gameplay_notes"`: What the player DOES here (fight waves of enemies, solve a lever puzzle, talk to NPC, navigate platforming section, etc.)

### For each Edge, add/expand:

- `"description"`: How the player physically traverses this connection (walks down a corridor, climbs a cliff, uses a teleporter, opens a gate, etc.)
- `"visual_cue"`: What the player SEES that tells them this path exists (glowing doorway, visible trail, distant landmark, NPC hint, etc.)
- `"travel_distance"`: Approximate in-game travel time or distance (short/medium/long)

### For each Variable, add/expand:

- `"description"`: What this variable represents in narrative terms (not just "has_key" but "Player obtained the Obsidian Key from the Warden's corpse")
- `"trigger_context"`: When/where this variable typically changes

### Alignment Check

After filling everything in, review:
1. Do combat-designated nodes have appropriately hostile environments?
2. Do puzzle nodes have described mechanisms/interactables?
3. Do hub/safe areas feel calm and populated?
4. Do boss arenas feel dramatic, enclosed, and cinematic?
5. Are region transitions geographically coherent?

If any misalignment found, adjust the descriptions (never the structure).

## Output

`{{ARTIFACT_DIR}}/fulfilled_game_topology.json`

Write in segments — this will be a large file. Write the JSON structure first, then fill nodes batch by batch.
