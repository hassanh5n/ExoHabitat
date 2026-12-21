import type { Position } from '@/types/contracts'

export const SIZE = 128
export const HALF = 100
const STEP = (2 * HALF) / (SIZE - 1)
export const clamp = (n: number) => Math.max(-HALF, Math.min(HALF, n))

export function worldCoords(row: number, col: number): Position {
  return [col * STEP - HALF, HALF - row * STEP]
}

export function gridCoords(x: number, z: number): [row: number, col: number] {
  return [(HALF - z) / STEP, (HALF + x) / STEP]
}

// One vertex per PNG byte. Do not flip V, transpose, or normalize to local extrema.
export function grid(bytes: Uint8Array, elevation: number) {
  if (bytes.length !== SIZE * SIZE) throw new Error('Expected a 128 × 128 heightmap')
  const y = (row: number, col: number) => bytes[row * SIZE + col] * (elevation / 255)
  const positions: number[] = [],
    normals: number[] = [],
    indices: number[] = [],
    uvs: number[] = []
  for (let r = 0; r < SIZE; r++) {
    for (let c = 0; c < SIZE; c++) {
      const [x, z] = worldCoords(r, c)
      positions.push(x, y(r, c), z)
      uvs.push(x / 10, z / 10)
      const l = Math.max(0, c - 1),
        right = Math.min(SIZE - 1, c + 1)
      const top = Math.max(0, r - 1),
        bottom = Math.min(SIZE - 1, r + 1)
      const dx = (y(r, right) - y(r, l)) / ((right - l) * STEP)
      const dz = (y(top, c) - y(bottom, c)) / ((bottom - top) * STEP)
      const length = Math.hypot(dx, 1, dz)
      normals.push(-dx / length, 1 / length, -dz / length)
      if (r < SIZE - 1 && c < SIZE - 1) {
        const a = r * SIZE + c
        indices.push(a, a + SIZE, a + 1, a + 1, a + SIZE, a + SIZE + 1)
      }
    }
  }

  // Same diagonal as the render mesh and Havok collider, including the last row/column.
  function height(x: number, z: number) {
    const [row, col] = gridCoords(clamp(x), clamp(z))
    const r = Math.min(SIZE - 2, Math.floor(row)),
      c = Math.min(SIZE - 2, Math.floor(col))
    const u = col - c,
      v = row - r
    const b = y(r, c + 1),
      d = y(r + 1, c)
    return u + v <= 1
      ? y(r, c) * (1 - u - v) + b * u + d * v
      : y(r + 1, c + 1) * (u + v - 1) + b * (1 - v) + d * (1 - u)
  }
  return { positions, normals, indices, uvs, height }
}

export type Grid = ReturnType<typeof grid>

export async function loadGrid(id: string, elevation: number, signal: AbortSignal) {
  if (!/^[a-zA-Z0-9_]+$/.test(id)) throw new Error('Invalid heightmap ID')
  const response = await fetch('/heightmaps/' + id + '.png', { signal })
  if (!response.ok) throw new Error('Heightmap unavailable for ' + id)
  const image = await createImageBitmap(await response.blob(), { colorSpaceConversion: 'none' })
  try {
    if (image.width !== SIZE || image.height !== SIZE) throw new Error('Invalid terrain dimensions')
    const context = new OffscreenCanvas(SIZE, SIZE).getContext('2d')!
    context.drawImage(image, 0, 0)
    const rgba = context.getImageData(0, 0, SIZE, SIZE).data
    return grid(
      Uint8Array.from({ length: SIZE * SIZE }, (_, i) => rgba[4 * i]),
      elevation,
    )
  } finally {
    image.close()
  }
}
