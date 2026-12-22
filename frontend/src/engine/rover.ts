import { TransformNode } from '@babylonjs/core/Meshes/transformNode'
import { PointerEventTypes } from '@babylonjs/core/Events/pointerEvents'
import { LoadAssetContainerAsync } from '@babylonjs/core/Loading/sceneLoader'
import '@babylonjs/loaders/glTF/2.0/glTFLoader'
import '@babylonjs/loaders/glTF/2.0/Extensions/KHR_mesh_quantization'
import '@babylonjs/loaders/glTF/2.0/Extensions/EXT_texture_webp'
import { Mesh } from '@babylonjs/core/Meshes/mesh'
import { VertexData } from '@babylonjs/core/Meshes/mesh.vertexData'
import { StandardMaterial } from '@babylonjs/core/Materials/standardMaterial'
import { Vector3 } from '@babylonjs/core/Maths/math.vector'
import { SpotLight } from '@babylonjs/core/Lights/spotLight'
import { PhysicsAggregate } from '@babylonjs/core/Physics/v2/physicsAggregate'
import { PhysicsShapeType } from '@babylonjs/core/Physics/v2/IPhysicsEnginePlugin'
import type { Scene } from '@babylonjs/core/scene'
import type { ArcRotateCamera } from '@babylonjs/core/Cameras/arcRotateCamera'
import { useMissionStore as store } from '@/store/useMissionStore'
import { material, part, pivot, strut } from './parts'
import { clamp, type Grid } from './grid'

const angle = (n: number) => Math.atan2(Math.sin(n), Math.cos(n))

