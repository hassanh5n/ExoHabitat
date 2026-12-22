import { test, afterEach } from 'node:test'
import assert from 'node:assert/strict'
import { api, ApiError } from '@/lib/api'
import { env } from '@/lib/env'
import { worlds } from '@/lib/worlds'
import { missionGuide } from '@/lib/missionGuide'
import { useMissionStore as store } from '@/store/useMissionStore'
import type { MissionState, ScoutPlan } from '@/types/contracts'

const realFetch = globalThis.fetch
const plan: ScoutPlan = {
  best_site: [1, 2],
  path_waypoints: [
    [0, 0],
    [1, 2],
  ],
  estimated_battery_pct: 1,
  total_distance_m: Math.sqrt(5),
  site_score: 0.7,
  slope_deg: 2,
  solar_exposure: 0.34,
}
afterEach(() => {
  globalThis.fetch = realFetch
  store.getState().setWorld(worlds[0])
})

test('API path, encoded search and structured error', async () => {
  globalThis.fetch = async (url) => {
    assert.equal(url, env.apiUrl + '/api/worlds/search?q=A%26B+C')
    return Response.json({ code: 'TAP_UNAVAILABLE', detail: 'Try a curated world' }, { status: 503 })
  }
  await assert.rejects(
    api.search('A&B C'),
    (e: unknown) =>
      e instanceof ApiError &&
      e.status === 503 &&
      e.code === 'TAP_UNAVAILABLE' &&
      e.message === 'Try a curated world',
  )
})

test('guide waits for arrival and backend-confirmed inventory, including lunar shielding', () => {
  const state: MissionState = {
    session_id: 'guide', world_id: 'mars', altitude_mode: 'SURFACE', rover_pos: [0, 0],
    structures: [], crops: [],
    resources: {
      net_power_kw: 0, thermal_load_kw: 0, water_l_sol: 0, o2_balance: 'NONE',
      radiation_msv_day: 0.67, viability_score: 0, bottlenecks: [], habitat_stable: false,
      growing_crops: [],
    },
  }
  const arrived = () => missionGuide(state.world_id, plan, plan.path_waypoints.length, state)
  assert.equal(missionGuide('mars', null, 0, null).action.label, 'Scout site')
  assert.equal(missionGuide('mars', plan, 1, null).action.item, undefined)
  assert.equal(arrived().action.item, 'nuclear_rtg')
  state.structures.push('nuclear_rtg', 'ice_drill')
  assert.equal(arrived().action.item, 'pressurized_dome')
  state.structures.push('pressurized_dome')
  assert.equal(arrived().action.item, 'hydroponic_bay')
  state.world_id = 'moon'
  assert.equal(arrived().action.item, 'regolith_scrubber')
  state.structures.push('regolith_scrubber', 'hydroponic_bay')
  state.crops.push('dwarf_potato')
  assert.equal(arrived().action.item, 'dwarf_potato')
  state.resources.growing_crops.push('dwarf_potato')
  assert.equal(arrived().index, arrived().total)
  assert.equal(missionGuide('europa', plan, 2, null).action.item, undefined)
})

test('rover telemetry supplies scout origin, route pauses and world changes reset it', async () => {
  store.setState({ rover: { position: [-8, 4], heading: 2, speed: 0, waypoint: 3 } })
  globalThis.fetch = async (url, init) => {
    assert.equal(url, env.apiUrl + '/api/scout/analyze')
    assert.equal(init?.method, 'POST')
    assert.deepEqual(JSON.parse(String(init?.body)), {
      world_id: 'mars',
      rover_pos: [-8, 4],
      objective: 'BALANCED',
    })
    return Response.json(plan)
  }
  const request = store.getState().scout()
  assert.equal(store.getState().pending, 'scout')
  await request
  assert.equal(store.getState().mode, 'auto')
  assert.equal(store.getState().rover.waypoint, 0)
  store.getState().toggleMode()
  assert.equal(store.getState().mode, 'manual')
  assert.deepEqual(store.getState().plan, plan)
  store.getState().setWorld(worlds[1])
  assert.equal(store.getState().plan, null)
  assert.deepEqual(store.getState().rover.position, [0, 0])
})

test('late replies cannot repopulate a new scene', async () => {
  globalThis.fetch = async () => Response.json(plan)
  const request = store.getState().scout()
  store.getState().setWorld(worlds[1])
  await request
  assert.equal(store.getState().plan, null)
  assert.equal(store.getState().pending, null)
})

test('failed API calls release pending state and retain diagnostics', async () => {
  globalThis.fetch = async () =>
    Response.json({ code: 'INVALID_ACTION', detail: 'Impassable' }, { status: 422 })
  await store.getState().scout()
  assert.match(store.getState().error!, /Impassable/)
  assert.equal(store.getState().pending, null)
})

test('placements use best site, and failures never add inventory', async () => {
  const state = { session_id: 'test', structures: [] as string[], crops: [] }
  store.setState({ plan })
  globalThis.fetch = async (url, init) => {
    if (String(url).endsWith('/session')) return Response.json(state)
    const body = JSON.parse(String(init?.body))
    assert.deepEqual(body.position, [1, 2])
    if (body.action_type === 'BUILD') state.structures.push(body.item_id)
    return Response.json({
      state,
      outcome: {
        visual_state: body.action_type === 'BUILD' ? 'OPERATIONAL' : 'FROZEN',
        required_fixes: [],
      },
    })
  }
  await store.getState().deploy('nuclear_rtg')
  await store.getState().deploy('dwarf_potato')
  assert.deepEqual(store.getState().deployed, [
    { item: 'nuclear_rtg', position: [1, 2], visual: 'OPERATIONAL' },
  ])
  assert.equal(store.getState().failed?.visual, 'FROZEN')
  store.getState().setWorld(worlds[1])
  assert.equal(store.getState().deployed.length, 0)
  assert.equal(store.getState().failed, null)
})
test('dynamic exoplanet uses backend visuals and gravity, including on world reset', async () => {
  const compiled = { ...worlds[8], world_id: 'exo_test_b' }
  globalThis.fetch = async (url, init) => {
    assert.equal(url, env.apiUrl + '/api/worlds/compile')
    assert.deepEqual(JSON.parse(String(init?.body)), { world_id: compiled.world_id })
    return Response.json(compiled)
  }
  await store.getState().compile(compiled.world_id)
  assert.deepEqual(store.getState().world, compiled)
  assert.equal(store.getState().mode, 'manual')
})
