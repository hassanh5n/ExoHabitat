# AGENTS.md — ExoHabitat Engineering Playbook

## Project Identity
**ExoHabitat** is a browser-playable 3D planetary survival simulator and spatial AI sandbox backed by real NASA planetary & exoplanet data. Users explore curated Solar System worlds (Mars, Moon, Titan, Venus Cloud Layer / Surface, Europa) or any confirmed exoplanet from NASA's live archive, drive or autonomously scout with a rover, and attempt to establish power, water extraction, habitats, and crops under realistic physical constraints.

## Core Architectural Invariants (NEVER VIOLATE)
1. **Physics Is Law, LLM Is Translator:** The LLM MUST NEVER invent or override physical survivability outcomes, temperatures, pressures, boiling points, solar flux, or failure states. Every survival action MUST execute through deterministic Python tools in `backend/app/physics/`.
2. **Strict Schema Boundary:** The backend never imports or emits 3D engine code. It communicates exclusively via versioned Pydantic/JSON schemas (`WorldConfig`, `ActionOutcome`, `ScoutPlan`). Babylon.js consumes those JSON objects purely as data.
3. **Zero Speculative Sci-Fi:** No warp drives, magic force fields, unshielded open-air crops on Mars, or surface rovers surviving Jupiter, the Sun, or Venus's surface. Impossible actions MUST trigger scientifically accurate failure diagnostics and suggest real aerospace alternatives (e.g., Venus 50 km aerostat, orbital probe for gas giants/stars).
4. **No Dual 3D Engines:** Use **Babylon.js v9 (`@babylonjs/core` ^9.40.0)** + **Havok (`@babylonjs/havok` ^1.3.14)** exclusively. Do NOT install Three.js or React Three Fiber.
5. **Client-Only 3D Boundary:** Mount Babylon.js inside a single `"use client"` canvas controller (`frontend/src/scene/BabylonViewport.tsx`) with strict `engine.dispose()` cleanup on unmount. Never run Babylon imports during Next.js SSR.
6. **$0 Budget & Rate-Limit Resilience:** The app MUST work seamlessly on free-tier hosting (Vercel + Hugging Face Spaces) and free-tier LLM APIs (5–15 RPM). Implement SQLite response caching, pre-cached featured worlds, and a deterministic rule-based fallback narrator if the LLM API returns HTTP 429 or times out.

## Pinned Technology Baseline
- **Frontend:** Next.js 16.5 (App Router, TypeScript strict), React 19.3, Tailwind CSS v4, Zustand v5, `@babylonjs/core` ^9.40.0, `@babylonjs/loaders` ^9.40.0, `@babylonjs/havok` ^1.3.14.
- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLite (via `aiosqlite`), NumPy, SciPy (optional / lightweight A*), `httpx`, `openai` Python SDK (pointed at any OpenAI-compatible free-tier endpoint via env vars).
- **External Live Data:** NASA Exoplanet Archive TAP API (`https://exoplanetarchive.ipac.caltech.edu/TAP/sync`, table `pscomppars`).

## Build Order (Execute Sequentially — Verify Each Phase Before Proceeding)
1. **Phase 1:** Shared contracts (`docs/02`), deterministic Python physics engine (`backend/app/physics/`), and `pytest` unit tests passing 100%.
2. **Phase 2:** NASA Exoplanet TAP client + SQLite cache + `WorldCompiler` + Spatial Terrain Scout (`A*` + multi-criteria site scoring).
3. **Phase 3:** Neuro-Symbolic Tool-Calling AI Agent + 429 deterministic fallback + FastAPI REST endpoints.
4. **Phase 4:** 50-case Scientific Grounding Evaluation Harness (`backend/evals/`) generating `eval_report.json`.
5. **Phase 5:** Next.js Mission-Control UI + Babylon.js v9 Havok terrain/rover/atmosphere engine + visual structure states.
6. **Phase 6:** Integration wiring, pre-cached instant demos, "AI Benchmarks" modal, Docker build, and deployment verification.

## Coding Standards
- All physical quantities in Python MUST include explicit SI units in variable names or docstrings (`pressure_atm`, `temp_k`, `gravity_ms2`, `solar_flux_wm2`, `power_kw`).
- Never suppress TypeScript errors with `@ts-ignore` or `any`.
- Every backend endpoint MUST validate inputs/outputs with Pydantic v2 models and return structured JSON errors.