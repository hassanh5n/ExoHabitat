function apiUrl(value: string | undefined): string {
  const url = new URL(value?.trim() || 'http://localhost:7860')
  if (!['https:', 'http:'].includes(url.protocol)) throw new Error('Invalid NEXT_PUBLIC_API_URL')
  return url.href.replace(/\/+$/, '')
}
export const env = { apiUrl: apiUrl(process.env.NEXT_PUBLIC_API_URL) } as const
