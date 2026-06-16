import { useEffect } from 'react'
import { BASE, apiFetch } from './client'
import type { RunCreatePayload, RunRecord } from './types'

export async function startRun(payload: RunCreatePayload): Promise<RunRecord> {
  return apiFetch<RunRecord>('/api/runs', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function useRunEvents(
  runId: string | null,
  onEvent: (e: Record<string, unknown>) => void,
): void {
  useEffect(() => {
    if (!runId) return

    const es = new EventSource(`${BASE}/api/runs/${runId}/events`)

    es.onmessage = (e: MessageEvent<string>) => {
      try {
        onEvent(JSON.parse(e.data) as Record<string, unknown>)
      } catch {
        // malformed event — ignore
      }
    }

    es.onerror = () => {
      es.close()
    }

    return () => {
      es.close()
    }
  }, [runId, onEvent])
}
