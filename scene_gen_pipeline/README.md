# Scene Generation Pipeline

A 13-stage LLM-driven pipeline that transforms a one-page game world description into a complete, production-ready 3D action RPG design package. Built on the `claude-harness` framework.

```
Input: ~500 words of world/region description
Output: 65 files, ~18 MB of structured game design data
```

## Pipeline Architecture

```
NARRATIVE (Stages 1-2)
  story → intention

GAME SYSTEMS (Stages 3-4)
  raw_topology → fulfilled_topology

SPATIAL LAYOUT (Stages 5a-5c)
  outdoor_scene → landmark_layout → scene_description

SUPPLEMENTARY PRODUCTION (Stages 7a-7d)
  asset_manifest → prop_placement → render_specifications → navigation_graph

GAMEPLAY SYSTEMS (Stages 8a-8b)
  encounters → npc_dialogue
```

Terrain generation (Stage 6) runs as a separate Python script (`scripts_terrain_phaseA.py`) using procedural generation libraries rather than LLM inference.

## Running the Pipeline

```bash
# Full pipeline (all 13 LLM stages)
python scene_gen_pipeline/run.py --config scene_gen_pipeline/pipeline_full.yaml

# Specific case
python scene_gen_pipeline/run.py --config scene_gen_pipeline/pipeline_full.yaml --cases dark_medieval_06

# Dry run (renders prompts without API calls)
python scene_gen_pipeline/run.py --config scene_gen_pipeline/pipeline_full.yaml --dry-run

# Original 7-stage pipeline only (narrative through scene descriptions)
python scene_gen_pipeline/run.py --config scene_gen_pipeline/pipeline_stages1to5.yaml
```

## Stage Reference

| # | Stage | System Prompt | Turn Prompt | Output |
|---|-------|--------------|-------------|--------|
| 1 | story | stage1_story_system.md | stage1_story_turn.md | world_lore.md, regions.md, story.md |
| 2 | intention | stage2_intention_system.md | stage2_intention_turn.md | game_intention.md |
| 3 | raw_topology | stage3_topology_system.md | stage3_topology_turn.md | raw_game_topology.json |
| 4 | fulfilled_topology | stage4_fulfill_system.md | stage4_fulfill_turn.md | fulfilled_game_topology.json |
| 5a | outdoor_scene | stage5a_outdoor_system.md | stage5a_outdoor_turn.md | outdoor_scene_graph.json |
| 5b | landmark_layout | — | stage5b_layout_turn.md | landmark_layouts.json |
| 5c | scene_description | — | stage5c_description_turn.md | scene_descriptions.json |
| 7a | asset_manifest | stage7_supplementary_system.md | stage7a_asset_manifest_turn.md | asset_manifest.json |
| 7b | prop_placement | stage7_supplementary_system.md | stage7b_prop_placement_turn.md | prop_placement.json |
| 7c | render_specifications | stage7_supplementary_system.md | stage7c_render_specs_turn.md | render_specifications.json |
| 7d | navigation_graph | stage7_supplementary_system.md | stage7d_navigation_graph_turn.md | unified_navigation_graph.json |
| 8a | encounters | stage7_supplementary_system.md | stage8a_encounters_turn.md | encounter_specifications.json |
| 8b | npc_dialogue | stage7_supplementary_system.md | stage8b_dialogue_turn.md | npc_dialogue_specifications.json |

## Supplementary Artifacts

Beyond the 13 pipeline-generated artifacts, the full production package includes 29 supplementary design documents covering:

- Visual style, shaders, VFX, render specs
- Animation clips, physics, camera
- Audio design, music composition briefs
- Enemy AI state machines, encounter design
- NPC dialogue trees, localization strings
- Tutorial/onboarding, UI/HUD
- Performance budgets, save system, QA test plans
- Accessibility specifications
- Technical integration guide (loading order, coordinate conventions, events)
- Character visual design, cinematic storyboards
- World lore timeline

These are generated through extended LLM sessions guided by the stage 7-8 prompts and the established design context.

## Verification

```bash
# Validate supplementary artifacts (cross-references, connectivity, bounds)
python scene_gen_pipeline/verify_supplementary.py output/cases_v2/<case_id>/artifacts

# Checks performed:
#   1. Asset Manifest — category counts match scene descriptions
#   2. Prop Placement — all spaces covered, objects within bounds
#   3. Render Specifications — all spaces have lighting/atmosphere data
#   4. Navigation Graph — 100% reachable from spawn via BFS
#   5. Encounters — all space references valid
#   6. NPC Dialogue — all space and FSM variable references valid
```

