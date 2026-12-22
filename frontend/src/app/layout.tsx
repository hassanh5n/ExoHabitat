import './globals.css'
import type { Metadata } from 'next'

export const metadata: Metadata = {
  title: 'ExoHabitat · Planetary survival simulator',
  description: 'Scout terrain, build a powered habitat and grow your first crop.',
}
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  )
}
