import { create } from 'zustand'
import { api } from '@/lib/api'
import { env } from '@/lib/env'
import { viewFor, worlds } from '@/lib/worlds'
import type {
  CropId,
  MissionState,
  Position,
  ScoutPlan,
  StructureId,
  VisualState,
  WorldConfig,
} from '@/types/contracts'

export type Item = CropId | StructureId
export const crops: Record<CropId, string> = {
  dwarf_potato: 'Dwarf potato',
  dwarf_wheat: 'Dwarf wheat',
  spirulina_algae: 'Spirulina',
  extremophile_lichen: 'Lichen',
}
export const modules: Record<StructureId, string> = {
  pressurized_dome: 'Pressurized dome',
  solar_array: 'Solar array',
  nuclear_rtg: 'Nuclear RTG',
  battery_bank: 'Battery bank',
  ice_drill: 'Ice drill',
  aerostat_platform: 'Aerostat platform',
  regolith_scrubber: 'Perchlorate processor',
  hydroponic_bay: 'Hydroponic bay',
}
export interface Placement {
  item: Item
  position: Position
  visual: VisualState
}
export interface Rover {
  position: Position
  speed: number
  heading: number
  waypoint: number
}
interface State {
  sceneReady: boolean
  world: WorldConfig
  mission: MissionState | null
  deployed: Placement[]
  failed: Placement | null
  rover: Rover
  mode: 'manual' | 'auto'
  camera: 'orbit' | 'follow'
  plan: ScoutPlan | null
  pending: 'scout' | 'deploy' | 'compile' | null
  error: string | null
  notice: string | null
  setWorld: (world: WorldConfig) => void
  compile: (id: string) => Promise<void>
  toggleCamera: () => void
  toggleMode: () => void
  scout: () => Promise<void>
  deploy: (item: Item) => Promise<void>
}

function initial(world: WorldConfig) {
  return {
    sceneReady: false,
    world,
    mission: null,
    deployed: [],
    failed: null,
    pending: null,
    error: null,
    notice: null,
    rover: { position: [0, 0] as Position, speed: 0, heading: 0, waypoint: 0 },
    mode: 'manual' as const,
    camera: 'orbit' as const,
    plan: null,
  }
}

export const useMissionStore = create<State>((set, get) => {
  let controller = new AbortController()
  async function run(
    pending: NonNullable<State['pending']>,
    task: (signal: AbortSignal) => Promise<Partial<State>>,
  ) {
    if (get().pending) return
    const { signal } = controller
    set({ pending, error: null, notice: null })
    try {
      const result = await task(signal)
      if (!signal.aborted) set({ ...result, pending: null })
    } catch (error) {
      if (!signal.aborted)
        set({
          pending: null,
          error: error instanceof TypeError
            ? 'Mission controls offline. Start the backend at ' + env.apiUrl + ' and retry.'
            : error instanceof Error ? error.message : String(error),
        })
    }
  }

  return {
    ...initial(worlds[0]),
    setWorld(world) {
      controller.abort()
      controller = new AbortController()
      set(initial(world))
    },
    compile: (id) =>
      run('compile', async (signal) => initial(await api.compile({ world_id: id }, signal))),
    toggleCamera: () => set((s) => ({ camera: s.camera === 'orbit' ? 'follow' : 'orbit' })),
    toggleMode() {
      const { mode, plan, rover, pending } = get()
      if (!pending && plan && rover.waypoint < plan.path_waypoints.length) {
        set({ mode: mode === 'manual' ? 'auto' : 'manual' })
      }
    },
    scout: () =>
      run('scout', async (signal) => {
        const { world, rover } = get()
        if (viewFor(world) !== 'drive') throw new Error('No traversable surface')
        const plan = await api.scout(
          { world_id: world.world_id, rover_pos: rover.position, objective: 'BALANCED' },
          signal,
        )
        return { plan, rover: { ...rover, waypoint: 0 }, mode: 'auto', camera: 'follow' }
      }),
    deploy: (item) =>
      run('deploy', async (signal) => {
        const { world, mission, rover, plan, deployed } = get()
        const state =
          mission ??
          (await api.session(
            { world_id: world.world_id, altitude_mode: world.active_altitude_mode },
            signal,
          ))
        signal.throwIfAborted()
        const [x, z] = rover.position
        const position: Position = plan?.best_site ?? [x, z + (z > 93 ? -6 : 6)]
        const reply = await api.action(
          {
            session_id: state.session_id,
            action_type: item in crops ? 'PLANT' : 'BUILD',
            item_id: item,
            position,
          },
          signal,
        )
        if (!('outcome' in reply)) throw new Error('Missing action outcome')
        const { outcome } = reply
        const placement = { item, position, visual: outcome.visual_state }
        // Failed attempts are transient diagnostics and never become inventory.
        const accepted =
          reply.state.structures.length + reply.state.crops.length >
          state.structures.length + state.crops.length
        return {
          mission: reply.state,
          ...(accepted && plan && rover.waypoint === plan.path_waypoints.length
            ? { camera: 'orbit' as const } : {}),
          failed: accepted ? null : placement,
          deployed: accepted ? [...deployed, placement] : deployed,
          notice: [outcome.visual_state.replaceAll('_', ' '), outcome.required_fixes[0]?.replaceAll('_', ' ')]
            .filter(Boolean)
            .join(' · '),
        }
      }),
  }
})
