import {
  createContext, useContext, useState, useCallback, useRef, useEffect, type ReactNode,
} from 'react'
import { useNodesState, useEdgesState, type Node, type Edge } from '@xyflow/react'
import type { TurtleNodeData, StageData, NodeState, RunLog, PipelineLevel } from '../types/pipeline'
import type { PipelineEvent } from '../types/events'
import { mockRun } from '../mock/runner'
import { useCompute } from './ComputeContext'
import { startRun, useRunEvents } from '../api/runs'
import { createPipeline, patchPipeline, getPipeline } from '../api/pipelines'

const PIPELINE_STORAGE_KEY = 'turtle_active_pipeline'

interface PipelineContextValue {
  nodes: Node<TurtleNodeData>[]
  edges: Edge[]
  setNodes: ReturnType<typeof useNodesState<Node<TurtleNodeData>>>[1]
  setEdges: ReturnType<typeof useEdgesState>[1]
  onNodesChange: ReturnType<typeof useNodesState<Node<TurtleNodeData>>>[2]
  onEdgesChange: ReturnType<typeof useEdgesState>[2]

  nodeStates: Record<string, NodeState>
  nodeElapsed: Record<string, number>
  nodeDurations: Record<string, number>
  nodeErrors: Record<string, string>
  runningEdges: Set<string>

  isRunning: boolean
  logs: RunLog[]
  queueDepth: number

  pipelineId: string | null
  pipelineName: string
  pipelineVersion: string
  navigationStack: PipelineLevel[]

  selectedNodeId: string | null
  setSelectedNodeId: (id: string | null) => void

  createNewPipeline: (name?: string) => Promise<void>
  loadPipeline: (id: string) => Promise<void>
  runPipeline: (initialInput?: string) => void
  stopPipeline: () => void
  resetRun: () => void
}

const PipelineContext = createContext<PipelineContextValue | null>(null)

