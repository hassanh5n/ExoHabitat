'use client'

import dynamic from 'next/dynamic'
import { Controls } from '@/components/scene/Controls'

const Viewport = dynamic(() => import('@/scene/BabylonViewport'), { ssr: false })

export default function Home() {
  return (
    <main className="fixed inset-0 overflow-hidden">
      <Viewport />
      <Controls />
    </main>
  )
}
