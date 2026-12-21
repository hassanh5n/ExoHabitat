import './globals.css'
import type { Metadata } from 'next'

export const metadata: Metadata = {
  title: 'ExoHabitat · Planetary engine',
  description: 'Planetary terrain and rover simulator',
}
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  )
}
