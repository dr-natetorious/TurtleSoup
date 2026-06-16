import {
  createContext, useContext, useState, useCallback, useRef, type ReactNode,
} from 'react'
import { useNodesState, useEdgesState, type Node, type Edge } from '@xyflow/react'
import type { TurtleNodeData, NodeState, RunLog, PipelineLevel } from '../types/pipeline'
import type { PipelineEvent } from '../types/events'
import { MOCK_NODES, MOCK_EDGES, MOCK_PIPELINE_NAME, MOCK_PIPELINE_VERSION } from '../mock/pipeline'
import { mockRun } from '../mock/runner'
import { useCompute } from './ComputeContext'
import { startRun, useRunEvents } from '../api/runs'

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

  pipelineName: string
  pipelineVersion: string
  navigationStack: PipelineLevel[]

  selectedNodeId: string | null
  setSelectedNodeId: (id: string | null) => void

  runPipeline: () => void
  stopPipeline: () => void
  resetRun: () => void
}

const PipelineContext = createContext<PipelineContextValue | null>(null)

/** Kahn's algorithm topo sort over canvas nodes+edges → ordered fn_names */
function topoSort(nodes: Node<TurtleNodeData>[], edges: Edge[]): string[] {
  const adj = new Map<string, string[]>()
  const inDeg = new Map<string, number>()
  for (const n of nodes) { adj.set(n.id, []); inDeg.set(n.id, 0) }
  for (const e of edges) {
    adj.get(e.source)?.push(e.target)
    inDeg.set(e.target, (inDeg.get(e.target) ?? 0) + 1)
  }
  const queue = nodes.filter(n => (inDeg.get(n.id) ?? 0) === 0).map(n => n.id)
  const order: string[] = []
  while (queue.length) {
    const id = queue.shift()!
    order.push(id)
    for (const next of (adj.get(id) ?? [])) {
      const d = (inDeg.get(next) ?? 0) - 1
      inDeg.set(next, d)
      if (d === 0) queue.push(next)
    }
  }
  return order
    .map(id => nodes.find(n => n.id === id))
    .filter((n): n is Node<TurtleNodeData> => n != null && n.data.kind === 'stage')
    .map(n => (n.data as { fnName: string }).fnName)
    .filter(Boolean)
}

export function PipelineProvider({ children }: { children: ReactNode }) {
  const [nodes, setNodes, onNodesChange] = useNodesState<Node<TurtleNodeData>>(MOCK_NODES)
  const [edges, setEdges, onEdgesChange] = useEdgesState(MOCK_EDGES)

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
      const stageId = (raw['stage_id'] as string | null) ?? ''
      const runId = (raw['run_id'] as string) ?? ''

      if (!type) return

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

  const runPipeline = useCallback(async () => {
    if (isRunning) return

    setIsRunning(true)
    setNodeStates({})
    setNodeElapsed({})
    setNodeDurations({})
    setNodeErrors({})
    setRunningEdges(new Set())
    setLogs([])

    const orderedStages = topoSort(nodes, edges)

    // Try real server
    try {
      const run = await startRun({ stages: orderedStages })
      setActiveRunId(run.id)
      addLog(`Run ${run.id.slice(0, 8)} started — ${orderedStages.length} stage(s)`, 'info')
      return
    } catch (err) {
      addLog(`Server unavailable (${String(err)}), using mock runner`, 'warn')
      setActiveRunId(null)
    }

    // Fallback: mock run
    abortRef.current = new AbortController()
    for await (const event of mockRun(nodes, abortRef.current.signal)) {
      applyEvent(event)
    }
  }, [isRunning, nodes, edges, applyEvent, addLog])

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
      pipelineName: MOCK_PIPELINE_NAME,
      pipelineVersion: MOCK_PIPELINE_VERSION,
      navigationStack,
      selectedNodeId, setSelectedNodeId,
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
