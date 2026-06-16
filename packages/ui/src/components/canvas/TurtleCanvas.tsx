import { useCallback } from 'react'
import {
  ReactFlow, Background, BackgroundVariant, MiniMap, Controls,
  useReactFlow,
  type NodeMouseHandler, type Connection, type Node,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { nodeTypes } from './nodes'
import { edgeTypes, defaultEdgeOptions, EdgeDefs } from './edges/AnimatedEdge'
import { usePipeline } from '../../context/PipelineContext'
import type { TurtleNodeData, ComputeTarget } from '../../types/pipeline'

const snapGrid: [number, number] = [20, 20]
const proOptions = { hideAttribution: true }

export function TurtleCanvas() {
  const {
    nodes, edges, setNodes, setEdges,
    onNodesChange, onEdgesChange,
    setSelectedNodeId,
  } = usePipeline()

  const { screenToFlowPosition } = useReactFlow()

  const onNodeClick: NodeMouseHandler<Node<TurtleNodeData>> = useCallback((_e, node) => {
    setSelectedNodeId(node.id)
  }, [setSelectedNodeId])

  const onPaneClick = useCallback(() => {
    setSelectedNodeId(null)
  }, [setSelectedNodeId])

  const onConnect = useCallback((connection: Connection) => {
    const sourceNode = nodes.find(n => n.id === connection.source)
    const dataType = (sourceNode?.data as { outputType?: string } | undefined)?.outputType ?? 'any'
    setEdges(prev => [
      ...prev,
      {
        id: `e-${Date.now()}`,
        source: connection.source,
        target: connection.target,
        sourceHandle: connection.sourceHandle ?? undefined,
        targetHandle: connection.targetHandle ?? undefined,
        type: 'animated',
        data: { dataType },
      },
    ])
  }, [setEdges, nodes])

  const onDragOver = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    e.dataTransfer.dropEffect = 'copy'
  }, [])

  const onDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    const raw = e.dataTransfer.getData('application/turtle-node')
    if (!raw) return

    let item: { id: string; label: string; kind: string; compute?: string }
    try { item = JSON.parse(raw) } catch { return }

    const position = screenToFlowPosition({ x: e.clientX, y: e.clientY })
    // Snap to grid
    position.x = Math.round(position.x / 20) * 20
    position.y = Math.round(position.y / 20) * 20

    const nodeId = `${item.id}-${Date.now()}`

    if (item.kind === 'pipeline_ref') {
      setNodes(prev => [...prev, {
        id: nodeId,
        type: 'pipeline_ref',
        position,
        data: {
          kind: 'pipeline_ref' as const,
          label: item.label,
          namespace: 'local',
          name: item.id,
          version: '1.0',
          inputType: 'any',
          outputType: 'any',
          stageCount: 0,
          mockDurationMs: 3000,
        },
      }])
    } else {
      setNodes(prev => [...prev, {
        id: nodeId,
        type: 'stage',
        position,
        data: {
          kind: 'stage' as const,
          label: item.label,
          fnName: item.id,
          inputType: 'any',
          outputType: 'any',
          compute: (item.compute ?? 'cpu') as ComputeTarget,
          retry: 1,
          timeoutS: 60,
          mockDurationMs: 2000,
        },
      }])
    }

    setSelectedNodeId(nodeId)
  }, [screenToFlowPosition, setNodes, setSelectedNodeId])

  return (
    <div
      className="flex-1 relative"
      data-testid="pipeline-canvas"
      role="application"
      aria-label="pipeline canvas"
    >
      <EdgeDefs />
      <ReactFlow
        nodes={nodes}
        edges={edges}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onConnect={onConnect}
        onNodeClick={onNodeClick}
        onPaneClick={onPaneClick}
        onDrop={onDrop}
        onDragOver={onDragOver}
        nodeTypes={nodeTypes}
        edgeTypes={edgeTypes}
        defaultEdgeOptions={defaultEdgeOptions}
        snapToGrid
        snapGrid={snapGrid}
        minZoom={0.15}
        maxZoom={2.0}
        fitView
        fitViewOptions={{ padding: 0.2, maxZoom: 1.0 }}
        proOptions={proOptions}
        nodesDraggable
        nodesConnectable
        elementsSelectable
        deleteKeyCode="Delete"
        multiSelectionKeyCode="Shift"
        selectionKeyCode="Shift"
        panOnScroll={false}
        panOnDrag={[1, 2]}
        zoomOnScroll
        zoomOnPinch
      >
        <Background
          variant={BackgroundVariant.Dots}
          gap={24}
          size={1}
          color="rgba(255,255,255,0.28)"
        />
        <MiniMap
          position="bottom-right"
          nodeColor={miniMapNodeColor}
          maskColor="rgba(8, 10, 14, 0.65)"
          style={{
            background: 'var(--bg-surface)',
            border: '0.5px solid var(--border-subtle)',
            borderRadius: 6,
          }}
        />
        <Controls
          position="bottom-left"
          showInteractive={false}
        />
      </ReactFlow>

      <EmptyCanvasHint nodesCount={nodes.length} />
    </div>
  )
}

function miniMapNodeColor(node: Node) {
  const data = node.data as TurtleNodeData
  if (data.kind === 'pipeline_ref') return 'var(--accent-purple)'
  const compute = (data.compute ?? 'cpu') as string
  if (compute.startsWith('local')) return 'var(--accent-blue)'
  if (compute.startsWith('mcp')) return 'var(--accent-amber)'
  if (compute.startsWith('agent')) return 'var(--accent-purple)'
  if (compute === 'litellm' || compute === 'bedrock') return 'var(--accent-teal)'
  return 'var(--accent-gray)'
}

function EmptyCanvasHint({ nodesCount }: { nodesCount: number }) {
  if (nodesCount > 0) return null
  return (
    <div style={{
      position: 'absolute',
      inset: 0,
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      pointerEvents: 'none',
    }}>
      <div style={{
        textAlign: 'center',
        color: 'var(--text-tertiary)',
        fontSize: 13,
        lineHeight: 1.8,
      }}>
        drag a stage from the kit panel
        <br />
        or press <kbd style={{
          fontFamily: 'JetBrains Mono, monospace',
          fontSize: 10,
          background: 'var(--bg-elevated)',
          border: '0.5px solid var(--border-default)',
          borderRadius: 3,
          padding: '1px 5px',
        }}>N</kbd> to create a stage
      </div>
    </div>
  )
}
