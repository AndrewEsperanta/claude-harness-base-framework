# Stage 8b: NPC Dialogue Specifications

## Context

You have the narrative and progression data:
- `{{ARTIFACT_DIR}}/game_intention.md`
- `{{ARTIFACT_DIR}}/raw_game_topology.json`
- `{{ARTIFACT_DIR}}/story.md`
- `{{ARTIFACT_DIR}}/scene_descriptions.json`

## Task

Create `{{ARTIFACT_DIR}}/npc_dialogue_specifications.json` — complete dialogue trees for all named NPCs, with branching choices, conditions, and emotional beats.

### Process

1. Read game_intention.md — identify all named NPCs, their roles, and locations
2. Read raw_game_topology.json — identify which FSM variables are set by dialogue
3. Read story.md — understand emotional arcs and key narrative moments
4. For each NPC: design conversation trees with meaningful choices where appropriate
5. Ensure dialogue delivers exposition naturally (no info-dumps)

### Structure

```json
{
  "metadata": {
    "stage": "npc_dialogue_specifications",
    "total_npcs": 0,
    "total_conversations": 0,
    "total_nodes": 0
  },
  "npcs": [
    {
      "npc_id": "doran_vex",
      "name": "Doran Vex",
      "region": "reef_fortresses",
      "role": "Keel-Captain. Vesna's commander. Mission-giver.",
      "personality": "Gruff, direct, caring beneath the authority. Speaks in short sentences. Never wastes words.",
      "voice_direction": "Low baritone. Measured. The calm in the storm.",
      "conversations": [
        {
          "conversation_id": "vex_mission_briefing",
          "location": "rf_command_deck",
          "trigger": "player_reaches_command_deck AND NOT has_keel_token",
          "priority": "critical_path",
          "emotional_beat": "Authority and trust. He's sending her into danger because she's the best he has.",
          "nodes": [
            {
              "node_id": "vex_01",
              "speaker": "doran_vex",
              "text": "Pell's gone. You saw it. The Choir took him right off the wall.",
              "emotion": "controlled_grief",
              "next": "vex_02"
            },
            {
              "node_id": "vex_02",
              "speaker": "doran_vex",
              "text": "This surge is different. Stronger. Peakcrown needs to know.",
              "emotion": "urgency",
              "next": "vex_03"
            },
            {
              "node_id": "vex_03",
              "speaker": "doran_vex",
              "text": "Take the keel-token. Cross the channels, the Span. Reach the Highland Court.",
              "emotion": "command",
              "actions": ["give_item:keel_token"],
              "next": "vex_choice_01"
            },
            {
              "node_id": "vex_choice_01",
              "speaker": "vesna",
              "type": "choice",
              "options": [
                {
                  "text": "I'll go. Halden's still here — keep him away from the water.",
                  "next": "vex_04a",
                  "emotion": "determination"
                },
                {
                  "text": "Why me? Send someone with less to lose.",
                  "next": "vex_04b",
                  "emotion": "reluctance"
                }
              ]
            },
            {
              "node_id": "vex_04a",
              "speaker": "doran_vex",
              "text": "Halden stays in the salt stores. I'll watch him. Now go.",
              "emotion": "reassurance",
              "actions": ["set_variable:has_keel_token:true"],
              "next": null
            },
            {
              "node_id": "vex_04b",
              "speaker": "doran_vex",
              "text": "Because you're the only one who can resist the channels and fight what's on the other side. You know that.",
              "emotion": "honest",
              "next": "vex_04a"
            }
          ]
        }
      ]
    }
  ]
}
```

### Dialogue Design Principles

1. **No info-dumps**: Break exposition across multiple conversations and NPCs
2. **Character voice**: Each NPC has a distinct speech pattern (short/long sentences, vocabulary level, verbal tics)
3. **Meaningful choices**: When a choice exists, it should reveal character or have narrative consequence (even if minor)
4. **Brevity**: Average conversation 5-10 nodes. Maximum 15 for critical story moments.
5. **Diegetic exposition**: NPCs tell the player things they would naturally say in that situation — not things only the player needs to know
6. **Emotional direction**: Every node has an emotion tag for voice acting direction
7. **Actions**: Nodes can trigger game actions (give_item, set_variable, open_path, trigger_cinematic)

### Requirements

- Every named NPC from game_intention.md must have at least one conversation
- Critical path conversations must set appropriate FSM variables
- All conversations must have a location (valid space_id from scene_descriptions)
- Trigger conditions must reference valid FSM variables from raw_game_topology.json
- Total word count across all dialogue: aim for 3000-5000 words (tight, no filler)
