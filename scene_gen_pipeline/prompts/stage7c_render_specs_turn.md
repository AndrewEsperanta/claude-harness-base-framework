# Stage 7c: Render Specifications

## Context

You have the scene descriptions and visual context:
- `{{ARTIFACT_DIR}}/scene_descriptions.json`
- `{{ARTIFACT_DIR}}/outdoor_scene_graph.json`
- `{{ARTIFACT_DIR}}/fulfilled_game_topology.json`

## Task

Create `{{ARTIFACT_DIR}}/render_specifications.json` — per-space lighting, atmosphere, and material specifications that define how each space looks at runtime.

### Structure

```json
{
  "metadata": {
    "stage": "render_specifications",
    "total_spaces": 58
  },
  "spaces": {
    "rf_drowned_wall": {
      "name": "The Drowned Wall",
      "lighting": {
        "type": "mixed",
        "natural_sources": [
          {
            "type": "overcast_sky",
            "direction": "above",
            "color_rgb": [180, 180, 190],
            "intensity": 0.6,
            "notes": "Grey overcast, no direct sun"
          }
        ],
        "artificial_sources": [
          {
            "type": "point_light",
            "name": "Tallow brazier",
            "color_rgb": [232, 125, 62],
            "intensity": 0.8,
            "range_m": 6.0,
            "count": 3,
            "flicker": true,
            "notes": "Warm orange watch-fires"
          }
        ]
      },
      "atmosphere": {
        "fog_density": 0.03,
        "fog_color_rgb": [138, 138, 142],
        "particle_effects": ["sea_spray", "smoke_wisps"],
        "ambient_sound_key": "coastal_wind_with_waves",
        "temperature_feel": "cold_damp"
      },
      "materials_dominant": ["salt_stained_timber", "corroded_iron", "wet_stone"],
      "color_palette": {
        "primary": "#4A3B2F",
        "secondary": "#8B6F47",
        "accent": "#E87D3E"
      },
      "mood": "Grim vigilance. Orange firelight against grey sea."
    }
  }
}
```

### Lighting Guidelines

- **Outdoor coastal**: Overcast grey sky (RGB 170-190), no direct sun, intensity 0.5-0.7
- **Outdoor highland**: Slightly brighter grey (RGB 180-200), occasional breaks, intensity 0.6-0.8
- **Indoor with windows**: Reduced outdoor light (intensity × 0.3-0.5) plus artificial sources
- **Underground**: No natural light. Only artificial (fire, crystal luminescence, bioluminescence)
- **Underwater**: No standard lighting. Caustics from above, bioluminescence from organisms

### Atmosphere Guidelines

- **Fog density**: 0.0 (clear) to 0.15 (nearly opaque). Most spaces 0.02-0.06.
- **Temperature feel**: cold_damp, cold_dry, mild_damp, warm_interior, freezing
- **Particle effects**: Choose from [sea_spray, rain_light, dust_motes, embers, snow_light, salt_crystals, bioluminescent_motes, underwater_silt, smoke_wisps, fog_wisps]

### Requirements

- Every space in scene_descriptions.json must have a render specification
- RGB values 0-255
- Intensity values 0.0-1.0
- Fog density 0.0-0.15
- Materials should reference the space's scene_description and spatial_properties
- Mood is a single sentence capturing the visual/emotional target
