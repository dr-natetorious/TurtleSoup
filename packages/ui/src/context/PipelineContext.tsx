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
import type { RunEvent } from '../api/types'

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

  // Active run ID for SSE streaming
  const [activeRunId, setActiveRunId] = useState<string | null>(null)

  const abortRef = useRef<AbortController | null>(null)
  const timerRefs = useRef<Map<string, ReturnType<typeof setInterval>>>(new Map())
  const { updateVram, setActiveJob } = useCompute()

  const addLog = useCallback((text: string, level: RunLog['level']) => {
    setLogs(prev => [...prev.slice(-199), { text, level, ts: Date.now() }])
  }, [])

  const getEdgesFromNode = useCallback(
    (nodeId: string): string[] => {
      return edges.filter(e => e.source === nodeId).map(e => e.id)
    },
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
    if (timer) {
      clearInterval(timer)
      timerRefs.current.delete(nodeId)
    }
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
          break

        case 'pipeline_completed':
        case 'pipeline_failed':
          setIsRunning(false)
          setActiveRunId(null)
          Object.values(timerRefs.current).forEach(clearInterval)
          timerRefs.current.clear()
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

  // Convert raw SSE RunEvent to PipelineEvent and apply it
  const handleRunEvent = useCallback(
    (rawEvent: RunEvent) => {
      const type = rawEvent.event_type
      const payload = rawEvent.payload
      const stageId = rawEvent.stage_id ?? ''

      let pipelineEvent: PipelineEvent | null = null

      if (type === 'pipeline_started') {
        pipelineEvent = { type: 'pipeline_started', run_id: rawEvent.run_id }
      } else if (type === 'stage_started') {
        pipelineEvent = {
          type: 'stage_started',
          node_id: stageId,
          compute: (payload['compute'] as string) ?? 'cpu',
          started_at: rawEvent.ts,
        }
      } else if (type === 'stage_progress') {
        pipelineEvent = {
          type: 'stage_progress',
          node_id: stageId,
          message: (payload['message'] as string) ?? '',
          elapsed_s: (payload['elapsed_s'] as number) ?? 0,
        }
      } else if (type === 'stage_completed') {
        pipelineEvent = {
          type: 'stage_completed',
          node_id: stageId,
          duration_s: (payload['duration_s'] as number) ?? 0,
          output_type: (payload['output_type'] as string) ?? '',
        }
      } else if (type === 'stage_failed') {
        pipelineEvent = {
          type: 'stage_failed',
          node_id: stageId,
          error: (payload['error'] as string) ?? 'unknown error',
          duration_s: (payload['duration_s'] as number) ?? 0,
        }
      } else if (type === 'pipeline_completed') {
        pipelineEvent = {
          type: 'pipeline_completed',
          run_id: rawEvent.run_id,
          duration_s: (payload['duration_s'] as number) ?? 0,
        }
      } else if (type === 'pipeline_failed') {
        pipelineEvent = {
          type: 'pipeline_failed',
          run_id: rawEvent.run_id,
          error: (payload['error'] as string) ?? 'unknown error',
        }
      }

      if (pipelineEvent) {
        applyEvent(pipelineEvent)
      }
    },
    [applyEvent],
  )

  // Wire SSE stream for active run
  useRunEvents(activeRunId, handleRunEvent)

  const runPipeline = useCallback(async () => {
    if (isRunning) return

    setIsRunning(true)
    setNodeStates({})
    setNodeElapsed({})
    setNodeDurations({})
    setNodeErrors({})
    setRunningEdges(new Set())
    setLogs([])

    // Try real server first
    try {
      // Use a placeholder pipeline_id — real usage would come from a selected pipeline
      const PLACEHOLDER_PIPELINE_ID = 'mock-pipeline'
      const run = await startRun(PLACEHOLDER_PIPELINE_ID)
      setActiveRunId(run.id)
      // SSE streaming handled by useRunEvents above
      return
    } catch {
      // Server unavailable — fall back to mock runner
      setActiveRunId(null)
    }

    // Fallback: mock run
    abortRef.current = new AbortController()
    for await (const event of mockRun(nodes, abortRef.current.signal)) {
      applyEvent(event)
    }
  }, [isRunning, nodes, applyEvent])

  const stopPipeline = useCallback(() => {
    abortRef.current?.abort()
    setIsRunning(false)
    setActiveRunId(null)
    Object.values(timerRefs.current).forEach(clearInterval)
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
    <PipelineContext.Provider
      value={{
        nodes,
        edges,
        setNodes,
        setEdges,
        onNodesChange,
        onEdgesChange,
        nodeStates,
        nodeElapsed,
        nodeDurations,
        nodeErrors,
        runningEdges,
        isRunning,
        logs,
        queueDepth,
        pipelineName: MOCK_PIPELINE_NAME,
        pipelineVersion: MOCK_PIPELINE_VERSION,
        navigationStack,
        selectedNodeId,
        setSelectedNodeId,
        runPipeline,
        stopPipeline,
        resetRun,
      }}
    >
      {children}
    </PipelineContext.Provider>
  )
}

export function usePipeline() {
  const ctx = useContext(PipelineContext)
  if (!ctx) throw new Error('usePipeline must be used inside PipelineProvider')
  return ctx
}
