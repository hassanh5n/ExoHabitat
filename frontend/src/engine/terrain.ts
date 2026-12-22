import { Mesh } from '@babylonjs/core/Meshes/mesh'
import { VertexData } from '@babylonjs/core/Meshes/mesh.vertexData'
import { CreateIcoSphere } from '@babylonjs/core/Meshes/Builders/icoSphereBuilder'
import '@babylonjs/core/Meshes/thinInstanceMesh'
import { Matrix, Quaternion, Vector3 } from '@babylonjs/core/Maths/math.vector'
import { RawTexture } from '@babylonjs/core/Materials/Textures/rawTexture'
import { Texture } from '@babylonjs/core/Materials/Textures/texture'
import { MaterialPluginBase } from '@babylonjs/core/Materials/materialPluginBase'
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

// Layer wind ripples, exposed strata and grit in world space. Keep the PBR
// lighting path so shadows, roughness and the scene's fog work on every layer.
class Sediment extends MaterialPluginBase {
  override getCustomCode(stage: string) {
    if (stage !== 'fragment') return null
    return {
      CUSTOM_FRAGMENT_BEFORE_LIGHTS: `
        #ifdef ALBEDO
        vec2 bed = vPositionW.xz;
        vec2 drift = mat2(.81,.58,-.58,.81)*bed;
        float grain = texture2D(albedoSampler, drift*.32).r;
        float sedimentMask = texture2D(albedoSampler, bed*.017).r;
        float slope = 1.-clamp(geometricNormalW.y,0.,1.);
        float rock = smoothstep(.025,.25,slope + .19*(sedimentMask-.75));
        float phase = drift.x*18. + sin(drift.y*2.3) + sedimentMask*24.;
        float sand = (1.-rock)*(1.-smoothstep(.2,2.4,fwidth(phase)));
        float strata = sin(vPositionW.y*2. + sedimentMask*19. + grain*3.);
        normalW = normalize(normalW + vec3(.81,0.,-.58)*cos(phase)*sand*.075);
        surfaceAlbedo *= clamp(1.56 + 1.7*(sedimentMask-.75) + 1.2*(grain-.75),.56,2.1);
        surfaceAlbedo *= mix(vec3(1. + .08*sin(phase)*sand),
                             vec3(.62,.68,.73) + .068*strata, rock);
        #endif
      `,
    }
  }
}

// Tileable, seeded multiscale relief. Normals affect light only, never navigation.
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
  const pixels = new Uint8Array(n * n * 4), normals = new Uint8Array(pixels.length)
  const height = (x: number, y: number) => noise[((y + n) % n) * n + ((x + n) % n)]
  for (let i = 0; i < noise.length; i++) {
    const x = i % n, y = Math.floor(i / n)
    const t = Math.min(255, Math.max(60, 196 + noise[i] * 46))
    const crack =
      ice &&
      Math.abs(Math.sin((((i % n) + Math.floor(i / n)) * Math.PI * 2) / n + noise[i] * 0.24)) < 0.035
    pixels.set(crack ? [159, 90, 68, 255] : [t, t, t, 255], i * 4)
    const dx = (height(x-1,y) - height(x+1,y)) * .27
    const dy = (height(x,y-1) - height(x,y+1)) * .27
    const scale = 127 / Math.hypot(dx,dy,1)
    normals.set([128 + dx*scale,128 + dy*scale,128 + scale,255],i*4)
  }
  const tile = (bytes: Uint8Array) => {
    const texture = RawTexture.CreateRGBATexture(bytes, n, n, scene)
    texture.wrapU = texture.wrapV = Texture.WRAP_ADDRESSMODE
    texture.anisotropicFilteringLevel = 8
    return texture
  }
  return { color: tile(pixels), bump: tile(normals) }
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
  if (world.world_id === 'mars') {
    surface.albedoColor.r *= .84
    surface.albedoColor.g *= 1.18
    surface.albedoColor.b *= 1.36
  }
  const detail = regolith(scene, rand, world.world_id === 'europa')
  surface.albedoTexture = detail.color
  surface.bumpTexture = detail.bump
  new Sediment(surface, 'sediment', 200, {}, true, true)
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
  for (let layer = 0; layer <= 44; layer++) {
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
        0.24 * Math.sin(7 * a + layer * 0.14) +
        0.12 * Math.sin(19 * a + layer * 0.24) +
        0.055 * Math.cos(49 * a + layer * 0.35) +
        0.027 * Math.sin(119 * a) + rand() * 0.036
      const scale = 1 + layer * 0.043
      const blend = Math.min(1, layer / 12)
      rim.push(
        x * scale,
        data.height(x, z) * (1 - blend) + blend * (ridge * 43 + layer * .62),
        z * scale,
      )
      uv.push((x * scale) / 10, (z * scale) / 10)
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

  const stones = CreateIcoSphere('scree', { radius: 1, subdivisions: 2, flat: false }, scene)
  const vertices = stones.getVerticesData('position')!
  for (let i = 0; i < vertices.length; i += 3) {
    const x = vertices[i], y = vertices[i+1], z = vertices[i+2]
    const scale = 1 + .16 * Math.sin(4*x + 3*z) * Math.cos(6*y + x)
    vertices[i] = x * scale + .17*y
    vertices[i+1] = Math.min(.77 + .09*z, y * scale)
    vertices[i+2] = z * scale
  }
  stones.setVerticesData('position', vertices)
  const stoneNormals: number[] = []
  VertexData.ComputeNormals(vertices, stones.getIndices()!, stoneNormals)
  stones.setVerticesData('normal', stoneNormals)
  const stone = material(scene, 'weathered rock', v.ground_albedo_hex, 0, v.ground_roughness)
  stone.albedoColor = surface.albedoColor.scale(0.93)
  stone.albedoTexture = detail.color
  stone.bumpTexture = detail.bump
  stones.material = stone
  stones.receiveShadows = true
  // Keep the more detailed geometry and shadow pass for larger rocks.
  const grit = CreateIcoSphere('gravel', { radius: 1, subdivisions: 1, flat: false }, scene)
  grit.material = stone
  grit.receiveShadows = true
  const blocks = { matrices: [] as number[], colors: [] as number[] }
  const pebbles = { matrices: [] as number[], colors: [] as number[] }
  for (let i = 0; i < 4600; i++) {
    const spread = i < 1700 ? 22 : 99
    const x = (rand() * 2 - 1) * spread,
      z = (rand() * 2 - 1) * spread
    if (Math.hypot(x, z) < 2.1) continue
    const size = 0.017 + rand() ** 7 * (spread === 22 ? 0.32 : 0.84)
    const { matrices, colors } = size > .115 ? blocks : pebbles
    const shade = .4 + rand() * .95
    colors.push(shade, shade, shade, 1)
    const matrix = Matrix.Compose(
      new Vector3(size, size * (0.3 + rand() * 0.6), size * 0.8),
      Quaternion.RotationYawPitchRoll(rand() * 6, 0.25 * rand(), 0.3 * rand()),
      new Vector3(x, data.height(x, z), z),
    )
    matrices.push(...matrix.asArray())
  }
  for (const [mesh, batch] of [[stones, blocks], [grit, pebbles]] as const) {
    mesh.thinInstanceSetBuffer('matrix', new Float32Array(batch.matrices), 16)
    mesh.thinInstanceSetBuffer('color', new Float32Array(batch.colors), 4)
  }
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
