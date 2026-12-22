'use client'

import { useEffect, useRef, useState } from 'react'
import { useMissionStore } from '@/store/useMissionStore'

export default function BabylonViewport() {
  const ref = useRef<HTMLCanvasElement>(null)
  const [status, setStatus] = useState('Starting engine…')
  useEffect(() => {
    const canvas = ref.current
    if (!canvas) return
    let cancelled = false
    let cleanup: (() => void) | undefined
    void import('@/engine/PlanetSceneManager')
      .then(({ PlanetSceneManager }) => {
        if (cancelled) return
        const manager = new PlanetSceneManager(canvas)
        const report = (message: string) => {
          setStatus(message)
          useMissionStore.setState({ sceneReady: !message })
        }
        const unsubscribe = useMissionStore.subscribe(({ world }, previous) => {
          if (world !== previous.world) void manager.show(world, report)
        })
        cleanup = () => {
          unsubscribe()
          manager.dispose()
        }
        void manager.show(useMissionStore.getState().world, report)
      })
      .catch((error) => {
        if (!cancelled) setStatus(String(error))
      })
    return () => {
      cancelled = true
      cleanup?.()
    }
  }, [])
  return (
    <>
      <canvas ref={ref} aria-label="Planetary simulation" data-ready={!status} tabIndex={0} />
      {status && (
        <p className="loading" role="status">
          {status}
        </p>
      )}
    </>
  )
}
