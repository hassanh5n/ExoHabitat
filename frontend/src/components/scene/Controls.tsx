import { useEffect, useState } from 'react'
import {
  Orbit,
  ChevronDown,
  ScanLine,
  Box,
  Route,
  Camera,
  Navigation,
  CircleDot,
  Plus,
} from 'lucide-react'
import { useMissionStore, crops, modules, type Item } from '@/store/useMissionStore'
import { worlds, viewFor, worldKey } from '@/lib/worlds'

export function Controls() {
  const {
    world,
    setWorld,
    camera,
    toggleCamera,
    mode,
    toggleMode,
    scout,
    deploy,
    plan,
    rover,
    error,
    pending,
    notice,
  } = useMissionStore()
  const [item, setItem] = useState<Item>('pressurized_dome')
  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get('world_id')
    if (id?.startsWith('exo_')) void useMissionStore.getState().compile(id)
  }, [])
  const view = viewFor(world),
    drive = view === 'drive'
  const message =
    pending === 'compile'
      ? 'Loading exoplanet…'
      : view === 'orbit'
        ? 'No solid landing site · Orbital probe view'
        : view === 'hostile'
          ? world.world_id === 'venus'
            ? 'Extreme heat and pressure · Try the 50 km cloud deck'
            : 'Extreme heat · Use an orbital probe'
          : view === 'cloud'
            ? '50 km cloud deck · Aerostat preview'
            : null
  const busy = Boolean(pending)
  const canAuto = plan && rover.waypoint < plan.path_waypoints.length
  return (
    <div className="overlay">
      <header>
        <div className="brand">
          <Orbit size={28} strokeWidth={1.7} />
          ExoHabitat <span>Engine test</span>
        </div>
        <label className="picker world">
          <CircleDot size={17} />
          <select
            aria-label="World"
            value={worldKey(world)}
            onChange={(event) => {
              const target = worlds.find((w) => worldKey(w) === event.target.value)
              if (target) setWorld(target)
              event.target.blur()
            }}
          >
            {worlds.map((w) => (
              <option key={worldKey(w)} value={worldKey(w)}>
                {w.display_name}
              </option>
            ))}
            {!worlds.some((w) => worldKey(w) === worldKey(world)) && (
              <option value={worldKey(world)}>{world.display_name}</option>
            )}
          </select>
          <ChevronDown size={15} />
        </label>
      </header>
      <div className="bottom">
        {(message || error || notice) && (
          <p role="status" className="note">
            {error || notice || message}
          </p>
        )}
        {plan && (
          <p className="note">
            Waypoint {Math.min(rover.waypoint + 1, plan.path_waypoints.length)} /{' '}
            {plan.path_waypoints.length}
            {' · '}
            {plan.slope_deg.toFixed(1)}° slope · {Math.round(plan.solar_exposure * 100)}% solar
          </p>
        )}
        <div className="strip">
          {drive && (
            <>
              <div className="telemetry">
                <Navigation
                  size={18}
                  style={{ transform: 'rotate(' + (rover.heading - 0.78) + 'rad)' }}
                />
                <div>
                  <strong>{Math.abs(rover.speed).toFixed(1)} m/s</strong>
                  <small>
                    X {rover.position[0].toFixed(1)} · Z {rover.position[1].toFixed(1)}
                  </small>
                </div>
              </div>
              <button className="primary" disabled={busy} onClick={() => void scout()}>
                <ScanLine />
                {pending === 'scout' ? 'Scanning…' : 'Scout site'}
              </button>
              <button
                disabled={!canAuto || busy}
                title="Scout first, then switch drive mode"
                onClick={toggleMode}
              >
                <Route />
                {mode === 'auto' ? 'Auto' : 'Manual'}
              </button>
              <button onClick={toggleCamera} title="Switch camera">
                <Camera />
                {camera === 'follow' ? 'Follow' : 'Orbit'}
              </button>
              <i />
            </>
          )}
          {view !== 'orbit' && (
            <>
              <label className="picker">
                <Box />
                <select
                  aria-label="Sample"
                  value={item}
                  onChange={(event) => {
                    setItem(event.target.value as Item)
                    event.target.blur()
                  }}
                >
                  {[modules, crops].map((group, i) => (
                    <optgroup key={i} label={i ? 'Crops' : 'Modules'}>
                      {Object.entries(group).map(([key, label]) => (
                        <option key={key} value={key}>
                          {label}
                        </option>
                      ))}
                    </optgroup>
                  ))}
                </select>
                <ChevronDown />
              </label>
              <button disabled={busy} className="deploy" onClick={() => void deploy(item)}>
                <Plus />
                {pending === 'deploy' ? 'Working…' : item in crops ? 'Plant' : 'Deploy'}
              </button>
            </>
          )}
          {view === 'orbit' && <span>Orbital camera</span>}
        </div>
        <div className="hints">
          {drive && (
            <>
              <kbd>W A S D</kbd> Drive <b />
            </>
          )}
          Drag to orbit <b /> Scroll to zoom <b /> {world.physics.gravity_ms2.toFixed(2)} m/s²
        </div>
      </div>
    </div>
  )
}
