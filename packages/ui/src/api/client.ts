const BASE = (import.meta.env.VITE_API_URL as string | undefined) ?? 'http://localhost:8090'

export { BASE }

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...init?.headers },
    ...init,
  })
  if (!resp.ok) {
    throw new Error(`API error ${resp.status}: ${await resp.text()}`)
  }
  return resp.json() as Promise<T>
}
