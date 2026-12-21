# 04. Neuro-Symbolic AI Architecture, Agent Tools & Spatial Scout

## 1. Why Neuro-Symbolic? (The Core Engineering Thesis)
A raw LLM asked *"Can I plant potatoes on Mars with solar panels?"* frequently misses perchlorate toxicity, hallucinates ambient pressure thresholds, or miscalculates solar flux on Titan. ExoHabitat splits reasoning into two layers:
1. **Symbolic Layer (Python Physics + Spatial A\*):** Computes exact thermodynamics, power budgets, toxicity checks, and 3D terrain costs.
2. **Neural Layer (Tool-Calling LLM):** Parses messy natural-language player intent, orchestrates multi-step tool calls against the symbolic engine, synthesizes clear non-jargon scientific explanations, and emits strictly validated UI/3D commands.

## 2. Agent Execution Loop (`backend/app/agent/orchestrator.py`)

~~~text
User Input (Menu Action OR Free-Form Prompt)
   │
   ▼
[1. Intent & State Context Loader] -> Loads active WorldConfig + MissionState from SQLite
   │
   ▼
[2. LLM Tool-Calling Loop (max 4 steps, temperature=0.1)]
   ├── Calls inspect_world_environment()
   ├── Calls evaluate_structure_deployment(item_id, position)
   ├── Calls evaluate_crop_viability(crop_id, method)
   ├── Calls simulate_mission_balance(proposed_items[])
   └── Calls run_spatial_site_scout(objective)  [optional if user asks "where should I build?"]
   │
   ▼
[3. Post-Tool Invariant Guardrail]
   └── Verifies that the final ActionResponse status & numbers match tool outputs 1:1.
       If LLM tries to claim "VIABLE" when tool returned "FAILED", Python overrides verdict!
   │
   ▼
[4. Structured JSON Output -> Frontend + SQLite Action Log]
~~~

## 3. Registered AI Agent Tools (`backend/app/agent/tools.py`)
Every tool is defined as a strict Pydantic v2 input/output schema converted into OpenAI-compatible JSON function definitions.

| Tool Name | Input Parameters | Deterministic Return Payload |
| :--- | :--- | :--- |
| `get_world_physics_summary` | `{ world_id, altitude_mode }` | Exact gravity, pressure, temp range, boiling point, solar flux, radiation, hazards, `estimated_fields`. |
| `evaluate_structure` | `{ item_id, world_id, altitude_mode, current_structures[] }` | `{ allowed, visual_state, power_delta_kw, thermal_load_kw, failure_code, physics_evidence[] }`. |
| `evaluate_crop` | `{ crop_id, growing_method: "OPEN_AIR" \| "DOME_RAW_SOIL" \| "DOME_SCRUBBED" \| "HYDROPONIC", world_id, current_structures[] }` | `{ viable, visual_state, failure_reasons[], required_fixes[], yield_kcal_sol, physics_evidence[] }`. |
| `compute_base_telemetry` | `{ world_id, altitude_mode, structures[], crops[] }` | `{ net_power_kw, water_l_sol, o2_balance, radiation_msv_day, viability_score, bottlenecks[] }`. |
| `scout_optimal_build_site` | `{ world_id, rover_x, rover_z, objective: "SOLAR" \| "SHELTER" \| "BALANCED" }` | `{ best_site: [x, z], site_score, slope_deg, solar_exposure, path_waypoints: [[x, z], ...], total_distance_m, estimated_battery_pct }`. |

## 4. Spatial Terrain Scout Algorithm (`backend/app/spatial/site_scout.py`)
Demonstrates genuine **Spatial AI / Robotics** without external paid compute:
1. **Heightmap Grid:** Loads a synchronized `128x128` normalized elevation matrix `H[r, c]` matching the exact heightmap mesh used by Babylon.js (`world_size = 200m x 200m`, `max_elevation_m` from `WorldConfig`).
2. **Surface Normal & Slope Map:** Computes central-difference gradients $\nabla H = (\partial H/\partial x, \partial H/\partial z)$ and local slope angle $\theta = \arctan(\|\nabla H\|)$ in degrees. Cells with $\theta > 25^\circ$ are marked **impassable** for the rover.
3. **Solar Incidence & Shadow Map:** Computes dot product $\max(0, \hat{n} \cdot \hat{s})$ between surface normal $\hat{n}$ and planet sun vector $\hat{s}$, plus a fast 1D raymarch along $\hat{s}$ to detect crater-rim shadows.
4. **Multi-Criteria Site Suitability Score $S(r, c) \in [0, 1]$:**
   - Flatness score: `max(0, 1 - slope_deg / 12.0)` (habitats need flat pads `< 8°`).
   - Solar score (weighted high on Mars/Moon, near-zero on Titan).
   - Shelter score (crater wall proximity for radiation/wind protection when `objective == "SHELTER"`).
5. **Gravity-Aware A\* Pathfinding:**
   - Edge traversal cost between neighboring cells $u \to v$:
     $$\text{cost}(u, v) = d_{uv} \cdot \left(1 + 0.08 \cdot \theta_v + 0.15 \cdot \max(0, \Delta h_{uv}) \cdot \frac{g}{3.72}\right)$$
   - Higher gravity penalizes uphill climbs more heavily; smooths resulting grid path via Douglas–Peucker simplification into 10–25 world-space `[x, z]` waypoints for Babylon.js rover autopilot.

## 5. System Prompt & Hallucination Guardrail (`backend/app/agent/prompts.py`)
Key directives baked into the system prompt:
- *"You are ExoHabitat's AI Mission Scientist. Always call the provided Python physics tools before judging whether any structure, rover action, or crop will survive. Never estimate physics in your head."*
- *"Cite exact numeric evidence returned by the tools (pressure in atm, temperature in K and °C, power in kW). Clearly state whenever an exoplanet field is in `estimated_fields`."*
- *"Write for a smart non-scientist: 2–4 crisp sentences explaining what happened, why it happened physically, and one concrete real-world engineering fix."*

## 6. Free-Tier Rate-Limit Resilience (`fallback_narrator.py`)
Because Google AI Studio free-tier models (`Gemini 3.8 Flash` / `Gemini 3.5 Flash-Lite`) enforce ~5–15 RPM limits and return HTTP 429 when burst traffic hits:
1. **Menu Clicks (Zero LLM Required Option):** Direct button actions (e.g., clicking "Place Solar Array") run the deterministic Python physics engine immediately (`<30 ms`) and optionally enrich the explanation via LLM with a **3.5-second timeout**; if rate-limited or timed out, `fallback_narrator.py` formats a crisp, scientifically exact explanation directly from `physics_evidence[]` and flags `llm_mode = "DETERMINISTIC_FALLBACK"`.
2. **Free-Form Prompts:** Use exponential backoff (1 retry, 1.5s jitter) on HTTP 429, switching automatically from primary (`gemini-3.8-flash`) to secondary (`gemini-3.5-flash-lite`), and finally falling back to keyword-to-tool extraction so the live demo NEVER crashes during a recruiter session.