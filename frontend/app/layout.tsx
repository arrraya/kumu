import type { Metadata } from 'next'
import './globals.css'

export const metadata: Metadata = {
  title: 'Kümü · Football scouting and negotiation',
  description: 'Match players to clubs, and see where every figure comes from.',
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  )
}
