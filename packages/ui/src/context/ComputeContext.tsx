import { createContext, useContext, useState, useCallback, type ReactNode } from 'react'
import type { ComputeStatus } from '../types/pipeline'

const INITIAL: ComputeStatus[] = [
  { id: 'local-5060ti', label: '5060Ti',       usedGb: 2.1, totalGb: 32, online: true },
  { id: 'local-3060x2', label: '3060×2',       usedGb: 1.4, totalGb: 24, online: true },
  { id: 'litellm',      label: 'litellm',      usedGb: 0,   totalGb: 0,  online: true },
  { id: 'bedrock',      label: 'Bedrock',      usedGb: 0,   totalGb: 0,  online: false },
  { id: 'agent-claude', label: 'agent:claude', usedGb: 0,   totalGb: 0,  online: true },
  { id: 'agent-qwen',   label: 'agent:qwen',   usedGb: 0,   totalGb: 0,  online: true },
  { id: 'mcp-unreal',   label: 'mcp:unreal',   usedGb: 0,   totalGb: 0,  online: true },
  { id: 'mcp-blender',  label: 'mcp:blender',  usedGb: 0,   totalGb: 0,  online: true },
  { id: 'mcp-shell',    label: 'mcp:shell',    usedGb: 0,   totalGb: 0,  online: true },
]

interface ComputeContextValue {
  compute: ComputeStatus[]
  updateVram: (computeId: string, usedGb: number, totalGb: number) => void
  setActiveJob: (computeId: string, job: string | undefined) => void
}

const ComputeContext = createContext<ComputeContextValue | null>(null)

export function ComputeProvider({ children }: { children: ReactNode }) {
  const [compute, setCompute] = useState<ComputeStatus[]>(INITIAL)

  const updateVram = useCallback((computeId: string, usedGb: number, totalGb: number) => {
    setCompute(prev => prev.map(c =>
      c.id === computeId ? { ...c, usedGb, totalGb: totalGb || c.totalGb } : c
    ))
  }, [])

  const setActiveJob = useCallback((computeId: string, job: string | undefined) => {
    setCompute(prev => prev.map(c =>
      c.id === computeId ? { ...c, activeJob: job } : c
    ))
  }, [])

  return (
    <ComputeContext.Provider value={{ compute, updateVram, setActiveJob }}>
      {children}
    </ComputeContext.Provider>
  )
}

export function useCompute() {
  const ctx = useContext(ComputeContext)
  if (!ctx) throw new Error('useCompute must be used inside ComputeProvider')
  return ctx
}