export function PipelineProvider({ children }: { children: ReactNode }) {
  const [nodes, setNodes, onNodesChange] = useNodesState<Node<TurtleNodeData>>([])
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([])

  const [pipelineId, setPipelineId] = useState<string | null>(null)
  const [pipelineName, setPipelineName] = useState('')

  const [nodeStates, setNodeStates] = useState<Record<string, NodeState>>({})
  const [nodeElapsed, setNodeElapsed] = useState<Record<string, number>>({})
  const [nodeDurations, setNodeDurations] = useState<Record<string, number>>({})
  const [nodeErrors, setNodeErrors] = useState<Record<string, string>>({})
  const [runningEdges, setRunningEdges] = useState<Set<string>>(new Set())
  const [isRunning, setIsRunning] = useState(false)
  const [logs, setLogs] = useState<RunLog[]>([])
  const [queueDepth, setQueueDepth] = useState(0)
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null)
  const [navigationStack] = useState<PipelineLevel[]>([])
  const [activeRunId, setActiveRunId] = useState<string | null>(null)

  const abortRef = useRef<AbortController | null>(null)
  const timerRefs = useRef<Map<string, ReturnType<typeof setInterval>>>(new Map())
  const { updateVram, setActiveJob } = useCompute()
  // Suppresses auto-save during programmatic canvas loads
  const skipSaveRef = useRef(false)
  // Keep a ref to current nodes so event handlers can map fn_name → canvas node id
  const nodesRef = useRef(nodes)
  useEffect(() => { nodesRef.current = nodes }, [nodes])

  const addLog = useCallback((text: string, level: RunLog['level']) => {
    setLogs(prev => [...prev.slice(-199), { text, level, ts: Date.now() }])
  }, [])

  const getEdgesFromNode = useCallback(
    (nodeId: string): string[] => edges.filter(e => e.source === nodeId).map(e => e.id),
    [edges],
  )

  const startElapsedTimer = useCallback((nodeId: string) => {
    const start = Date.now()
    const timer = setInterval(() => {
      setNodeElapsed(prev => ({ ...prev, [nodeId]: (Date.now() - start) / 1000 }))
    }, 1000)
    timerRefs.current.set(nodeId, timer)
  }, [])

  const stopElapsedTimer = useCallback((nodeId: string) => {
    const timer = timerRefs.current.get(nodeId)
    if (timer) { clearInterval(timer); timerRefs.current.delete(nodeId) }
  }, [])

  const applyEvent = useCallback(
    (event: PipelineEvent) => {
      switch (event.type) {
        case 'stage_started':
          setNodeStates(p => ({ ...p, [event.node_id]: 'running' }))
          setRunningEdges(prev => {
            const next = new Set(prev)
            getEdgesFromNode(event.node_id).forEach(id => next.add(id))
            return next
          })
          setActiveJob(event.compute as Parameters<typeof setActiveJob>[0], event.node_id)
          startElapsedTimer(event.node_id)
          addLog(`▶ ${event.node_id} started`, 'info')
          break
        case 'stage_completed':
          setNodeStates(p => ({ ...p, [event.node_id]: 'completed' }))
          setNodeDurations(p => ({ ...p, [event.node_id]: event.duration_s }))
          setRunningEdges(prev => {
            const next = new Set(prev)
            getEdgesFromNode(event.node_id).forEach(id => next.delete(id))
            return next
          })
          stopElapsedTimer(event.node_id)
          addLog(`✓ ${event.node_id} (${event.duration_s.toFixed(2)}s)`, 'info')
          break
        case 'stage_failed':
          setNodeStates(p => ({ ...p, [event.node_id]: 'failed' }))
          setNodeErrors(p => ({ ...p, [event.node_id]: event.error }))
          setRunningEdges(prev => {
            const next = new Set(prev)
            getEdgesFromNode(event.node_id).forEach(id => next.delete(id))
            return next
          })
          stopElapsedTimer(event.node_id)
          addLog(`✕ ${event.node_id}: ${event.error}`, 'error')
          break
        case 'stage_progress':
          addLog(event.message, 'info')
          break
        case 'pipeline_completed':
        case 'pipeline_failed':
          setIsRunning(false)
          setActiveRunId(null)
          timerRefs.current.forEach(clearInterval)
          timerRefs.current.clear()
          if (event.type === 'pipeline_completed') {
            addLog(`Pipeline completed in ${(event as { duration_s: number }).duration_s?.toFixed(2) ?? '?'}s`, 'info')
          } else {
            addLog(`Pipeline failed`, 'error')
          }
          break
        case 'vram_update':
          updateVram(event.compute as Parameters<typeof updateVram>[0], event.used_gb, event.total_gb)
          break
        case 'log_line':
          addLog(event.text, event.level)
          break
        case 'queue_update':
          setQueueDepth(event.depth)
          break
      }
    },
    [getEdgesFromNode, startElapsedTimer, stopElapsedTimer, updateVram, addLog, setActiveJob],
  )

  // SSE event handler — server sends flat dicts with event_type at top level
  const handleRunEvent = useCallback(
    (raw: Record<string, unknown>) => {
      const type = raw['event_type'] as string | undefined
      const stageFnName = (raw['stage_id'] as string | null) ?? ''
      const runId = (raw['run_id'] as string) ?? ''

      if (!type) return

      // Server emits stage_id = fn_name; map to canvas node id via nodesRef
      const stageId = nodesRef.current.find(n => {
        const d = n.data as TurtleNodeData
        return d.kind === 'stage' && (d as StageData).fnName === stageFnName
      })?.id ?? stageFnName

      let event: PipelineEvent | null = null
      if (type === 'pipeline_started') {
        event = { type: 'pipeline_started', run_id: runId }
      } else if (type === 'stage_started') {
        event = {
          type: 'stage_started',
          node_id: stageId,
          compute: (raw['compute'] as string) ?? 'cpu',
          started_at: (raw['ts'] as string) ?? '',
        }
      } else if (type === 'stage_progress') {
        event = {
          type: 'stage_progress',
          node_id: stageId,
          message: (raw['message'] as string) ?? '',
          elapsed_s: (raw['elapsed_s'] as number) ?? 0,
        }
      } else if (type === 'stage_completed') {
        event = {
          type: 'stage_completed',
          node_id: stageId,
          duration_s: (raw['duration_s'] as number) ?? 0,
          output_type: (raw['output_type'] as string) ?? '',
        }
        if (raw['output_preview']) {
          addLog(`  → ${raw['output_preview']}`, 'info')
        }
      } else if (type === 'stage_failed') {
        event = {
          type: 'stage_failed',
          node_id: stageId,
          error: (raw['error'] as string) ?? 'unknown error',
          duration_s: (raw['duration_s'] as number) ?? 0,
        }
      } else if (type === 'pipeline_completed') {
        event = {
          type: 'pipeline_completed',
          run_id: runId,
          duration_s: (raw['duration_s'] as number) ?? 0,
        }
        if (raw['final_output']) {
          addLog(`Final output: ${raw['final_output']}`, 'info')
        }
      } else if (type === 'pipeline_failed') {
        event = {
          type: 'pipeline_failed',
          run_id: runId,
          error: (raw['error'] as string) ?? 'unknown error',
        }
      }

      if (event) applyEvent(event)
    },
    [applyEvent, addLog],
  )

  useRunEvents(activeRunId, handleRunEvent as Parameters<typeof useRunEvents>[1])

  // Auto-save: PATCH pipeline whenever canvas nodes/edges change
  useEffect(() => {
    if (skipSaveRef.current || !pipelineId) return
    const id = pipelineId
    const timer = setTimeout(async () => {
      const graphJson = JSON.stringify({ nodes, edges })
      await patchPipeline(id, { graph_json: graphJson }).catch((err: unknown) => {
        console.warn('[turtle] Pipeline auto-save failed:', err)
      })
    }, 400)
    return () => clearTimeout(timer)
  }, [nodes, edges, pipelineId])

  // On mount: restore last active pipeline from localStorage
  useEffect(() => {
    const savedId = localStorage.getItem(PIPELINE_STORAGE_KEY)
    if (!savedId) return
    skipSaveRef.current = true
    getPipeline(savedId)
      .then(record => {
        try {
          const graph = JSON.parse(record.graph_json) as { nodes?: unknown[]; edges?: unknown[] }
          setPipelineId(record.id)
          setPipelineName(record.name)
          if (Array.isArray(graph.nodes)) setNodes(graph.nodes as Node<TurtleNodeData>[])
          if (Array.isArray(graph.edges)) setEdges(graph.edges as Edge[])
        } catch {
          // corrupted graph_json — start clean
          setPipelineId(record.id)
          setPipelineName(record.name)
        }
      })
      .catch(() => {
        // Server unavailable or pipeline deleted — clear stale id
        localStorage.removeItem(PIPELINE_STORAGE_KEY)
      })
      .finally(() => {
        setTimeout(() => { skipSaveRef.current = false }, 100)
      })
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []) // intentionally runs once on mount

  const createNewPipeline = useCallback(async (name?: string) => {
    const pName = name ?? `pipeline_${Date.now().toString(36)}`
    try {
      const record = await createPipeline({ name: pName })
      skipSaveRef.current = true
      setPipelineId(record.id)
      setPipelineName(record.name)
      setNodes([])
      setEdges([])
      localStorage.setItem(PIPELINE_STORAGE_KEY, record.id)
      setTimeout(() => { skipSaveRef.current = false }, 100)
      addLog(`Created "${record.name}"`, 'info')
    } catch (err) {
      addLog(`Failed to create pipeline: ${String(err)}`, 'error')
    }
  }, [setNodes, setEdges, addLog])

  const loadPipeline = useCallback(async (id: string) => {
    try {
      const record = await getPipeline(id)
      skipSaveRef.current = true
      setPipelineId(record.id)
      setPipelineName(record.name)
      try {
        const graph = JSON.parse(record.graph_json) as { nodes?: unknown[]; edges?: unknown[] }
        if (Array.isArray(graph.nodes)) setNodes(graph.nodes as Node<TurtleNodeData>[])
        if (Array.isArray(graph.edges)) setEdges(graph.edges as Edge[])
      } catch {
        setNodes([])
        setEdges([])
      }
      localStorage.setItem(PIPELINE_STORAGE_KEY, record.id)
      setTimeout(() => { skipSaveRef.current = false }, 100)
      addLog(`Loaded "${record.name}"`, 'info')
    } catch (err) {
      addLog(`Failed to load pipeline: ${String(err)}`, 'error')
    }
  }, [setNodes, setEdges, addLog])

  const runPipeline = useCallback(async (initialInput?: string) => {
    if (isRunning) return

    setIsRunning(true)
    setNodeStates({})
    setNodeElapsed({})
    setNodeDurations({})
    setNodeErrors({})
    setRunningEdges(new Set())
    setLogs([])

    if (pipelineId) {
      try {
        const run = await startRun({
          pipeline_id: pipelineId,
          ...(initialInput !== undefined && initialInput !== '' ? { initial_input: initialInput } : {}),
        })
        setActiveRunId(run.id)
        addLog(`Run ${run.id.slice(0, 8)} started`, 'info')
        return
      } catch (err) {
        addLog(`Server unavailable (${String(err)}), using mock runner`, 'warn')
        setActiveRunId(null)
      }
    } else {
      addLog('No pipeline — using mock runner', 'warn')
    }

    // Fallback: mock run
    abortRef.current = new AbortController()
    for await (const event of mockRun(nodes, abortRef.current.signal)) {
      applyEvent(event)
    }
  }, [isRunning, nodes, pipelineId, applyEvent, addLog])

  const stopPipeline = useCallback(() => {
    abortRef.current?.abort()
    setIsRunning(false)
    setActiveRunId(null)
    timerRefs.current.forEach(clearInterval)
    timerRefs.current.clear()
    addLog('Pipeline stopped', 'warn')
  }, [addLog])

  const resetRun = useCallback(() => {
    setNodeStates({})
    setNodeElapsed({})
    setNodeDurations({})
    setNodeErrors({})
    setRunningEdges(new Set())
    setLogs([])
    setActiveRunId(null)
  }, [])

  return (
    <PipelineContext.Provider value={{
      nodes, edges, setNodes, setEdges, onNodesChange, onEdgesChange,
      nodeStates, nodeElapsed, nodeDurations, nodeErrors, runningEdges,
      isRunning, logs, queueDepth,
      pipelineId,
      pipelineName,
      pipelineVersion: '1.0',
      navigationStack,
      selectedNodeId, setSelectedNodeId,
      createNewPipeline, loadPipeline,
      runPipeline, stopPipeline, resetRun,
    }}>
      {children}
    </PipelineContext.Provider>
  )
}

export function usePipeline() {
  const ctx = useContext(PipelineContext)
  if (!ctx) throw new Error('usePipeline must be used inside PipelineProvider')
  return ctx
}
