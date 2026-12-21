import { Mesh } from '@babylonjs/core/Meshes/mesh'
import { VertexData } from '@babylonjs/core/Meshes/mesh.vertexData'
import { CreateIcoSphere } from '@babylonjs/core/Meshes/Builders/icoSphereBuilder'
import '@babylonjs/core/Meshes/thinInstanceMesh'
import { Matrix, Quaternion, Vector3 } from '@babylonjs/core/Maths/math.vector'
import { RawTexture } from '@babylonjs/core/Materials/Textures/rawTexture'
import { Texture } from '@babylonjs/core/Materials/Textures/texture'
import { PhysicsAggregate } from '@babylonjs/core/Physics/v2/physicsAggregate'
import { PhysicsShapeType } from '@babylonjs/core/Physics/v2/IPhysicsEnginePlugin'
import type { Scene } from '@babylonjs/core/scene'
import type { WorldConfig, WorldVisuals } from '@/types/contracts'
import { material, randomSource } from './parts'
import { worldCoords, SIZE, grid, type Grid } from './grid'

// No survey PNG exists for Venus. This scenery is never used by the scout.
export function venusRelief(v: WorldVisuals) {
  const rand = randomSource(v.terrain_seed)
  const pixels = Uint8Array.from({ length: SIZE * SIZE }, (_, i) => {
    const [x, z] = worldCoords(Math.floor(i / SIZE), i % SIZE)
    return 95 + Math.sin(x * 0.14 + Math.cos(z * 0.08)) * 32 + Math.cos(z * 0.12) * 31 + rand() * 9
  })
  return grid(pixels, v.max_elevation_m)
}

// Tileable, seeded multiscale grit. This affects albedo only, never navigation.
function regolith(scene: Scene, rand: () => number, ice: boolean) {
  const n = 512,
    noise = new Float32Array(n * n)
  for (let step = 1; step <= 128; step *= 2) {
    const w = n / step
    const source = Float32Array.from({ length: w * w }, () => rand() - 0.5)
    const sample = (x: number, y: number) => source[(y % w) * w + (x % w)]
    for (let i = 0; i < n * n; i++) {
      const u = (i % n) / step,
        v = Math.floor(i / n) / step
      const x = Math.floor(u),
        y = Math.floor(v),
        a = u - x,
        b = v - y
      noise[i] +=
        ((1 - a) * ((1 - b) * sample(x, y) + b * sample(x, y + 1)) +
          a * ((1 - b) * sample(x + 1, y) + b * sample(x + 1, y + 1))) *
        (step === 1 ? 1.6 : 0.62)
    }
  }
  const pixels = new Uint8Array(n * n * 4)
  for (let i = 0; i < noise.length; i++) {
    const t = Math.min(255, Math.max(60, 196 + noise[i] * 59))
    const crack =
      ice &&
      Math.abs(Math.sin((((i % n) + Math.floor(i / n)) * Math.PI * 2) / n + noise[i] * 0.24)) < 0.035
    pixels.set(crack ? [159, 90, 68, 255] : [t, t, t, 255], i * 4)
  }
  const texture = RawTexture.CreateRGBATexture(pixels, n, n, scene)
  texture.wrapU = texture.wrapV = Texture.WRAP_ADDRESSMODE
  return texture
}

export function terrain(scene: Scene, world: WorldConfig, data: Grid, drivable: boolean) {
  const v = world.visuals,
    rand = randomSource(v.terrain_seed)
  const ground = new Mesh('survey terrain', scene)
  const geometry = new VertexData()
  geometry.positions = data.positions
  geometry.normals = data.normals
  geometry.indices = data.indices
  geometry.uvs = data.uvs
  geometry.applyToMesh(ground)
  const surface = material(scene, 'regolith', v.ground_albedo_hex, 0, v.ground_roughness)
  surface.albedoTexture = regolith(scene, rand, world.world_id === 'europa')
  ground.material = surface
  ground.receiveShadows = true
  if (drivable) new PhysicsAggregate(ground, PhysicsShapeType.MESH, { mass: 0, friction: 0.8 }, scene)

  // Decorative terrain outside the 200 m survey square. Stitch its inner
  // perimeter to the exact boundary vertices. No collider or scout cells here.
  const rim: number[] = [],
    triangles: number[] = [],
    uv: number[] = []
  const edge = SIZE - 1,
    count = edge * 4
  for (let layer = 0; layer <= 24; layer++) {
    for (let i = 0; i < count; i++) {
      const k = i % edge
      const [x, z] =
        i < edge
          ? worldCoords(0, k)
          : i < 2 * edge
            ? worldCoords(k, edge)
            : i < 3 * edge
              ? worldCoords(edge, edge - k)
              : worldCoords(edge - k, 0)
      const a = (i / count) * Math.PI * 2
      const ridge =
        0.5 +
        0.22 * Math.sin(13 * a + layer * 0.16) +
        0.09 * Math.sin(31 * a) +
        0.06 * Math.cos(61 * a) +
        rand() * 0.14
      const scale = 1 + layer * 0.065
      const blend = Math.min(1, layer / 9)
      rim.push(
        x * scale,
        data.height(x, z) * (1 - blend) + blend * (ridge * 40 + layer * 0.53),
        z * scale,
      )
      uv.push((x * scale) / 15, (z * scale) / 15)
      if (layer) {
        const p = (layer - 1) * count + i,
          q = (layer - 1) * count + ((i + 1) % count)
        triangles.push(p, q, p + count, q, q + count, p + count)
      }
    }
  }
  const belt = new Mesh('horizon', scene),
    outer = new VertexData(),
    normals: number[] = []
  VertexData.ComputeNormals(rim, triangles, normals)
  outer.positions = rim
  outer.indices = triangles
  outer.normals = normals
  outer.uvs = uv
  outer.applyToMesh(belt)
  belt.material = surface

  const stones = CreateIcoSphere('scree', { radius: 1, subdivisions: 1, flat: true }, scene)
  const stone = material(scene, 'weathered rock', v.ground_albedo_hex, 0, v.ground_roughness)
  stone.albedoColor = surface.albedoColor.scale(0.58)
  stones.material = stone
  stones.receiveShadows = true
  const matrices = []
  for (let i = 0; i < 3800; i++) {
    const spread = i < 900 ? 22 : 99
    const x = (rand() * 2 - 1) * spread,
      z = (rand() * 2 - 1) * spread
    if (Math.hypot(x, z) < 2.6) continue
    const size = 0.025 + rand() ** 6 * (spread === 22 ? 0.22 : 0.75)
    const matrix = Matrix.Compose(
      new Vector3(size, size * (0.3 + rand() * 0.6), size * 0.8),
      Quaternion.RotationYawPitchRoll(rand() * 6, 0.25 * rand(), 0.3 * rand()),
      new Vector3(x, data.height(x, z), z),
    )
    matrices.push(...matrix.asArray())
  }
  stones.thinInstanceSetBuffer('matrix', new Float32Array(matrices), 16)
  if (world.world_id === 'titan') {
    const lake = new Mesh('methane basins', scene)
    const water = new VertexData()
    water.positions = [-100, 0.68, 100, -100, 0.68, -100, 100, 0.68, 100, 100, 0.68, -100]
    water.indices = [0, 1, 2, 2, 1, 3]
    water.normals = [0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 1, 0]
    water.applyToMesh(lake)
    lake.material = material(scene, 'methane', '#384348', 0.21, 0.08)
  }
  return stones
}
