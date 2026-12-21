# 02. System Architecture, Tech Stack, Database & API Contracts

## 1. High-Level Architecture

~~~text
+-----------------------------------------------------------------------+
|  BROWSER — Next.js 16.5 (Vercel Free Tier)                            |
|  +-------------------------------+  +-------------------------------+ |
|  | Babylon.js v9 + Havok WASM    |  | React 19 Mission-Control HUD  | |
|  | - Heightmap Terrain + Collider|  | - World Selector / NASA Search| |
|  | - PBR Sky/Fog/Sun Shaders     |  | - Telemetry & Resource Gauges | |
|  | - Drivable + Scout Rover      |  | - Build Palette + NL Prompt   | |
|  | - Modular Structure States    |  | - AI Tool-Trace & Eval Modal  | |
|  +---------------+---------------+  +---------------+---------------+ |
|                  |      Zustand Shared Store        |                 |
+------------------+----------------------------------+-----------------+
                                   | HTTPS REST (JSON)
+----------------------------------v------------------------------------+
|  BACKEND — FastAPI Python 3.12 (Hugging Face Spaces Docker, 16GB RAM) |
|  +-----------------------+  +--------------------+  +---------------+ |
|  | Deterministic Physics |  | Spatial Scout (A*) |  | Neuro-Symbolic| |
|  | & Astrobiology Engine |  | Heightmap Analyzer |  | AI Agent      | |
|  +-----------+-----------+  +---------+----------+  +-------+-------+ |
|              |                        |                     |         |
|  +-----------v------------------------v---------------------v-------+ |
|  | SQLite Local Store (worlds cache, sessions, eval snapshots)      | |
|  +------------------------------------------------------------------+ |
+------------------+----------------------------------+-----------------+
                   |                                  |
     +-------------v--------------+     +-------------v--------------+
     | NASA Exoplanet Archive TAP |     | OpenAI-Compatible Free LLM |
     | (pscomppars, no auth key)  |     | (Gemini 3.8 Flash / Lite)  |
     +----------------------------+     +----------------------------+
~~~

## 2. Exact Technology Stack (Dec 2026 Baseline)

| Layer | Technology | Version / Notes |
| :--- | :--- | :--- |
| **Frontend Framework** | Next.js (App Router, TypeScript strict) | `16.5.x` (Active LTS) |
| **UI & State** | React `19.3`, Tailwind CSS v4, Zustand v5, Lucide Icons | Dark aerospace Mission-Control aesthetic |
| **3D Engine** | `@babylonjs/core`, `@babylonjs/loaders` | `^9.40.0` (ES6 tree-shakable imports) |
| **3D Physics** | `@babylonjs/havok` | `^1.3.14` (WASM Havok plugin) |
| **Backend API** | FastAPI + Uvicorn + Pydantic v2 | Python `3.12` |
| **Scientific Compute** | NumPy (vectorized terrain slope/insolation & A*) | Pure CPU, lightweight Docker image |
| **Database & Cache** | SQLite (`aiosqlite`) | Zero external DB cost; persists exoplanet cache & session snapshots |
| **LLM Interface** | `openai` Python SDK (AsyncOpenAI) | Configurable via `LLM_BASE_URL` (default: Google AI Studio OpenAI-compat endpoint `https://generativelanguage.googleapis.com/v1beta/openai/` with `gemini-3.8-flash` or `gemini-3.5-flash-lite` free tier) |
| **Hosting ($0)** | Vercel (Frontend) + Hugging Face Spaces Docker SDK (Backend) | HF Spaces gives 16 GB RAM & 2 vCPU free |

## 3. Monorepo Directory Structure