// Local +Z is forward. The suspension origin is the center wheel contact plane.
function fallback(scene: Scene) {
  const root = new TransformNode('rover', scene)
  const shell = material(scene, 'ceramic', '#F1F0E1', 0.15, 0.42)
  const rubber = material(scene, 'tread', '#171C23', 0.05, 0.86)
  const alloy = material(scene, 'titanium', '#829199', 0.46, 0.34)
  const black = material(scene, 'graphite', '#30373E', 0.33)
  const foil = material(scene, 'thermal foil', '#ED892D', 0.36, 0.34)
  const lens = material(scene, 'optics', '#5FE8FF', 0.12, 0.2, 1.7)
  const tail = material(scene, 'rear lights', '#FF491A', 0, 0.3, 2)
  const wheels = []
  part(root, black, [0, 0.68, 0], [1.36, 0.38, 1.92])
  part(root, shell, [0, 0.935, 0], [1.55, 0.23, 2.16])
  part(root, foil, [0, 0.69, -0.97], [1.02, 0.25, 0.12])
  part(root, black, [0, 1.08, -0.51], [1.32, 0.1, 0.84])
  for (let i = -3; i <= 3; i++) part(root, alloy, [i * 0.18, 1.14, -0.51], [0.028, 0.04, 0.8])
  for (const side of [-1, 1]) {
    const x = side * 0.99
    part(root, foil, [side * 0.78, 0.94, 0.39], [0.035, 0.23, 0.54])
    part(root, tail, [side * 0.58, 0.95, -1.09], [0.22, 0.075, 0.06])
    part(root, lens, [side * 0.56, 0.95, 1.09], [0.25, 0.09, 0.05])
    const beam = new SpotLight(
      'headlamp',
      new Vector3(side * 0.56, 0.97, 1.14),
      new Vector3(0, -0.23, 1),
      0.75,
      2,
      scene,
    )
    beam.parent = root
    beam.range = 10
    beam.intensity = 3
    for (const z of [-1, 0, 1]) {
      const axle = pivot(root, 'bogie', [x, 0.355, z])
      const wheel = pivot(axle, 'wheel', [0, 0, 0])
      const link = strut(root, alloy, [x, 0.355, z], [side * 0.72, 0.81, z * 0.45], 0.112)
      part(wheel, rubber, [0, 0, 0], [0.68, 0.35, 0.68], 'round').rotation.z = Math.PI / 2
      part(wheel, alloy, [side * 0.18, 0, 0], [0.49, 0.04, 0.49], 'round').rotation.z = Math.PI / 2
      part(wheel, black, [side * 0.21, 0, 0], [0.33, 0.05, 0.33], 'round').rotation.z = Math.PI / 2
      part(wheel, foil, [side * 0.24, 0, 0], [0.14, 0.06, 0.14], 'round').rotation.z = Math.PI / 2
      const tread = []
      for (let i = 0; i < 14; i++) {
        const a = (i * Math.PI) / 7
        const bar = part(
          wheel,
          rubber,
          [0, 0.341 * Math.cos(a), 0.341 * Math.sin(a)],
          [0.36, 0.04, 0.065],
        )
        bar.rotation.x = a
        tread.push(bar)
      }
      const tire = Mesh.MergeMeshes(tread)!
      tire.setParent(wheel)
      tire.receiveShadows = true
      wheels.push({ axle, wheel, link, x, z, radius: 0.36, rest: 0.355 })
    }
  }
  const mast = pivot(root, 'mast', [0.36, 1.05, 0.61])
  part(mast, alloy, [0, 0.47, 0], [0.125, 0.94, 0.125], 'round')
  for (const y of [0.1, 0.7, 0.93]) part(mast, black, [0, y, 0], [0.19, 0.09, 0.19], 'round')
  const head = pivot(mast, 'stereo head', [0, 1.04, 0])
  part(head, shell, [0, 0, 0], [0.66, 0.29, 0.29])
  part(head, black, [0, 0, -0.15], [0.53, 0.2, 0.04])
  for (const x of [-0.18, 0.18]) {
    part(head, black, [x, 0, 0.19], [0.2, 0.16, 0.2], 'round').rotation.x = Math.PI / 2
    part(head, lens, [x, 0, 0.28], [0.11, 0.02, 0.11], 'round').rotation.x = Math.PI / 2
    part(head, alloy, [x, 0, -0.18], [0.11, 0.05, 0.11], 'round').rotation.x = Math.PI / 2
  }
  part(root, alloy, [-0.45, 1.26, 0.32], [0.1, 0.43, 0.1], 'round')
  part(root, shell, [-0.45, 1.51, 0.32], [0.53, 0.13, 0.53], 'round').rotation.z = -0.36
  strut(root, black, [-0.61, 1.04, -0.88], [-0.61, 1.92, -0.88], 0.024)
  part(root, tail, [-0.61, 1.93, -0.88], [0.05, 0.075, 0.05], 'ball')
  return { root, wheels, head }
}

// The local NASA/JPL model has one pivot per wheel. Babylon converts glTF
// into our left-handed frame by reflecting X, so forward is still +Z.
export async function chassis(scene: Scene) {
  try {
    const model = await LoadAssetContainerAsync('/perseverance.glb', scene)
    if (scene.isDisposed) return null
    const wheels = model.transformNodes.filter(node => node.name.startsWith('axle_')).map(axle => ({
      axle, wheel: axle, x: -axle.position.x, z: axle.position.z - 0.035,
      rest: axle.position.y, radius: 0.263, link: null,
    }))
    if (wheels.length !== 6) {
      model.dispose()
      throw new Error('Missing suspension pivots')
    }
    model.addAllToScene()
    const root = new TransformNode('Perseverance', scene)
    model.meshes[0].parent = root
    for (const mesh of model.meshes) mesh.receiveShadows = true
    return { root, wheels, head: null }
  } catch (error) {
    if (scene.isDisposed) return null
    console.warn('Using procedural rover', error)
    return fallback(scene)
  }
}

