import { Vector3 } from '@babylonjs/core/Maths/math.vector'
import { TransformNode } from '@babylonjs/core/Meshes/transformNode'
import { CreateTube } from '@babylonjs/core/Meshes/Builders/tubeBuilder'
import { CreateTorus } from '@babylonjs/core/Meshes/Builders/torusBuilder'
import { CreateSphere } from '@babylonjs/core/Meshes/Builders/sphereBuilder'
import { useMissionStore } from '@/store/useMissionStore'
import type { Scene } from '@babylonjs/core/scene'
import { material, randomSource } from './parts'
import type { Grid } from './grid'

// A piecewise linear spline preserves A* line-of-sight at tight corners.
export function route(scene: Scene, grid: Grid) {
  const cyan = material(scene, 'scout', '#32F6FF', 0, 0.4, 2)
  let root: TransformNode | undefined
  let marker: ReturnType<typeof CreateTorus> | undefined
  const unsubscribe = useMissionStore.subscribe(({ plan, rover }, before) => {
    if (plan && rover.waypoint >= plan.path_waypoints.length && root) {
      root.dispose()
      root = marker = undefined
      return
    }
    if (plan === before.plan) return
    root?.dispose()
    marker = undefined
    if (!plan) return
    root = new TransformNode('route', scene)
    const points = plan.path_waypoints
    const path: Vector3[] = []
    for (let i = 1; i < points.length; i++) {
      const [a, b] = points[i - 1],
        [x, z] = points[i]
      const steps = Math.ceil(Math.hypot(x - a, z - b) / 0.22)
      for (let j = 0; j < steps; j++) {
        const u = a + ((x - a) * j) / steps,
          v = b + ((z - b) * j) / steps
        path.push(new Vector3(u, grid.height(u, v) + 0.35, v))
      }
    }
    const [x, z] = plan.best_site
    const goal = new Vector3(x, grid.height(x, z) + 0.35, z)
    if (path.length) {
      const tube = CreateTube('A*', { path: [...path, goal], radius: 0.045, tessellation: 6 }, scene)
      tube.material = cyan
      tube.parent = root
    }
    marker = CreateTorus('landing pad', { diameter: 3.8, thickness: 0.085, tessellation: 64 }, scene)
    marker.parent = root
    marker.position.copyFrom(goal)
    const flag = CreateTube(
      'beacon',
      { path: [goal, goal.add(new Vector3(0, 3, 0))], radius: 0.04 },
      scene,
    )
    flag.material = cyan
    flag.parent = root

    marker.material = cyan
  })
  scene.onDisposeObservable.add(unsubscribe)
  return (time: number) => marker?.scaling.setAll(1 + 0.09 * Math.sin(time * 4))
}

export function particles(parent: TransformNode, vapor: boolean, hex: string) {
  const scene = parent.getScene(),
    rand = randomSource(731)
  const mat = material(scene, 'mist', hex, 0, 1, 0.4)
  mat.alpha = vapor ? 0.23 : 0.17
  const seed = CreateSphere('particle', { diameter: 1, segments: 3 }, scene)
  seed.material = mat
  seed.parent = parent
  const motes = Array.from({ length: vapor ? 14 : 86 }, (_, i) => {
    const mesh = i === 0 ? seed : seed.createInstance('mote')
    mesh.parent = parent
    mesh.position.set(rand() - 0.5, rand(), rand() - 0.5)
    mesh.scaling.set(vapor ? 0.18 : 0.08, vapor ? 0.19 : 0.018, vapor ? 0.18 : 0.022)
    return mesh
  })
  return (time: number) => {
    motes.forEach((mesh, i) => {
      if (vapor) mesh.position.y = (time * 0.8 + i * 0.27) % 1.5
      else {
        mesh.position.x = ((time * 2 + i * 19.1) % 36) - 18
        mesh.position.y = (i * 7.31) % 6
        mesh.position.z = ((i * 3.17) % 36) - 18
      }
    })
  }
}
