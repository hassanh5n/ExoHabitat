import { useEffect, useState, useSyncExternalStore } from 'react'
import {
  Orbit, ChevronDown, ScanLine, Box, Route, Camera, Navigation, CircleDot,
  Plus, ChevronUp, Target, Check, Thermometer, Sun, Zap, Droplets, ArrowRight, Pause, Play,
} from 'lucide-react'
import { useMissionStore, crops, modules, type Item } from '@/store/useMissionStore'
import { worlds, viewFor, worldKey } from '@/lib/worlds'
import { missionGuide } from '@/lib/missionGuide'

const guideKey = 'exohabitat-guide-hidden'
function hiddenPreference() {
  try { return localStorage.getItem(guideKey) === 'yes' } catch { return false }
}
function subscribe(listener: () => void) {
  window.addEventListener('storage', listener)
  return () => window.removeEventListener('storage', listener)
}

export function Controls() {
  const {
    world, setWorld, camera, toggleCamera, mode, toggleMode, scout, deploy,
    plan, rover, error, pending, notice, mission, sceneReady,
  } = useMissionStore()
  const [item, setItem] = useState<Item>('nuclear_rtg')
  const preference = useSyncExternalStore(subscribe, hiddenPreference, () => false)
  const [collapsed, setCollapsed] = useState<boolean>()
  const hidden = collapsed ?? preference
  function toggleGuide() {
    setCollapsed(!hidden)
    try { localStorage.setItem(guideKey, hidden ? 'no' : 'yes') } catch { /* Session only. */ }
  }
  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get('world_id')
    if (id?.startsWith('exo_')) void useMissionStore.getState().compile(id)
  }, [])
  const view = viewFor(world)
  const drive = view === 'drive'
  const message = pending === 'compile' ? 'Loading exoplanet…'
    : view === 'orbit' ? 'No solid landing site. Explore with the orbital camera.'
    : view === 'hostile' ? world.world_id === 'venus'
      ? 'Extreme heat and pressure. Select the Venus cloud deck to explore by aerostat.'
      : 'Extreme heat. Use an orbital probe.'
    : view === 'cloud' ? 'Aerostat preview at 50 km. Select Mars for the surface mission.'
    : null
  const busy = Boolean(pending) || !sceneReady
  const canAuto = plan && rover.waypoint < plan.path_waypoints.length
  const auto = mode === 'auto'
  const { goal, action, index, total } = missionGuide(world.world_id, plan, rover.waypoint, mission)
  const complete = index === total
  const resources = mission?.resources
  const scan = (
    <button className="primary" disabled={busy} onClick={() => void scout()}>
      <ScanLine /> {pending === 'scout' ? 'Scanning…' : 'Scout site'}
    </button>
  )
  return (
    <div className="overlay">
      <header>
        <div className="brand"><Orbit size={30} strokeWidth={1.65} />ExoHabitat</div>
        <div className="conditions">
          {world.physics.estimated_fields.length > 0 && <span>Estimates</span>}
          <Thermometer />{world.physics.temp_mean_k.toFixed(0)} K
          <Sun />{world.physics.solar_flux_wm2.toFixed(0)} W/m²
        </div>
        <label className="picker world">
          <CircleDot />
          <select aria-label="World" value={worldKey(world)} onChange={(event) => {
            const target = worlds.find((w) => worldKey(w) === event.target.value)
            if (target) setWorld(target)
            event.target.blur()
          }}>
            {worlds.map((w) => (
              <option key={worldKey(w)} value={worldKey(w)}>{w.display_name}</option>
            ))}
            {!worlds.some((w) => worldKey(w) === worldKey(world)) && (
              <option value={worldKey(world)}>{world.display_name}</option>
            )}
          </select>
          <ChevronDown />
        </label>
      </header>
      {drive && (
        <section className="guide" aria-label="Mission guide">
          <button className="guide-toggle" onClick={toggleGuide} aria-expanded={!hidden}>
            {complete ? <Check /> : <Target />}
            {hidden ? 'Mission guide' : goal}
            {hidden ? <ChevronDown /> : <ChevronUp />}
          </button>
          {!hidden && (
            <div className="brief">
              <div className="steps" aria-hidden="true">
                {Array.from({length: total}, (_, i) => <i key={i} className={
                  i < index ? 'done' : i === index ? 'active' : ''} />)}
              </div>
              <div aria-live="polite">
                <h2>{!complete && <span>{index + 1}/{total}</span>}
                  {canAuto && !auto ? 'Route paused' : action.title}
                </h2>
                <p>{canAuto && !auto ? 'Resume the route or drive manually to explore on your own.' : action.detail}</p>
              </div>
              {!plan && !complete ? scan : canAuto ? (
                <button className="primary" disabled={busy} onClick={toggleMode}>
                  {auto ? <Pause /> : <Play />}{auto ? 'Pause rover' : 'Resume route'}
                </button>
              ) : action.item && (
                <button className="primary" disabled={busy} onClick={() => {
                  if (action.item) void deploy(action.item)
                }}>
                  {pending === 'deploy' ? 'Checking conditions…' : action.label}<ArrowRight />
                </button>
              )}
            </div>
          )}
        </section>
      )}
      <div className="bottom">
        {(message || error || notice) && (
          <p role="status" className="note">{error || notice || message}</p>
        )}
        {plan && canAuto && (
          <p className="note progress">
            Waypoint {rover.waypoint + 1} / {plan.path_waypoints.length}
            {' · '}{plan.slope_deg.toFixed(1)}° slope · {Math.round(plan.solar_exposure * 100)}% solar
          </p>
        )}
        {resources && (
          <div className="resources">
            <Zap />{resources.net_power_kw.toFixed(1)} kW net
            <Droplets />{resources.water_l_sol.toFixed(0)} L/sol
            <span>Viability {resources.viability_score}/100</span>
          </div>
        )}
        <div className="strip">
          {drive && (
            <>
              <div className="telemetry">
                <Navigation style={{transform: 'rotate(' + (rover.heading - 0.78) + 'rad)'}} />
                <div>
                  <strong>{Math.abs(rover.speed).toFixed(1)} m/s</strong>
                  <small>X {rover.position[0].toFixed(1)} · Z {rover.position[1].toFixed(1)}</small>
                </div>
              </div>
              {(hidden || plan || complete) && scan}
              <button disabled={!canAuto || busy}
                title={canAuto ? auto ? 'Pause route' : 'Resume route' : 'Scout a site to enable autopilot'}
                onClick={toggleMode}>
                <Route />{auto ? 'Auto' : 'Manual'}
              </button>
              <button onClick={toggleCamera} title="Switch camera">
                <Camera />{camera === 'follow' ? 'Follow' : 'Orbit'}
              </button>
              <i />
            </>
          )}
          {view !== 'orbit' && (
            <>
              <label className="picker">
                <Box />
                <select aria-label="Build module or crop" value={item} onChange={(event) => {
                  setItem(event.target.value as Item)
                  event.target.blur()
                }}>
                  {[modules, crops].map((group, i) => (
                    <optgroup key={i} label={i ? 'Crops' : 'Modules'}>
                      {Object.entries(group).map(([key, label]) => (
                        <option key={key} value={key}>{label}</option>
                      ))}
                    </optgroup>
                  ))}
                </select>
                <ChevronDown />
              </label>
              <button disabled={busy} className="deploy" onClick={() => void deploy(item)}>
                <Plus />{pending === 'deploy' ? 'Working…' : item in crops ? 'Plant' : 'Deploy'}
              </button>
            </>
          )}
          {view === 'orbit' && <span>Orbital camera</span>}
        </div>
        <div className="hints">
          {drive && <span><kbd>W A S D</kbd> Drive</span>}
          Drag to orbit <b /> <span className="scroll">Scroll to zoom</span>
          <span className="pinch">Pinch to zoom</span> <b /> {world.physics.gravity_ms2.toFixed(2)} m/s²
        </div>
      </div>
    </div>
  )
}
