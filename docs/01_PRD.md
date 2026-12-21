# 01. Product Requirements Document (PRD) — ExoHabitat

## 1. Executive Summary
**ExoHabitat** is an interactive 3D planetary survival simulator powered by a **Neuro-Symbolic AI Mission Scientist** and **Spatial Terrain Scout**. Players pick a real celestial body—Mars, the Moon, Titan, Venus, Europa, or any of the 6,000+ confirmed worlds in NASA's Exoplanet Archive—explore its physically grounded 3D terrain with a rover, and attempt to sustain power, water, habitats, and crops using real aerospace and astrobiology techniques.

**10-Second Pitch (Layman Hook):**
*"Pick any real planet or moon—from Mars and Titan to newly discovered NASA exoplanets. Drive or deploy an AI scout rover across its realistic 3D surface, try building habitats or growing crops, and watch real physics + an AI Mission Scientist show you what survives, what fails instantly, and the real engineering tricks needed to keep life alive there."*

**Hiring Manager Pitch (AI Engineering Signal):**
*"A full-stack Neuro-Symbolic AI & Spatial Reasoning platform combining a deterministic planetary physics/astrobiology engine, tool-calling LLM orchestration, terrain-aware autonomous A* site selection, and a 50-case automated evaluation benchmark proving near-zero scientific hallucinations versus a raw vision/language LLM."*

## 2. Target Audience
1. **Non-Technical Recruiters & Everyday Space Fans (First 10 Seconds):** Need instant visual impact (zero login, sub-2-second load into Mars), intuitive click/drive controls, dramatic visual feedback when an unshielded plant freezes or a pressurized greenhouse glows to life, and plain-English explanations.
2. **AI Engineering Hiring Managers (Minutes 1–5):** Need an **"Under the Hood / AI Benchmarks"** tab exposing tool-calling traces, deterministic physics constraints, spatial path optimality, latency metrics, and a live Raw-LLM vs. Grounded-Agent hallucination comparison.

## 3. Core User Journey
1. **Instant Launch (Mars Default):** App opens immediately on Mars (pre-cached, zero backend cold-start wait). A Perseverance-inspired rover sits in a dusty butterscotch canyon under realistic gravity (`3.72 m/s²`) with live telemetry HUD.
2. **Explore & Scout:** User either drives manually (`WASD` / click-to-move) OR clicks **"AI Scout Optimal Base Site"**—watching the spatial AI scan terrain slope, solar exposure, and resource proximity, draw a glowing path, and autonomously drive the rover to the top-ranked build zone.
3. **Experiment via Menu OR Free-Form Prompt:**
   - *Quick Action Palette:* Select a module (Pressurized Dome, Hydroponic Bay, Perchlorate Soil Scrubber, Solar Array, Nuclear RTG, Subsurface Ice Drill, Aerostat Platform) or crop (Dwarf Potato, Spirulina Algae, Dwarf Wheat, Tardigrade/Extremophile Bio-Test).
   - *Natural Language Strategy Box:* Type any custom survival plan (e.g., *"Plant potatoes directly in Mars dirt and power the base with solar panels"* or *"Use an RTG heater and pressurized dome with scrubbed regolith"*).
4. **Neuro-Symbolic Evaluation & Visual Cause-and-Effect:**
   - The AI Agent calls Python physics tools to compute exact survival outcomes.
   - The 3D scene immediately updates: failed crops frost over/wilt with red hazard beacons; viable domes inflate with warm interior lighting and purple hydroponic LEDs; impossible surface drops (Jupiter, Venus surface, stars) trigger structural failure telemetry and recommend switching to an atmospheric aerostat or orbital probe.
   - The **Mission Scientist Log** explains *why* using exact numbers (e.g., *"At 0.006 atm, liquid water boils immediately above 0°C; Martian soil also contains ~0.5% toxic perchlorates"*), citing the real engineering workaround.
5. **Switch Worlds (Curated + Live NASA Exoplanets):**
   - Switch instantly among 5 curated Solar System worlds (Mars, Moon, Titan, Venus, Europa) + 2 extreme failure demos (Jupiter, Sun) OR search any confirmed planet from NASA's Exoplanet Archive (e.g., *TRAPPIST-1e*, *Proxima Cen b*, *Kepler-186f*, *55 Cnc e*).
6. **Inspect AI Engineering Proof:** Click **"AI Benchmarks"** in the header to view the 50-case evaluation suite comparing Raw LLM accuracy against ExoHabitat's Neuro-Symbolic Agent.

## 4. Strict Realism & Non-Speculative Rules
- Every curated world uses verified NASA Planetary Fact Sheet constants.
- Every exoplanet uses live NASA Exoplanet Archive `pscomppars` measurements; missing observational fields (e.g., unknown atmosphere or surface pressure) MUST be explicitly flagged as `ESTIMATED_MODEL` with stated assumptions—never presented as measured fact.
- Stars and gas/ice giants have no solid surface; attempting surface deployment MUST fail physically and unlock **Orbital / Upper-Atmosphere Probe Mode**.
- Venus supports two distinct altitude modes: **Surface (0 km — instant crush/melt at 92 atm, 737 K)** and **Cloud Layer (50 km — ~1 atm, ~300–348 K, sulfuric acid corrosion shielding required)** based on real NASA HAVOC aerostat concepts.

## 5. MVP Scope & Explicit Non-Goals
### In Scope (MVP — 14-Day Sprint)
- 5 fully playable curated Solar System worlds (Mars, Moon, Titan, Venus [Surface + 50 km Cloud Deck], Europa) + 2 extreme non-terrestrial bodies (Jupiter, Sun) for physical failure education.
- Live NASA Exoplanet Archive search + AI World Compiler for any confirmed planet.
- Havok-powered drivable rover + Autonomous AI Terrain Scout with 3D route visualization.
- 8 modular structures + 4 crop/biological payloads + free-form natural language survival planner.
- Neuro-Symbolic Tool-Calling Agent with full trace inspector + 50-case automated evaluation suite.

### Out of Scope (Explicit Non-Goals)
- Multiplayer, user accounts, authentication, or cloud save syncing.
- Photorealistic AAA custom 3D sculpting or complex combat/alien fauna.
- Fine-tuning custom LLMs or paid cloud GPU inference.
- Speculative terraforming (e.g., magically giving Mars a thick magnetosphere in 10 seconds).

## 6. Success Metrics
- **Time to Interactive (Mars Pre-Cached):** Under 3 seconds on desktop broadband.
- **Physics Grounding Accuracy (50-Case Eval):** Greater than or equal to 96% on Neuro-Symbolic Agent vs. measured Raw-LLM baseline (expected 55–75%).
- **Zero-Hallucination Invariant:** 0% fatal physics inversions (never declaring open-air liquid water viable below the triple point of water, 0.00604 atm).
- **Cost:** Strictly $0.00/month infrastructure and API cost at portfolio traffic levels.