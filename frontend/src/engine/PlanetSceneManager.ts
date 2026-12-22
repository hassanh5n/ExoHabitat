import HavokPhysics from '@babylonjs/havok'
import { Engine } from '@babylonjs/core/Engines/engine'
import { Scene } from '@babylonjs/core/scene'
import { ArcRotateCamera } from '@babylonjs/core/Cameras/arcRotateCamera'
import { Vector3 } from '@babylonjs/core/Maths/math.vector'
import { ShadowGenerator } from '@babylonjs/core/Lights/Shadows/shadowGenerator'
import { GlowLayer } from '@babylonjs/core/Layers/glowLayer'
import { HavokPlugin } from '@babylonjs/core/Physics/v2/Plugins/havokPlugin'
import '@babylonjs/core/Physics/joinedPhysicsEngineComponent'
import '@babylonjs/core/Physics/v2/physicsEngineComponent'
import '@babylonjs/core/Lights/Shadows/shadowGeneratorSceneComponent'
import '@babylonjs/core/Meshes/instancedMesh'
import type { WorldConfig } from '@/types/contracts'
import { viewFor, worldKey } from '@/lib/worlds'
import { loadGrid } from './grid'
import { atmosphere, sunlight } from './sky'
import { terrain, venusRelief } from './terrain'
import { chassis, rover } from './rover'
import { structures } from './structures'
import { particles, route } from './effects'

let wasm: ReturnType<typeof HavokPhysics> | undefined
function havok() {
  return (wasm ??= HavokPhysics({ locateFile: () => '/wasm/HavokPhysics.wasm' }).catch((error) => {
    wasm = undefined
    throw error
  }))
}

export class PlanetSceneManager {
  private readonly engine: Engine
  private readonly observer: ResizeObserver
  private scene?: Scene
  private loading?: AbortController
  constructor(private readonly canvas: HTMLCanvasElement) {
    this.engine = new Engine(canvas, true, { preserveDrawingBuffer: false, stencil: true })
    this.observer = new ResizeObserver(() => this.engine.resize())
    this.observer.observe(canvas)
  }

  private clear() {
    delete this.canvas.dataset.world
    this.loading?.abort()
    this.engine.stopRenderLoop()
    this.scene?.dispose()
    this.scene = undefined
  }

  async show(world: WorldConfig, status: (message: string) => void) {
    this.clear()
    const { engine, canvas } = this
    this.loading = new AbortController()
    const { signal } = this.loading
    const view = viewFor(world),
      v = world.visuals
    const drive = view === 'drive',
      orbit = view === 'orbit',
      deck = view === 'cloud'
    status('Initializing terrain and physics…')
    try {
      const [hk, grid] = await Promise.all([
        havok(),
        orbit || deck
          ? null
          : v.heightmap_id === 'venus_surface'
            ? venusRelief(v)
            : loadGrid(v.heightmap_id, v.max_elevation_m, signal),
      ])
      if (signal.aborted) return
      const scene = (this.scene = new Scene(engine))
      const g = world.physics.gravity_ms2
      if (!scene.enablePhysics(new Vector3(0, -g, 0), new HavokPlugin(true, hk)))
        throw new Error('Havok initialization failed')
      const camera = new ArcRotateCamera(
        'survey camera',
        orbit ? 0.98 : drive && v.skybox_body === 'NONE' ? 1.04 : -2.36,
        orbit ? 1.36 : deck ? 1.31 : 1.48,
        orbit ? 19 : deck ? 21 : drive ? 7.65 : 11,
        new Vector3(0, deck ? 3 : (grid?.height(0, 0) ?? 0) + 1, 0),
        scene,
      )
      camera.inputs.removeByType('ArcRotateCameraKeyboardMoveInput')
      camera.attachControl(canvas, true)
      camera.panningSensibility = 0
      camera.upperBetaLimit = orbit ? Math.PI - 0.1 : 1.53
      camera.lowerBetaLimit = 0.14
      camera.lowerRadiusLimit = orbit ? 8 : deck ? 8 : 3
      camera.upperRadiusLimit = orbit ? 36 : 60
      camera.wheelDeltaPercentage = 0.018
      camera.minZ = 0.08
      camera.maxZ = 650
      camera.fov = 0.88
      // Leave room for the wheels on portrait displays without changing orbit controls.
      const frame = () => {
        const aspect = engine.getAspectRatio(camera)
        camera.fov = Math.max(0.88, 2 * Math.atan(0.32 / aspect))
      }
      frame()
      const resize = engine.onResizeObservable.add(frame)
      scene.onDisposeObservable.add(() => resize.remove())
      const sky = atmosphere(scene, world, orbit, deck)
      const rocks = grid && terrain(scene, world, grid, drive)
      const model = drive ? await chassis(scene) : null
      if (signal.aborted) return
      const rig = model && grid ? rover(scene, camera, grid, g, model) : null
      const ribbon = drive && grid ? route(scene, grid) : null
      const dust =
        rig && v.particle_effect !== 'NONE' ? particles(rig.root, false, v.fog_color_hex) : null
      if (!orbit) {
        const glow = new GlowLayer('lamps', scene, { mainTextureRatio: 0.35, blurKernelSize: 24 })
        glow.intensity = 0.42
      }
      let shadows: ShadowGenerator | undefined
      if (rig) {
        sky.sun.shadowFrustumSize = 19
        sky.sun.shadowMinZ = 1
        sky.sun.shadowMaxZ = 65
        shadows = new ShadowGenerator(1024, sky.sun)
        shadows.usePercentageCloserFiltering = true
        shadows.bias = 0.00036
        shadows.normalBias = 0.012
        if (rocks) shadows.addShadowCaster(rocks)
        for (const mesh of rig.root.getChildMeshes())
          if (mesh.getTotalVertices() && mesh.name !== 'mote' && mesh.name !== 'particle')
            shadows.addShadowCaster(mesh, false)
      }
      const build = orbit ? null : structures(scene, grid, deck, shadows)
      let time = 0,
        ready = false
      engine.runRenderLoop(() => {
        try {
          const dt = Math.min(engine.getDeltaTime() / 1000, 0.08)
          time += dt
          sky.update(time)
          rig?.update(time, dt)
          if (rig) sky.sun.position.copyFrom(rig.root.position).addInPlace(sunlight.scale(30))
          dust?.(time)
          ribbon?.(time)
          build?.(time)
          scene.render()
          if (!ready && scene.isReady()) {
            ready = true
            canvas.dataset.world = worldKey(world)
            status('')
          }
        } catch (error) {
          this.clear()
          status(String(error))
        }
      })
    } catch (error) {
      if (!signal.aborted) {
        this.clear()
        status(String(error))
      }
    }
  }

  dispose() {
    this.observer.disconnect()
    this.clear()
    this.engine.dispose()
  }
}