~~~text
exohabitat/
├── AGENTS.md
├── README.md
├── docs/
│   ├── 01_PRD.md
│   ├── 02_SYSTEM_ARCHITECTURE_AND_STACK.md
│   ├── 03_PHYSICS_AND_GAME_LOGIC.md
│   ├── 04_AI_ARCHITECTURE_AND_AGENT_TOOLS.md
│   ├── 05_VISUAL_AND_3D_SPECIFICATIONS.md
│   ├── 06_EVALUATION_AND_BENCHMARKS.md
│   └── 07_EXECUTION_ROADMAP_AND_QA.md
├── frontend/
│   ├── package.json
│   ├── next.config.ts
│   ├── public/
│   │   ├── models/                # NASA Perseverance.glb (optional) + procedural fallbacks
│   │   ├── heightmaps/            # mars_jezero.png, moon_southpole.png, titan_lakes.png, europa_ice.png
│   │   ├── textures/              # PBR albedo/normal/roughness maps (CC0)
│   │   └── precached/             # mars_default.json, curated_worlds.json, eval_report.json
│   └── src/
│       ├── app/
│       │   ├── layout.tsx
│       │   ├── page.tsx
│       │   └── globals.css
│       ├── components/
│       │   ├── TopBar.tsx
│       │   ├── WorldSelectorModal.tsx
│       │   ├── TelemetrySidebar.tsx
│       │   ├── ActionDock.tsx
│       │   ├── MissionScientistChat.tsx
│       │   ├── ToolTraceInspector.tsx
│       │   └── BenchmarksModal.tsx
│       ├── scene/
│       │   ├── BabylonViewport.tsx
│       │   ├── PlanetSceneManager.ts
│       │   ├── TerrainBuilder.ts
│       │   ├── RoverController.ts
│       │   ├── StructureFactory.ts
│       │   └── AtmosphereEffects.ts
│       ├── store/
│       │   └── useMissionStore.ts
│       ├── lib/
│       │   └── api.ts
│       └── types/
│           └── contracts.ts       # Exact 1:1 TypeScript mirror of backend Pydantic schemas
└── backend/
    ├── Dockerfile                 # HF Spaces port 7860
    ├── requirements.txt
    ├── app/
    │   ├── main.py
    │   ├── config.py
    │   ├── db/
    │   │   ├── database.py
    │   │   └── models.sql
    │   ├── schemas/
    │   │   ├── world.py
    │   │   ├── mission.py
    │   │   └── eval.py
    │   ├── data/
    │   │   ├── curated_worlds.json
    │   │   ├── catalog_items.json
    │   │   └── nasa_tap_client.py
    │   ├── physics/
    │   │   ├── constants.py
    │   │   ├── thermodynamics.py
    │   │   ├── habitat_engine.py
    │   │   ├── crop_engine.py
    │   │   └── world_compiler.py
    │   ├── spatial/
    │   │   ├── terrain_grid.py
    │   │   └── site_scout.py
    │   ├── agent/
    │   │   ├── tools.py
    │   │   ├── orchestrator.py
    │   │   ├── prompts.py
    │   │   └── fallback_narrator.py
    │   └── routers/
    │       ├── worlds.py
    │       ├── mission.py
    │       ├── scout.py
    │       └── evals.py
    ├── evals/
    │   ├── dataset_50.json
    │   ├── run_eval.py
    │   └── latest_report.json
    └── tests/
        ├── test_physics.py
        ├── test_world_compiler.py
        ├── test_spatial_scout.py
        └── test_agent_tools.py
~~~

## 4. Database Schema (`backend/app/db/models.sql`)
SQLite is used for zero-cost caching of live NASA Exoplanet queries, session state persistence, and evaluation history.

