# 05. Visual & 3D Specifications (Babylon.js v9 + Havok)

## 1. Visual Design Philosophy
Make every world unmistakably distinct within **1 second of loading** using **atmosphere, directional space lighting, PBR terrain materials, and dramatic emissive contrast** (warm glowing habitats and purple hydroponic LEDs standing out against stark alien dust, ice, or orange haze). Do NOT build flat untextured green/brown planes.

## 2. Babylon.js v9 + Havok Engine Initialization (`PlanetSceneManager.ts`)
- Use ES6 modular imports from `@babylonjs/core` (`^9.40.0`) and `@babylonjs/havok` (`^1.3.14`).
- Engine preference: Initialize `Engine` (WebGL2 universal compatibility, with optional `WebGPUEngine` flag if supported cleanly alongside Havok).
- Havok setup:

~~~ts
import HavokPhysics from "@babylonjs/havok";
import { HavokPlugin } from "@babylonjs/core/Physics/v2/Plugins/havokPlugin";
import { Vector3 } from "@babylonjs/core/Maths/math.vector";

const havokInstance = await HavokPhysics();
const havokPlugin = new HavokPlugin(true, havokInstance);
scene.enablePhysics(new Vector3(0, -worldConfig.physics.gravity_ms2, 0), havokPlugin);
~~~

- **Deterministic Terrain Sync:** Frontend heightmap PNG (`public/heightmaps/<heightmap_id>.png`) and Backend `128x128` numpy grid MUST originate from the exact same grayscale PNG asset (`200m x 200m` ground span, `minHeight = 0`, `maxHeight = worldConfig.visuals.max_elevation_m`) so AI Scout waypoints sit flush on the 3D surface.

## 3. World-by-World Visual Signatures

| World | Sky & Atmosphere | Lighting & Shadows | Terrain PBR Look | Signature "Wow" Detail |
| :--- | :--- | :--- | :--- | :--- |
| **Mars** | Butterscotch gradient sky dome + `FOGMODE_EXP2` dust haze | Warm dusty sun (`#FFE4C4`), crisp shadows | Rusty iron-oxide crater floor, high roughness (`0.92`) | Subtle blowing amber dust particle system |
| **The Moon** | Pitch-black starfield skybox, zero fog | Harsh pure-white sun (`#FFFFFF`), ink-black shadows | Pale grey regolith with crisp crater rims | Earth glowing in the black sky (`skybox_body: "EARTH"`) |
| **Titan** | Thick burnt-orange methane smog, dense exponential fog | Dim diffuse amber light (`intensity: 0.45`) | Dark hydrocarbon dunes + reflective smooth methane lake basins | Low-visibility atmospheric mist particles |
| **Venus (50 km Cloud Deck)** | Bright creamy-yellow upper clouds below, pale golden sky above | Strong bright sun (`#FFF3D1`) | Floating cloud-layer plane below an anchored aerostat deck | Hovering buoyant aerostat platform bobbing gently |
| **Europa** | Pitch-black starfield, zero fog | Cold crisp blue-white sun (`#DCEEFF`) | Glossy fractured water-ice (`roughness: 0.25`) with reddish-brown lineae cracks | Massive banded **Jupiter** looming on the horizon (`skybox_body: "JUPITER"`) |
| **NASA Exoplanets** | Auto-tinted by star `st_teff` + estimated atmosphere density | Blackbody starlight color + scaled solar intensity | Procedurally displaced crater/ridge heightmap seeded deterministically from `pl_name` | Live HUD badge showing real distance in light-years & host star type |

## 4. Rover & Modular Structure Assets
- **Rover:** Load NASA's public-domain `Mars 2020 Perseverance Rover.glb` (4.76 MB) if present in `/public/models/`, with an automatic clean low-poly 6-wheel rocker-bogie procedural fallback mesh so the app works even offline. Attach Havok rigid-body physics (`PhysicsAggregate`), forward headlights (`SpotLight`), and a smooth autopilot waypoint follower for AI Scout routes.
- **Modular Structures (`StructureFactory.ts`):** Clean, stylized geometric aerospace assemblies using PBR materials (`PBRMetallicRoughnessMaterial`) so they load instantaneously with zero multi-megabyte delays:
  - `pressurized_dome`: Geodesic translucent dome + metallic airlock collar + warm internal point light.
  - `hydroponic_bay`: Interior rack with glowing magenta-purple grow LEDs (`emissiveColor: #C84BFF`) and animated green plant pods.
  - `solar_array`: Tilted dark-blue photovoltaic panels (`metallic: 0.7`, `roughness: 0.2`) tracking the sun vector.
  - `nuclear_rtg`: Finned dark-titanium cylinder with faint orange thermal glow strips.
  - `ice_drill`: Tripod derrick + rotating drill bit + steam/ice-crystal particle burst when active.
  - `regolith_scrubber`: Twin cylindrical filtration tanks + amber indicator lights.
- **Visual Cause-and-Effect Feedback:**
  - `OPERATIONAL` → Smooth scale-in animation, glowing emissive strips, soft bloom (`DefaultRenderingPipeline` with `bloomEnabled = true`, `toneMappingEnabled = true`, ACES filmic).
  - `FROZEN` → Pale cyan frost tint + drifting cold vapor particles.
  - `CRUSHED_OR_MELTED` → Squashed/red-hot emissive mesh + pulsing warning beacon + camera micro-shake.
  - `TOXIC_WILT` → Plant pods turn desaturated brown-yellow + floating chemical hazard marker.
- **AI Scout Path Rendering:** Glowing cyan ribbon/tube (`MeshBuilder.CreateTube`) floating `0.35m` above terrain + pulsing target landing ring at the recommended build pad + floating slope/solar callout badge.

## 5. Mission-Control HUD Layout (React + Tailwind)
Glassmorphic dark aerospace overlay (`bg-slate-950/75 backdrop-blur-md border-white/10`) leaving **75%+ of the viewport unobstructed** for the 3D scene:
- **Top Bar:** Project brand (`EXOHABITAT`), Active World Switcher (5 Curated + **"Search 6,000+ NASA Exoplanets"**), Altitude Mode toggle (when on Venus), Viability Score ring (`0–100`), and prominent **"AI Benchmarks"** button.
- **Left Compact Telemetry Rail:** Gravity, Temp (`K` & `°C`), Pressure (`atm`), Solar Flux (`W/m²`), Radiation (`mSv/day`), Net Power (`kW`), Water (`L/sol`), plus clear **"Model Estimate"** pills for inferred exoplanet values.
- **Bottom Action Dock:** `AI Scout Site` button (primary CTA), `Structures` & `Crops` quick-build tabs, and the **Natural Language Strategy Input** (*"Try: Plant potatoes in Mars soil with solar panels..."*).
- **Right Collapsible Mission Scientist Panel:** Plain-English AI verdicts, numeric physics evidence pills, suggested engineering fix button (one-click apply!), and an expandable **"Inspect Tool Calls"** JSON trace drawer.