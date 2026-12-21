import { Color3 } from '@babylonjs/core/Maths/math.color'
import { Vector3, Quaternion } from '@babylonjs/core/Maths/math.vector'
import { PBRMaterial } from '@babylonjs/core/Materials/PBR/pbrMaterial'
import { CreateBox } from '@babylonjs/core/Meshes/Builders/boxBuilder'
import { CreateCylinder } from '@babylonjs/core/Meshes/Builders/cylinderBuilder'
import { CreateSphere } from '@babylonjs/core/Meshes/Builders/sphereBuilder'
import { TransformNode } from '@babylonjs/core/Meshes/transformNode'
import type { Scene } from '@babylonjs/core/scene'

export const rgb = (hex: string) => Color3.FromHexString(hex)
export function material(
  scene: Scene,
  name: string,
  hex: string,
  metal = 0,
  roughness = 0.65,
  glow = 0,
) {
  const mat = new PBRMaterial(name, scene)
  mat.albedoColor = rgb(hex).toLinearSpace()
  mat.metallic = metal
  mat.roughness = roughness
  mat.emissiveColor = mat.albedoColor.scale(glow)
  return mat
}

type Triple = [number, number, number]
export function pivot(parent: TransformNode, name: string, at: Triple) {
  const node = new TransformNode(name, parent.getScene())
  node.parent = parent
  node.position.set(...at)
  return node
}

export function part(
  parent: TransformNode,
  mat: PBRMaterial,
  at: Triple,
  [width, height, depth]: Triple,
  kind: 'box' | 'round' | 'ball' = 'box',
) {
  const scene = parent.getScene()
  const mesh =
    kind === 'box'
      ? CreateBox(mat.name, { width, height, depth }, scene)
      : kind === 'ball'
        ? CreateSphere(
            mat.name,
            { diameterX: width, diameterY: height, diameterZ: depth, segments: 18 },
            scene,
          )
        : CreateCylinder(mat.name, { diameter: width, height, tessellation: 32 }, scene)
  mesh.parent = parent
  mesh.position.set(...at)
  mesh.material = mat
  mesh.receiveShadows = true
  return mesh
}

export function strut(
  parent: TransformNode,
  mat: PBRMaterial,
  start: Triple,
  end: Triple,
  diameter: number,
) {
  const a = new Vector3(...start),
    b = new Vector3(...end)
  const rod = part(
    parent,
    mat,
    [(a.x + b.x) / 2, (a.y + b.y) / 2, (a.z + b.z) / 2],
    [diameter, Vector3.Distance(a, b), diameter],
    'round',
  )
  rod.rotationQuaternion = Quaternion.FromUnitVectorsToRef(
    Vector3.Up(),
    b.subtract(a).normalize(),
    new Quaternion(),
  )
  return rod
}

export function randomSource(seed: number) {
  return () => {
    seed = (Math.imul(1664525, seed) + 1013904223) >>> 0
    return seed / 4294967296
  }
}