~~~sql
CREATE TABLE IF NOT EXISTS worlds_cache (
    world_id TEXT PRIMARY KEY,          -- e.g., "mars", "exo_trappist-1_e"
    display_name TEXT NOT NULL,
    source_type TEXT NOT NULL,          -- "CURATED_NASA" | "NASA_EXOPLANET_TAP"
    raw_nasa_json TEXT,                 -- Verbatim NASA TAP row for provenance
    compiled_config_json TEXT NOT NULL, -- Validated WorldConfig JSON
    fetched_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS mission_sessions (
    session_id TEXT PRIMARY KEY,
    world_id TEXT NOT NULL,
    altitude_mode TEXT NOT NULL DEFAULT 'SURFACE', -- "SURFACE" | "CLOUD_DECK" | "ORBIT"
    state_json TEXT NOT NULL,           -- Current resources, placed structures, crops, rover pose
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS action_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    user_input TEXT NOT NULL,
    tool_calls_json TEXT NOT NULL,      -- Full neuro-symbolic audit trace
    outcome_json TEXT NOT NULL,
    latency_ms INTEGER NOT NULL,
    llm_mode TEXT NOT NULL,             -- "LLM_TOOL_CALL" | "DETERMINISTIC_FALLBACK"
    created_at TEXT NOT NULL
);
~~~

## 5. REST API Contract

| Method | Endpoint | Request Payload | Response Schema | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | — | `{ status, llm_configured, cached_worlds }` | Health check & wake probe |
| `GET` | `/api/worlds/curated` | — | `WorldSummary[]` | List curated Solar System worlds |
| `GET` | `/api/worlds/search?q=TRAPPIST` | Query string `q` | `ExoplanetSearchHit[]` | Live NASA TAP search (cached 24h) |
| `POST` | `/api/worlds/compile` | `{ world_id, altitude_mode? }` | `WorldConfig` | Return curated or dynamically compiled exoplanet config |
| `POST` | `/api/mission/session` | `{ world_id, altitude_mode }` | `MissionState` | Create/reset a mission state |
| `POST` | `/api/mission/action` | `{ session_id, action_type, item_id?, position?, prompt? }` | `ActionResponse` | Execute menu build/plant OR free-form NL strategy via AI Agent |
| `POST` | `/api/scout/analyze` | `{ world_id, rover_pos: [x,z], objective }` | `ScoutPlan` | Run Spatial Terrain Scout (site ranking + A* rover path) |
| `GET` | `/api/evals/report` | — | `EvalReport` | Return latest 50-case Scientific Grounding benchmark JSON |

## 6. Core Shared JSON Contracts (`WorldConfig`)

~~~json
{
  "world_id": "mars",
  "display_name": "Mars (Jezero Crater)",
  "body_class": "TERRESTRIAL_PLANET",
  "data_provenance": "CURATED_NASA_FACT_SHEET",
  "altitude_modes": ["SURFACE"],
  "active_altitude_mode": "SURFACE",
  "physics": {
    "gravity_ms2": 3.721,
    "surface_pressure_atm": 0.0063,
    "temp_mean_k": 210.0,
    "temp_min_k": 130.0,
    "temp_max_k": 293.0,
    "solar_flux_wm2": 586.2,
    "day_length_hours": 24.62,
    "radiation_msv_day": 0.67,
    "atmosphere_composition": { "CO2": 95.3, "N2": 2.6, "Ar": 1.9, "O2": 0.17 },
    "surface_hazards": ["LOW_PRESSURE_EBULLISM", "TOXIC_PERCHLORATES", "DUST_STORMS", "HIGH_RADIATION"],
    "water_source": "SUBSURFACE_ICE",
    "surface_traversable": true,
    "estimated_fields": []
  },
  "visuals": {
    "heightmap_id": "mars_jezero",
    "terrain_seed": 4201,
    "max_elevation_m": 28.0,
    "ground_albedo_hex": "#A85632",
    "ground_roughness": 0.92,
    "sky_zenith_hex": "#3B2418",
    "sky_horizon_hex": "#C87D55",
    "fog_color_hex": "#B86E48",
    "fog_density": 0.0045,
    "sun_color_hex": "#FFE4C4",
    "sun_intensity": 1.35,
    "sun_angular_scale": 0.65,
    "particle_effect": "DUST_WIND",
    "skybox_body": "NONE"
  }
}
~~~

## 7. Environment Variables & $0 Deployment
- **Frontend (Vercel):** `NEXT_PUBLIC_API_URL=https://<hf-space-url>`
- **Backend (HF Spaces Docker, Port 7860):**
  - `LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/`
  - `LLM_API_KEY=<google_ai_studio_free_key>`
  - `LLM_MODEL=gemini-3.8-flash` (fallback: `gemini-3.5-flash-lite`)
  - `CORS_ORIGINS=https://<vercel-app>.vercel.app,http://localhost:3000`
  - `SQLITE_PATH=/tmp/exohabitat.db`