// Broad contact occlusion under the chassis supplements the low-angle sun map.
function contactShadow(scene: Scene, grid: Grid) {
  const mesh = new Mesh('contact', scene)
  const mat = new StandardMaterial('contact', scene)
  mat.disableLighting = true
  mat.alpha = 0.68
  mat.backFaceCulling = false
  mesh.material = mat
  mesh.hasVertexAlpha = true
  mesh.isPickable = false
  const geometry = new VertexData()
  const pos: number[] = [],
    colors: number[] = [],
    indices: number[] = []
  const n = 18
  for (let i = 0; i <= n; i++)
    for (let j = 0; j <= n; j++) {
      const x = (2 * i) / n - 1,
        z = (2 * j) / n - 1
      pos.push(x * 1.85, 0, z * 2.03)
      colors.push(0, 0, 0, Math.max(0, 1 - x * x - z * z) ** 1.5)
      const k = i * (n + 1) + j
      if (i < n && j < n) indices.push(k, k + 1, k + n + 1, k + 1, k + n + 2, k + n + 1)
    }
  geometry.positions = pos
  geometry.indices = indices
  geometry.colors = colors
  geometry.applyToMesh(mesh, true)
  return (x: number, z: number) => {
    mesh.position.set(x, grid.height(x, z), z)
    for (let i = 0; i < pos.length; i += 3)
      pos[i + 1] = grid.height(x + pos[i], z + pos[i + 2]) - mesh.position.y + 0.018
    mesh.updateVerticesData('position', pos)
  }
}

