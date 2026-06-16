import { useState, useEffect } from 'react'
import { apiFetch } from './client'
import type { StageInfo } from './types'

export function useStages(): StageInfo[] {
  const [stages, setStages] = useState<StageInfo[]>([])

  useEffect(() => {
    apiFetch<StageInfo[]>('/api/stages')
      .then(setStages)
      .catch(() => {
        // Server unavailable — leave stages empty so caller can fall back to mock
      })
  }, [])

  return stages
}
