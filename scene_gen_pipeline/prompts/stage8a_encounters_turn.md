# Stage 8a: Encounter Specifications

## Context

You have the game systems and spatial data:
- `{{ARTIFACT_DIR}}/raw_game_topology.json`
- `{{ARTIFACT_DIR}}/fulfilled_game_topology.json`
- `{{ARTIFACT_DIR}}/game_intention.md`
- `{{ARTIFACT_DIR}}/scene_descriptions.json`
- `{{ARTIFACT_DIR}}/landmark_layouts.json`

## Task

Create `{{ARTIFACT_DIR}}/encounter_specifications.json` — detailed combat and challenge encounter designs for all gameplay encounters identified in the topology.

### Process

1. Read raw_game_topology.json — identify all nodes with combat or challenge content
2. Read game_intention.md — reference enemy types, player abilities, difficulty curve
3. For each encounter: define phases, enemies, mechanics, victory conditions, and rewards
4. Ensure difficulty escalation across the critical path
5. Ensure each encounter teaches or tests specific mechanics

### Structure

```json
{
  "metadata": {
    "stage": "encounter_specifications",
    "total_encounters": 0,
    "total_phases": 0,
    "estimated_combat_minutes": 0
  },
  "encounters": [
    {
      "encounter_id": "drowned_wall_tutorial",
      "topology_node": "node_id_from_topology",
      "name": "Defense of the Drowned Wall",
      "type": "combat_tutorial",
      "region": "reef_fortresses",
      "space_id": "rf_drowned_wall",
      "difficulty": "tutorial",
      "duration_minutes": 5,
      "narrative_context": "First Choir attack during game opening. Vesna's watch-partner Pell is taken.",
      "objectives": ["Survive the attack", "Learn basic combat"],
      "enemies": [
        {
          "type": "clinger",
          "count": 4,
          "behavior_override": "tutorial_passive (longer approach time, telegraph 2x duration)",
          "spawn_method": "climb_over_wall"
        }
      ],
      "mechanics_introduced": ["light_attack", "lock_on", "dodge_roll"],
      "environment_hazards": [],
      "phase_structure": [
        {
          "phase": 1,
          "name": "First Contact",
          "trigger": "encounter_start",
          "enemies_active": ["clinger x3"],
          "end_condition": "all_enemies_dead",
          "notes": "Slow approach, extended telegraphs. Teaching phase."
        },
        {
          "phase": 2,
          "name": "Ambush From Above",
          "trigger": "phase_1_complete",
          "enemies_active": ["clinger x1 (drop from above)"],
          "end_condition": "enemy_dead",
          "notes": "Teaches dodge timing via forced reaction."
        }
      ],
      "victory_reward": {
        "narrative": "Path to salt stores opens",
        "items": [],
        "fsm_variable": null
      },
      "design_notes": "First combat. Must be survivable on first attempt by most players. Deaths should feel like learning, not punishment."
    }
  ]
}
```

### Encounter Types

- **combat_tutorial**: First encounters. Extended telegraphs, reduced damage, clear teaching purpose.
- **combat_traversal**: Fighting while navigating (bridge + wind + shrikes). Environmental pressure.
- **combat_boss_dialogue**: Ysolde-style. Combat is verbal — Choir surges between choices.
- **combat_boss_melee**: Traditional boss fight with phase structure.
- **puzzle**: Environmental puzzle (light refraction, etc.). No combat.
- **stealth_traversal**: Avoiding detection (Lantern-Drowned patrols). Tension without direct combat.
- **defense**: Hold position against waves (Bridgeway Defense).

### Difficulty Curve

- Tutorial encounters: 1 enemy type, 1 mechanic, cannot fail lethally
- Early encounters: 1-2 enemy types, 2-3 mechanics, death possible but forgiving checkpoints
- Mid-game encounters: 2-3 enemy types, environmental hazards, resource pressure
- Late encounters: All mechanics active, multiple simultaneous threats, tight resource budgets
- Boss encounters: Unique mechanics per boss, phase structure, highest mechanical demand

### Requirements

- Every topology node with combat/challenge content must have an encounter
- Each encounter must specify: what it teaches, what it tests, and what reward it gives
- Phase structure must have clear triggers and end conditions
- Enemy counts should be specific (not "several" — exact numbers)
- Duration estimates should be realistic for standard difficulty
