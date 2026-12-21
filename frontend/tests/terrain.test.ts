import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { PNG } from 'pngjs'
import { grid, gridCoords, worldCoords, SIZE } from '@/engine/grid'
import { worlds, viewFor } from '@/lib/worlds'

// Computed with backend TerrainGrid.load and world_coords, row-major.
// struct.pack('<6i', *[round(v*1e6) for v in (x, height_m[r,c], z, *normals[r,c])])
const expected = {
  mars: 'af2d540e992a6e9050004ca426996d4e3ec9cc084af30c06eb830b28871f2239',
  moon: '742b7e9670bdbd4b5defc4b4d89aa7d327cb047234d85097d03484579ad50edb',
  titan: 'eace6f007e0ef562e7eaebc7b722628e131ce4377dc0d39d1bd5b1f1f2666316',
  europa: 'c8f7a2e44a9aa5892d57f4e67e276d82d4fcd5410625c7e053f5a6867933a404',
}
for (const [id, hash] of Object.entries(expected))
  test(id + ' positions and normals match all 16384 Python vertices', () => {
    const v = worlds.find((w) => w.world_id === id)!.visuals
    const png = PNG.sync.read(readFileSync('public/heightmaps/' + v.heightmap_id + '.png'))
    assert.deepEqual([png.width, png.height, png.colorType], [128, 128, 0])
    const data = grid(
      png.data.filter((_, i) => i % 4 === 0),
      v.max_elevation_m,
    )
    const bytes = Buffer.alloc(24 * SIZE * SIZE)
    for (let i = 0; i < SIZE * SIZE; i++) {
      const [x, y, z] = data.positions.slice(i * 3, i * 3 + 3)
      assert.ok(Math.abs(data.height(x, z) - y) < 1e-10)
      const coords = [x, y, z, ...data.normals.slice(i * 3, i * 3 + 3)]
      coords.forEach((n, j) => bytes.writeInt32LE(Math.round(n * 1e6), 24 * i + j * 4))
    }
    assert.equal(createHash('sha256').update(bytes).digest('hex'), hash)
  })

test('northwest origin, world coordinates, and triangle interpolation', () => {
  assert.deepEqual(worldCoords(0, 0), [-100, 100])
  assert.deepEqual(worldCoords(127, 127), [100, -100])
  assert.ok(gridCoords(0, 0).every((v) => Math.abs(v - 63.5) < 1e-12))
  const pixels = new Uint8Array(SIZE * SIZE)
  pixels[SIZE + 1] = 100
  const mesh = grid(pixels, 255)
  assert.deepEqual(mesh.indices.slice(0, 6), [0, SIZE, 1, 1, SIZE, SIZE + 1])
  assert.ok(mesh.height(...worldCoords(0.45, 0.45)) < 1e-8)
  assert.ok(Math.abs(mesh.height(...worldCoords(0.75, 0.75)) - 50) < 1e-8)
})

test('no rover on Venus, a cloud deck, the Sun or a giant', () => {
  assert.deepEqual(worlds.map(viewFor), [
    'drive',
    'drive',
    'drive',
    'hostile',
    'cloud',
    'drive',
    'orbit',
    'orbit',
    'drive',
    'orbit',
  ])
})
