import { TransformNode } from '@babylonjs/core/Meshes/transformNode'
import { CreateIcoSphere } from '@babylonjs/core/Meshes/Builders/icoSphereBuilder'
import { PointLight } from '@babylonjs/core/Lights/pointLight'
import { Vector3 } from '@babylonjs/core/Maths/math.vector'
import type { Scene } from '@babylonjs/core/scene'
import type { ShadowGenerator } from '@babylonjs/core/Lights/Shadows/shadowGenerator'
import { crops, useMissionStore, type Placement } from '@/store/useMissionStore'
import { material, part, pivot, rgb, strut } from './parts'
import { clamp, type Grid } from './grid'
import { particles } from './effects'
import { sunlight } from './sky'

const lampColor = {
  OPERATIONAL: '#6CFFE5',
  UNPOWERED: '#FFA537',
  FROZEN: '#B9F5FF',
  CRUSHED_OR_MELTED: '#FF3109',
  TOXIC_WILT: '#DEAC3B',
  RADIATION_DAMAGED: '#BA56FF',
}

function prefab(scene: Scene, { item, visual }: Placement) {
  const root = new TransformNode(item, scene)
  const frozen = visual === 'FROZEN',
    crushed = visual === 'CRUSHED_OR_MELTED'
  const powered = visual === 'OPERATIONAL'
  const shell = material(
    scene,
    'ceramic',
    frozen ? '#A6DEFF' : crushed ? '#A53220' : visual === 'RADIATION_DAMAGED' ? '#643E76' : '#E8E6DB',
    0.14,
    0.45,
    frozen ? 0.42 : crushed ? 0.6 : 0,
  )
  const metal = material(scene, 'frame', '#4C535B', 0.35, 0.48)
  const glow = material(scene, 'status', lampColor[visual], 0, 0.5, 1)
  const orange = material(scene, 'insulation', '#ED862D', 0.25, 0.5, powered ? 0.34 : 0)
  const base = part(root, metal, [0, 0.12, 0], [2.4, 0.32, 2.4], 'round')
  part(root, glow, [0, 0.29, 0], [2.34, 0.07, 2.34], 'round')
  const motor = pivot(root, 'actuator', [0, 0, 0])
  switch (item) {
    case 'pressurized_dome': {
      base.scaling.set(2.5, 1, 2.5)
      const glass = material(scene, 'pressure shell', '#A9E4ED', 0.13, 0.2, 0.22)
      glass.alpha = 0.31
      for (const mat of [glass, shell]) {
        const dome = CreateIcoSphere('geodesic shell', { radius: 2.94, subdivisions: 4 }, scene)
        dome.position.y = 0.25
        dome.material = mat
        dome.parent = root
      }
      shell.wireframe = true
      part(root, metal, [0, 0.24, 0], [6, 0.36, 6], 'round')
      part(root, orange, [0, 0.47, 0], [5.88, 0.14, 5.88], 'round')
      part(root, metal, [0, 1, -2.76], [1.9, 2, 1.25])
      part(root, glow, [0, 1, -3.4], [1.49, 1.82, 0.05])
      part(root, metal, [0, 1, -3.44], [1.33, 1.69, 0.06])
      part(root, orange, [0, 1.53, -3.49], [0.87, 0.29, 0.03])
      const light = new PointLight('cabin', new Vector3(0, 1.52, 0), scene)
      light.parent = root
      light.diffuse = rgb('#FFAB51')
      light.range = 5
      light.intensity = powered ? 5 : 0
      break
    }
    case 'solar_array': {
      part(root, shell, [0, 1.62, 0], [0.26, 3, 0.26], 'round')
      const panel = pivot(root, 'sun tracker', [0, 3, 0])
      panel.rotation.set(Math.acos(sunlight.y), Math.atan2(sunlight.x, sunlight.z), 0)
      const pv = material(scene, 'photovoltaics', '#244279', 0.7, 0.2, 0.21)
      part(panel, shell, [0, 0, 0], [6.5, 0.1, 3.7])
      for (let i = 0; i < 8; i++)
        for (let j = 0; j < 4; j++) {
          for (const side of [-1, 1])
            part(panel, pv, [(i - 3.5) * 0.8, side * 0.066, (j - 1.5) * 0.9], [0.77, 0.048, 0.86])
        }
      break
    }
    case 'nuclear_rtg':
      part(root, orange, [0, 1.22, 0], [1.04, 1.87, 1.04], 'round')
      for (let i = 0; i < 10; i++)
        part(root, metal, [0, 1.2, 0], [1.83, 1.71, 0.075]).rotation.y = (i * Math.PI) / 10
      part(root, shell, [0, 2.2, 0], [1.16, 0.15, 1.16], 'round')
      break
    case 'battery_bank':
      for (const x of [-0.72, 0, 0.72]) {
        part(root, shell, [x, 0.94, 0], [0.64, 1.27, 1.3])
        part(root, metal, [x, 1.6, 0], [0.64, 0.14, 1.31])
        for (let i = 0; i < 4; i++) part(root, glow, [x, 0.72 + i * 0.18, -0.66], [0.35, 0.09, 0.04])
      }
      break
    case 'ice_drill':
      for (let i = 0; i < 3; i++) {
        const a = (i * Math.PI * 2) / 3
        strut(root, shell, [Math.cos(a) * 1.3, 0.18, Math.sin(a) * 1.3], [0, 3.2, 0], 0.17)
      }
      part(root, orange, [0, 3, 0], [0.83, 0.78, 0.83], 'round')
      part(motor, metal, [0, 1.24, 0], [0.22, 2.68, 0.22], 'round')
      for (let i = 0; i < 22; i++)
        part(motor, shell, [0, 0.37 + i * 0.093, 0], [0.53, 0.08, 0.13]).rotation.y = i * 0.63
      break
    case 'aerostat_platform':
      base.scaling.set(4.6, 1, 4.6)
      part(root, shell, [0, 7, 0], [9, 4, 4.6], 'ball')
      part(root, orange, [0, 7, 0], [0.61, 4.04, 4.63], 'ball')
      for (const side of [-1, 1])
        for (const sign of [-1, 1]) {
          strut(root, metal, [4 * side, 0.23, 2 * sign], [2.6 * side, 6, sign], 0.065)
          part(root, orange, [4 * side, 0.21, 2 * sign], [0.76, 0.6, 0.76], 'round')
        }
      break
    case 'regolith_scrubber':
      for (const x of [-0.55, 0.55]) {
        part(root, shell, [x, 1.24, 0], [0.91, 1.89, 0.91], 'round')
        for (const y of [0.63, 1.87]) part(root, orange, [x, y, 0], [0.94, 0.15, 0.94], 'round')
        part(root, metal, [x, 2.25, 0], [0.45, 0.24, 0.45], 'round')
      }
      part(root, metal, [0, 2.39, 0], [1.29, 0.19, 0.22])
      break
    default: {
      const rack = item === 'hydroponic_bay'
      const grow = rack ? material(scene, 'LED', '#C84BFF', 0.1, 0.3, powered ? 2 : 0) : glow
      const leaves = material(
        scene,
        'pods',
        powered ? '#73B233' : frozen ? '#C2EDFF' : '#91612D',
        0,
        0.84,
        0.12,
      )
      if (rack) for (const side of [-1, 1]) part(root, shell, [side, 1.28, 0], [0.11, 2, 1.26])
      for (const y of rack ? [0.4, 1.3] : [0.4]) {
        part(root, metal, [0, y, 0], [2, 0.18, 1.26])
        if (rack) part(root, grow, [0, y + 0.8, 0], [2, 0.08, 1.22])
        for (let i = 0; i < 5; i++) {
          const x = (i - 2) * 0.36
          part(root, shell, [x, y + 0.16, 0], [0.34, 0.22, 0.34], 'round')
          const h = item === 'dwarf_wheat' ? 0.82 : item === 'extremophile_lichen' ? 0.13 : 0.39
          for (const side of [-1, 1])
            part(
              motor,
              leaves,
              [x + side * 0.06, y + 0.27 + h * 0.34, 0],
              [0.17, h, 0.29],
              'ball',
            ).rotation.z = side * (visual === 'TOXIC_WILT' ? 1.45 : 0.4)
        }
      }
    }
  }
  if (!powered) part(root, glow, [0, 3.6, 0], [0.34, 0.34, 0.34]).rotation.z = 0.78
  const vapor = frozen || (item === 'ice_drill' && powered) ? particles(root, true, '#ACEDFF') : null
  const color = rgb(lampColor[visual])
  const materials = new Set(root.getChildMeshes().map((mesh) => mesh.material))
  for (const mat of [shell, metal, glow, orange]) materials.add(mat)
  return {
    root,
    glow,
    scale: 1,
    dispose: () => {
      root.dispose()
      materials.forEach((mat) => mat?.dispose())
    },
    animate: (t: number, scale: number) => {
      root.scaling.setAll(scale * Math.min(1, t * 2.8))
      if (crushed) root.scaling.y *= 0.32
      const strength = powered
        ? 1.7
        : visual === 'UNPOWERED'
          ? 0.08 + 0.64 * Math.max(0, Math.sin(t * 18)) ** 8
          : 1.4 + Math.sin(t * 6)
      color.scaleToRef(strength, glow.emissiveColor)
      if (powered && item === 'ice_drill') motor.rotation.y = t * 4
      else if (powered) motor.rotation.z = Math.sin(t * 2) * 0.017
      vapor?.(t)
    },
  }
}