export function rover(scene: Scene, camera: ArcRotateCamera, data: Grid, gravity: number,
  model: NonNullable<Awaited<ReturnType<typeof chassis>>>) {
  const { root, wheels, head } = model
  const contact = contactShadow(scene, data)
  const hub = new TransformNode('Havok traction body', scene)
  hub.position.y = data.height(0, 0) + 0.38
  const { body } = new PhysicsAggregate(
    hub,
    PhysicsShapeType.SPHERE,
    { radius: 0.36, mass: 240, restitution: 0, friction: 0.12 },
    scene,
  )
  const keys = new Set<string>()
  const clear = () => keys.clear()
  const down = (event: KeyboardEvent) => {
    if (event.target instanceof HTMLSelectElement || event.ctrlKey || event.metaKey || event.altKey)
      return
    if (
      !['KeyW', 'KeyA', 'KeyS', 'KeyD', 'ArrowUp', 'ArrowLeft', 'ArrowRight', 'ArrowDown'].includes(
        event.code,
      )
    )
      return
    event.preventDefault()
    keys.add(event.code)
  }
  const up = (event: KeyboardEvent) => keys.delete(event.code)
  window.addEventListener('keydown', down)
  window.addEventListener('keyup', up)
  window.addEventListener('blur', clear)
  scene.onDisposeObservable.add(() => {
    window.removeEventListener('keydown', down)
    window.removeEventListener('keyup', up)
    window.removeEventListener('blur', clear)
  })
  const held = (code: string, arrow: string) => Number(keys.has(code) || keys.has(arrow))
  let speed = 0,
    yaw = 0,
    last = 0
  const position = hub.position
  const target = new Vector3(0, position.y + 0.53, 0)
  camera.setTarget(target, false, true, true)
  let framing = false
  const unsubscribe = store.subscribe((state, prev) => {
    if (state.deployed.length > prev.deployed.length && state.plan &&
        state.rover.waypoint === state.plan.path_waypoints.length) {
      framing = true
    }
  })
  scene.onDisposeObservable.add(unsubscribe)
  scene.onPointerObservable.add(() => { framing = false },
    PointerEventTypes.POINTERDOWN | PointerEventTypes.POINTERWHEEL)
  scene.onBeforePhysicsObservable.add(() => {
    const dt = Math.min(0.08, scene.getEngine().getDeltaTime() / 1000)
    const { x, y, z } = position
    const state = store.getState()
    const throttle = held('KeyW', 'ArrowUp') - held('KeyS', 'ArrowDown')
    const steer = held('KeyD', 'ArrowRight') - held('KeyA', 'ArrowLeft')
    let demand = throttle * 4
    let waypoint = state.rover.waypoint
    if (state.pending === 'scout') demand = 0
    else if (throttle || steer) {
      // A manually driven detour invalidates line-of-sight from the original path.
      if (state.plan && (throttle || waypoint < state.plan.path_waypoints.length)) {
        store.setState({ mode: 'manual', plan: null, notice: null })
        waypoint = 0
      }
      yaw += steer * dt * 1.65
    } else if (state.mode === 'auto' && state.plan) {
      const points = state.plan.path_waypoints
      while (
        waypoint < points.length &&
        Math.hypot(points[waypoint][0] - x, points[waypoint][1] - z) < 0.28
      )
        waypoint++
      if (waypoint === points.length) {
        store.setState({ mode: 'manual', notice: 'Survey site reached' })
        speed = 0
      } else {
        const dx = points[waypoint][0] - x,
          dz = points[waypoint][1] - z
        const delta = angle(Math.atan2(dx, dz) - yaw)
        yaw += Math.sign(delta) * Math.min(Math.abs(delta), dt * 2.45)
        demand = Math.min(4.5, Math.hypot(dx, dz) * 3.4) * Math.max(0, Math.cos(delta))
        if (Math.abs(delta) > 0.8) demand = 0
      }
    }
    speed += (demand - speed) * (1 - Math.exp(-dt * (demand === 0 ? 16 : 8)))
    if (state.pending === 'scout' || Math.abs(speed) < 0.005) speed = 0
    const step = Math.max(dt, 1 / 60)
    const nx = clamp(x + Math.sin(yaw) * speed * step),
      nz = clamp(z + Math.cos(yaw) * speed * step)
    // Velocity servo with gravity compensation and limited suspension travel.
    const suspension = ((data.height(nx, nz) + 0.36 - y) * 0.48) / step
    const vy = Math.max(-5, Math.min(5, suspension + gravity * step))
    body.setLinearVelocity(new Vector3((nx - x) / step, vy, (nz - z) / step))
    if (performance.now() - last > 80 || waypoint !== state.rover.waypoint) {
      last = performance.now()
      store.setState({ rover: { position: [clamp(x), clamp(z)], speed, heading: yaw, waypoint } })
    }
  })

  function update(time: number, dt: number) {
    const { x, y, z } = position,
      sin = Math.sin(yaw),
      cos = Math.cos(yaw)
    const sample = (a: number, b: number) => data.height(x + a * cos + b * sin, z - a * sin + b * cos)
    const pitch = -Math.atan2(sample(0, 1) - sample(0, -1), 2)
    const roll = Math.atan2(sample(1, 0) - sample(-1, 0), 2)
    root.position.set(x, y - 0.36, z)
    contact(x, z)
    root.rotation.set(pitch, yaw, roll)
    if (head) head.rotation.y = 0.27 * Math.sin(time * 0.66)
    for (const { axle, wheel, link, radius, rest, x: a, z: b } of wheels) {
      const offset = sample(a, b) - root.position.y + pitch * b - roll * a
      const travel = link ? 0.23 : 0.11
      axle.position.y = rest + Math.max(-travel, Math.min(travel, offset))
      if (link) link.position.y = (axle.position.y + 0.81) / 2
      wheel.rotation.x += (speed * dt) / radius
    }
    target.set(x, root.position.y + 1.12, z)
    if (framing && store.getState().camera === 'orbit') {
      const ease = 1 - Math.exp(-dt * 4)
      camera.alpha += angle(-1.36 - camera.alpha) * ease
      camera.beta += (0.94 - camera.beta) * ease
      camera.radius += (16 - camera.radius) * ease
      if (Math.abs(camera.radius - 16) < .05) framing = false
    } else if (store.getState().camera === 'follow') {
      framing = false
      camera.alpha += angle(-Math.PI / 2 - yaw - camera.alpha) * (1 - Math.exp(-dt * 4))
      camera.beta += (1.16 - camera.beta) * (1 - Math.exp(-dt * 3))
    }
    // Keep the orbit camera above local ridges when climbing or reversing.
    const r = camera.radius * Math.sin(camera.beta)
    const floor = sample(Math.cos(camera.alpha + yaw) * r, Math.sin(camera.alpha + yaw) * r) + 0.45
    camera.beta = Math.min(
      camera.beta,
      Math.acos(Math.min(0.97, Math.max(-1, (floor - target.y) / camera.radius))),
    )
  }
  return { root, update }
}
