import type { MissionState, ScoutPlan, StructureId } from '@/types/contracts'
import type { Item } from '@/store/useMissionStore'

interface Objective {
  title: string
  detail: string
  label: string
  item?: Item
}

const equipment: Partial<Record<StructureId, Objective>> = {
  nuclear_rtg: {
    title: 'Power the outpost',
    detail: 'A radioisotope generator supplies power and heat through the night.',
    label: 'Deploy nuclear RTG',
  },
  pressurized_dome: {
    title: 'Build a shelter',
    detail: 'Seal the growing area so the habitat can hold pressure and heat.',
    label: 'Build pressurized dome',
  },
  ice_drill: {
    title: 'Supply water',
    detail: 'Use power from the base to extract water from local ice.',
    label: 'Deploy ice drill',
  },
  hydroponic_bay: {
    title: 'Prepare the growing bed',
    detail: 'Install a hydroponic bay inside the dome to grow plants without local soil.',
    label: 'Install hydroponics',
  },
  regolith_scrubber: {
    title: 'Shield the growing area',
    detail: 'Add processed regolith around the habitat to reduce radiation exposure.',
    label: 'Deploy regolith processor',
  },
}

// Guidance selects the next experiment. Only the backend can accept a
// deployment or report a growing crop.
export function missionGuide(worldId: string, plan: ScoutPlan | null, waypoint: number,
  mission: MissionState | null) {
  const farming = ['mars', 'moon', 'titan'].includes(worldId)
  const routeDone = plan && waypoint >= plan.path_waypoints.length
  const steps: StructureId[] = ['nuclear_rtg', 'pressurized_dome', 'ice_drill']
  if (worldId === 'moon') steps.push('regolith_scrubber')
  steps.push('hydroponic_bay')
  const total = farming ? steps.length + 2 : 1
  const goal = farming ? 'Grow your first crop' : 'Survey the terrain'
  const current = (index: number, action: Objective) => ({ goal, index, total, action })
  if (farming && mission?.resources.growing_crops.length) {
    return current(total, { title: 'Your first crop is growing', label: '',
      detail: 'Try another crop with the build controls or switch worlds to start a new mission.' })
  }
  if (!plan) return current(0, { title: 'Find a build site', label: 'Scout site',
    detail: 'Scan for level ground and sunlight. The rover will drive to the selected site.' })
  if (!routeDone) return current(0, { title: 'Reach the site', label: '',
    detail: 'The rover follows the marked route. Driving manually cancels the route.' })
  if (!farming) return current(total, { title: 'Site surveyed', label: '',
    detail: worldId === 'europa'
      ? 'Radiation limits surface construction. Switch to Mars to try growing food.'
      : 'Try a module below to test local conditions, or switch to Mars for a farming mission.' })
  const next = steps.findIndex(item => !mission?.structures.includes(item))
  if (next >= 0) {
    const item = steps[next]
    return current(next + 1, { ...equipment[item]!, item })
  }
  return current(total - 1, { title: 'Plant your first crop', label: 'Plant dwarf potato',
    detail: 'Test whether the dome can support potatoes with the available water and power.',
    item: 'dwarf_potato' })
}