export function structures(scene: Scene, grid: Grid | null, deck: boolean, shadows?: ShadowGenerator) {
  const models = new Map<Placement, ReturnType<typeof prefab> & { start: number }>()
  const platform = deck
    ? prefab(scene, { item: 'aerostat_platform', position: [0, 0], visual: 'OPERATIONAL' })
    : null
  let elapsed = 0
  const unsubscribe = useMissionStore.subscribe((state, prev) => {
    if (state.deployed === prev.deployed && state.failed === prev.failed) return
    if (prev.failed) {
      models.get(prev.failed)?.dispose()
      models.delete(prev.failed)
    }
    const list = state.failed ? [...state.deployed, state.failed] : state.deployed
    list.forEach((p, index) => {
      if (models.has(p)) return
      if (platform && p.item === 'aerostat_platform') {
        platform.glow.emissiveColor = rgb(lampColor[p.visual])
        return
      }
      const model = prefab(scene, p)
      for (const mesh of model.root.getChildMeshes()) {
        if (mesh.material?.alpha === 1 && !mesh.material.wireframe) shadows?.addShadowCaster(mesh)
      }
      const [x, z] = p.position
      const prior = list.slice(0, index)
      const slot = prior.filter(
        (other) => Math.hypot(other.position[0] - x, other.position[1] - z) < 3,
      ).length
      // Reserve the center of a surveyed pad for the arriving rover.
      const surveyed = state.plan && state.plan.best_site[0] === x && state.plan.best_site[1] === z
      const a = surveyed ? (slot - 1) * 1.26 : slot * 2.4,
        r = surveyed ? 6 + 5 * Math.floor(slot / 5) : slot ? 6 * Math.sqrt(slot) : 0
      const u = clamp(x + Math.sin(a) * r),
        v = clamp(z + Math.cos(a) * r)
      const shelter = prior.findLast((other) => other.item === 'pressurized_dome')
      const cabin = shelter && models.get(shelter)
      if (cabin && (p.item in crops || p.item === 'hydroponic_bay')) {
        model.root.parent = cabin.root
        model.scale = 0.65
        model.root.position.set(Math.sin(a) * 1.24, 0.54, Math.cos(a) * 1.24)
      } else if (platform) {
        model.root.parent = platform.root
        model.root.position.set(Math.sin(a) * 2.4, 0.28, Math.cos(a) * 2.4)
      } else model.root.position.set(u, grid?.height(u, v) ?? 0, v)
      models.set(p, { ...model, start: elapsed })
    })
  })
  scene.onDisposeObservable.add(unsubscribe)
  return (time: number) => {
    elapsed = time
    if (platform) platform.root.position.y = Math.sin(time * 0.61) * 0.28
    models.forEach((model) => model.animate(time - model.start, model.scale))
  }
}
