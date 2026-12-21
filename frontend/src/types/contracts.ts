// v1. FastAPI serializes defaulted response fields, including nullable fields.
export type Position = [x: number, z: number]
export type AltitudeMode = 'SURFACE' | 'CLOUD_DECK' | 'ORBIT'
export type BodyClass =
  | 'TERRESTRIAL_PLANET'
  | 'MOON'
  | 'STAR'
  | 'GAS_GIANT'
  | 'ROCKY_EXOPLANET'
  | 'SUB_NEPTUNE'
export interface WorldSummary {
  world_id: string
  display_name: string
  body_class: BodyClass
  data_provenance: 'CURATED_NASA_FACT_SHEET' | 'NASA_EXOPLANET_TAP'
  altitude_modes: AltitudeMode[]
}
export interface WorldPhysics {
  gravity_ms2: number
  surface_pressure_atm: number
  temp_mean_k: number
  temp_min_k: number
  temp_max_k: number
  solar_flux_wm2: number
  day_length_hours: number
  radiation_msv_day: number
  atmosphere_composition: Record<string, number>
  surface_hazards: string[]
  water_source: 'SUBSURFACE_ICE' | 'SURFACE_ICE' | 'LIQUID_WATER' | 'NONE' | 'UNKNOWN'
  surface_traversable: boolean
  estimated_fields: string[]
}
export interface WorldVisuals {
  heightmap_id: string
  terrain_seed: number
  max_elevation_m: number
  ground_albedo_hex: string
  ground_roughness: number
  sky_zenith_hex: string
  sky_horizon_hex: string
  fog_color_hex: string
  fog_density: number
  sun_color_hex: string
  sun_intensity: number
  sun_angular_scale: number
  particle_effect: string
  skybox_body: string
}
export interface WorldConfig extends WorldSummary {
  active_altitude_mode: AltitudeMode
  physics: WorldPhysics
  visuals: WorldVisuals
}
export interface CompileRequest {
  world_id: string
  altitude_mode?: AltitudeMode | null
}
export interface ExoplanetSearchHit {
  world_id: string
  pl_name: string
  hostname: string
  sy_dist: number | null
}
export interface HealthResponse {
  status: string
  llm_configured: boolean
  cached_worlds: number
}
export type StructureId =
  | 'solar_array'
  | 'nuclear_rtg'
  | 'battery_bank'
  | 'pressurized_dome'
  | 'aerostat_platform'
  | 'ice_drill'
  | 'regolith_scrubber'
  | 'hydroponic_bay'
export type CropId = 'dwarf_potato' | 'spirulina_algae' | 'dwarf_wheat' | 'extremophile_lichen'
export type GrowingMethod = 'OPEN_AIR' | 'DOME_RAW_SOIL' | 'DOME_SCRUBBED' | 'HYDROPONIC'
export type VisualState =
  | 'OPERATIONAL'
  | 'UNPOWERED'
  | 'FROZEN'
  | 'CRUSHED_OR_MELTED'
  | 'TOXIC_WILT'
  | 'RADIATION_DAMAGED'
export interface SessionRequest {
  world_id: string
  altitude_mode: AltitudeMode
}
export interface BaseTelemetry {
  net_power_kw: number
  thermal_load_kw: number
  water_l_sol: number
  o2_balance: 'PRODUCTION' | 'NONE'
  radiation_msv_day: number
  viability_score: number
  bottlenecks: string[]
  habitat_stable: boolean
  growing_crops: CropId[]
}
export interface MissionState extends SessionRequest {
  session_id: string
  structures: StructureId[]
  crops: CropId[]
  rover_pos: Position
  resources: BaseTelemetry
}
export interface ActionRequest {
  session_id: string
  action_type: string
  item_id?: StructureId | CropId | null
  position?: Position | null
  prompt?: string | null
}
export interface ActionOutcome {
  visual_state: VisualState
  failure_reasons: string[]
  required_fixes: string[]
  physics_evidence: string[]
  recommended_mode: AltitudeMode | null
  failure_code: string | null
}
export interface StructureOutcome extends ActionOutcome {
  allowed: boolean
  power_delta_kw: number
  thermal_load_kw: number
}
export interface CropOutcome extends ActionOutcome {
  viable: boolean
  yield_kcal_sol: number
  dormant: boolean
  produces_o2: boolean
}
export interface ScoutRequest {
  world_id: string
  rover_pos: Position
  objective: 'SOLAR' | 'SHELTER' | 'BALANCED'
}
export interface ScoutPlan {
  best_site: Position
  site_score: number
  slope_deg: number
  solar_exposure: number
  path_waypoints: Position[]
  total_distance_m: number
  estimated_battery_pct: number
}
export type JsonValue = null | boolean | string | number | JsonValue[] | { [key: string]: JsonValue }
export interface WorldPhysicsSummary extends WorldPhysics {
  boiling_point_k: number | null
}
export interface ToolTrace {
  name: string
  arguments: Record<string, JsonValue>
  result: StructureOutcome | CropOutcome | ScoutPlan | BaseTelemetry | WorldPhysicsSummary
}
export interface AgentRequest {
  session_id: string
  prompt: string
}
export interface AgentResponse {
  state: MissionState
  llm_mode: 'LLM_TOOL_CALL' | 'DETERMINISTIC_FALLBACK'
  narration: string | null
  tool_calls: ToolTrace[]
  guardrail_applied: boolean
  scout_plan: ScoutPlan | null
}
export interface ActionResponse extends AgentResponse {
  outcome: StructureOutcome | CropOutcome
}
export interface EvalMetrics {
  verdict_accuracy_pct: number
  fatal_physics_violation_rate_pct: number
  failure_mode_precision_pct: number
  epistemic_honesty_pct: number
  median_latency_ms: number
  p95_latency_ms: number
  average_tokens: number
}
export interface EvalFailure {
  case_id: string
  prompt: string
  expected_viable: boolean
  actual_viable: boolean
  primary_failure_code: string | null
}
export interface EvalReport {
  total_cases: number
  baseline: EvalMetrics
  agent: EvalMetrics
  failures: EvalFailure[]
}
