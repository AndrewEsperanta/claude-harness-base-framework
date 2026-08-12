# Stage 2: Game Intention Analysis

## Context

Read the following artifacts from Stage 1:
- `{{ARTIFACT_DIR}}/world_lore.md`
- `{{ARTIFACT_DIR}}/regions.md`
- `{{ARTIFACT_DIR}}/story.md`

## Task

Produce a comprehensive Game Intention document at `{{ARTIFACT_DIR}}/game_intention.md` that translates the narrative world into concrete game design parameters. Address the following in order:

### 1. Protagonist 3C Parameters

- **Identity**: Who is the protagonist? Name, role, species/race, background.
- **Physical Parameters**:
  - Height (meters)
  - Shoulder width / collision capsule radius (meters)
  - Base walk speed (m/s)
  - Base run speed (m/s)
  - Jump height (meters)
  - Any special traversal abilities (climbing, swimming, flying, teleporting, etc.)
- **Basic Action Set**: What can the protagonist DO? (attack types, dodge, block, interact, cast, etc.)

### 2. Game Start and End

- **Starting Point**: Exact region and circumstances where the game begins.
- **Final Objective**: What the player must accomplish to reach the ending.
- **Victory Condition**: What state/event triggers the ending sequence.

### 3. Key Game Elements

- **Major NPCs**: For each, list: name, role (ally/enemy/neutral), home region, function in gameplay (merchant, quest-giver, boss, companion, etc.)
- **Major Landmarks**: For each region, what is its gameplay function? (hub, combat zone, puzzle area, traversal challenge, boss arena, safe zone, etc.)
- **Important Props/Items**: Key objects the player must find, use, or interact with. Include quest items, keys, weapons, and plot-critical objects.

### 4. Gameplay Segment Design

Map the story's chapters onto a sequence of gameplay segments. For each segment:
- Region where it takes place
- Gameplay type (exploration, combat encounter, boss fight, puzzle, dialogue/cutscene, traversal challenge)
- Key objectives
- Transitions to next segment (how does the player move to the next area?)

## Output

Write `{{ARTIFACT_DIR}}/game_intention.md`. Write in segments if needed.
