import { useEffect } from 'react'
import { BASE, apiFetch } from './client'
import type { RunEvent, RunRecord } from './types'

export async function startRun(pipelineId: string): Promise<RunRecord> {
  return apiFetch<RunRecord>('/api/runs', {
    method: 'POST',
    body: JSON.stringify({ pipeline_id: pipelineId }),
  })
}

export function useRunEvents(
  runId: string | null,
  onEvent: (e: RunEvent) => void,
): void {
  useEffect(() => {
    if (!runId) return

    const es = new EventSource(`${BASE}/api/runs/${runId}/events`)

    es.onmessage = (e: MessageEvent<string>) => {
      try {
        onEvent(JSON.parse(e.data) as RunEvent)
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
