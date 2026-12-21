import curated from '../../../backend/app/data/curated_worlds.json'
import exoplanets from '@/samples/exoplanets.json'
import type { WorldConfig } from '@/types/contracts'

// The two harness samples are WorldCompiler outputs from the captured NASA rows
// in backend/tests/test_world_compiler.py. Live configs use the same render path.
export const worlds = [...curated, ...exoplanets] as WorldConfig[]
export const worldKey = (world: WorldConfig) => world.world_id + '/' + world.active_altitude_mode

export function viewFor(world: WorldConfig) {
  if (world.active_altitude_mode === 'CLOUD_DECK') return 'cloud'
  if (world.active_altitude_mode === 'ORBIT' || !world.physics.surface_traversable) return 'orbit'
  // Venus has solid ground, but the backend marks it as extreme heat/pressure.
  if (world.physics.surface_hazards.some((h) => h === 'EXTREME_HEAT' || h === 'EXTREME_PRESSURE'))
    return 'hostile'
  return 'drive'
}
