import { copyFileSync, mkdirSync } from 'node:fs'
mkdirSync('public/wasm', { recursive: true })
copyFileSync('node_modules/@babylonjs/havok/lib/esm/HavokPhysics.wasm', 'public/wasm/HavokPhysics.wasm')
