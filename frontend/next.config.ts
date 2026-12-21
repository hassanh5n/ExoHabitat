import type { NextConfig } from 'next'
import path from 'node:path'

const config: NextConfig = {
  devIndicators: false,
  agentRules: false,
  experimental: { agentUpgrade: false },
  // The harness reads the existing curated JSON directly from this monorepo.
  turbopack: { root: path.resolve(process.cwd(), '..') },
}
export default config
