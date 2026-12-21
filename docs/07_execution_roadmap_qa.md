# 07. 14-Day Execution Roadmap & QA Verification Gates

## Sprint Schedule (60% AI & Physics / 40% 3D & UI)

| Days | Milestone | Deliverables | Exit Gate (Must Pass Before Moving On) |
| :--- | :--- | :--- | :--- |
| **Days 1–2** | **Core Physics & Data** | `backend/app/schemas/`, `curated_worlds.json`, `catalog_items.json`, `physics/` modules, `test_physics.py`. | `pytest backend/tests/test_physics.py` passes 100% (all 7 worlds + all 4 crops + edge failures). |
| **Days 3–4** | **NASA TAP + Spatial Scout** | `nasa_tap_client.py`, SQLite cache, `world_compiler.py`, `heightmap` loader, `site_scout.py` (slope/solar/A\*). | Live search for `"TRAPPIST-1"` compiles valid `WorldConfig`; A\* path finds valid `<25°` route in `<150 ms`. |
| **Days 5–7** | **Neuro-Symbolic Agent + API** | `agent/tools.py`, `orchestrator.py`, `fallback_narrator.py`, FastAPI routers, CORS, Docker file. | End-to-end `POST /api/mission/action` works with both live Gemini free tier AND forced 429 fallback mode. |
| **Days 8–9** | **50-Case Eval Harness** | `evals/dataset_50.json`, `run_eval.py`, `latest_report.json` comparing Raw LLM vs. Grounded Agent. | Benchmark executes cleanly; System B achieves `0%` fatal physics violations and `>=96%` verdict accuracy. |
| **Days 10–12** | **Babylon.js v9 + Havok Scene** | `BabylonViewport.tsx`, `PlanetSceneManager.ts`, terrain + Havok collider, drivable rover, modular structures, atmosphere shaders, AI Scout ribbon. | Smooth 60 FPS on desktop; switching Mars → Moon → Titan → Europa → TRAPPIST-1e swaps gravity, sky, and terrain cleanly with zero WebGL memory leaks. |
| **Days 13–14** | **HUD Polish, Pre-Cache & Deploy** | `TelemetrySidebar`, `ActionDock`, `MissionScientistChat`, `ToolTraceInspector`, `BenchmarksModal`, pre-cached Mars JSON, Vercel + HF Spaces deploy, README with GIF + eval table. | Live public URL loads Mars in `<3s`; fresh visitor can drive, scout, fail an open-air crop, fix it with a dome + scrubber, search a NASA exoplanet, and inspect AI Benchmarks. |

## Pre-Launch QA Checklist (For GPT-6.3 Astra Final Verification)
- [ ] **No SSR Crashes:** `npm run build` succeeds with zero TypeScript or Babylon SSR errors.
- [ ] **Zero Hallucination Spot-Check:** Prompt *"Grow potatoes outdoors on Mars"* returns `TOXIC_WILT` / `FROZEN` with `viable: false`. Prompt *"Land on Jupiter"* triggers non-terrestrial orbital fallback.
- [ ] **Rate-Limit Survival Test:** Unsetting `LLM_API_KEY` or simulating HTTP 429 still allows full gameplay via `DETERMINISTIC_FALLBACK`.
- [ ] **Heightmap Coordinate Parity:** AI Scout waypoints align vertically on top of the Babylon.js terrain mesh without floating underground or high in the sky.
- [ ] **Clean Disposal:** Rapidly switching between 5 planets 10 times does not leak GPU contexts or duplicate Havok physics bodies.