Each case also includes per-artifact verification scripts in the artifacts directory:
- `verify_topology.py` — raw topology structure and connectivity
- `verify_topology_advanced.py` — dead ends, variable reachability, cycles
- `verify_outdoor_scene.py` — spatial constraints, landmark bounds
- `verify_layouts.py` — internal connectivity, space dimensions

## Input Format

Cases are plain text files in `game_description/<style>/case_NN.txt`:

```
WORLD: <TITLE>

OVERVIEW:
<~200 words describing the world, its central conflict, and the player's role>

MAJOR REGIONS:

1. <Region Name> — <Description>
2. <Region Name> — <Description>
...
```

See `game_description/dark_medieval/case_06.txt` for the reference input that produces the complete "Drowned Covenant" package.

## Output Structure

```
output/cases_v2/<case_id>/
├── run_metadata.json              # Pipeline execution record
├── session_id.txt                 # For conversation resume
├── *_system_prompt.md             # Rendered prompts (audit trail)
├── *_user_prompt.md
├── *_final.md                     # Agent responses
├── *_response.json                # Full CLI responses
└── artifacts/
    ├── master_index.json          # Package manifest + metrics
    ├── project_summary.json       # 5-minute executive overview
    ├── world_lore.md              # Stage 1
    ├── regions.md
    ├── story.md
    ├── game_intention.md          # Stage 2
    ├── raw_game_topology.json     # Stage 3
    ├── fulfilled_game_topology.json  # Stage 4
    ├── outdoor_scene_graph.json   # Stage 5a
    ├── landmark_layouts.json      # Stage 5b
    ├── scene_descriptions.json    # Stage 5c
    ├── asset_manifest.json        # Stage 7a
    ├── prop_placement.json        # Stage 7b
    ├── render_specifications.json # Stage 7c
    ├── unified_navigation_graph.json  # Stage 7d
    ├── encounter_specifications.json  # Stage 8a
    ├── npc_dialogue_specifications.json  # Stage 8b
    ├── <28 supplementary artifacts...>
    ├── verify_*.py                # Per-artifact verification
    └── terrain/                   # Stage 6 (procedural)
        ├── voronoi_segmentation.json
        ├── heightmap.raw
        ├── splatmap.raw
        └── <18 terrain data files>
```

## Design Principles

1. **Derive, don't invent** — Stages 7-8 extract production data from prior artifacts. They never add new gameplay elements, NPCs, or locations.
2. **Cross-reference everything** — Every ID traces back to a prior stage. Space IDs from landmark_layouts, node IDs from topology, NPC names from game_intention.
3. **Specificity over prose** — Concrete positions (4.2, 0.0, -7.1) not "near the wall". Exact counts, hex colors, millisecond timings.
4. **Completeness** — Every space in the layout gets render specs, nav nodes, and prop placements. No gaps.
5. **Verifiable** — Automated checks catch cross-reference errors, unreachable nodes, and missing coverage.

## Configuration

The pipeline uses `pipeline_full.yaml` for configuration:

```yaml
pipeline:
  name: "arpg-scene-generation-full"
  concurrency: 2
  output_dir: "output/cases_v2"

  executor:
    type: claude-code
    model: "claude-opus-4-8"
    effort: "max"
    bare: true
    dangerously_skip_permissions: true
    output_format: "json"

  stages:
    - name: story
      system_prompt: prompts/stage1_story_system.md
      turn_prompt: prompts/stage1_story_turn.md
      expected_artifacts:
        - world_lore.md
        - regions.md
        - story.md
    # ... (13 stages total)
```

## Available Game Styles

```
game_description/
├── ancient_egypt/       (10 cases)
├── chinese_xianxia/     (10 cases)
├── cthulhu_cosmic_horror/ (10 cases)
├── cyberpunk/           (10 cases)
├── dark_medieval/       (10 cases)  ← case_06 = The Drowned Covenant
├── greek_mythology/     (10 cases)
├── japanese_yokai/      (10 cases)
├── norse_mythology/     (10 cases)
├── post_apocalyptic/    (10 cases)
└── steampunk/           (10 cases)
```

100 total input cases across 10 art styles, each with English and Chinese variants.
