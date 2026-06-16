import { memo, useEffect, useState } from 'react'
import { Handle, Position, type NodeProps } from '@xyflow/react'
import type { PipelineRefData } from '../../../types/pipeline'
import { usePipeline } from '../../../context/PipelineContext'

interface PipelineRefNodeInner extends NodeProps {
  data: PipelineRefData
}

export const PipelineRefNode = memo(function PipelineRefNode({ id, data, selected }: PipelineRefNodeInner) {
  const { nodeStates } = usePipeline()
  const state = nodeStates[id] ?? 'idle'

  const [isMounting, setIsMounting] = useState(true)
  useEffect(() => {
    const t = setTimeout(() => setIsMounting(false), 300)
    return () => clearTimeout(t)
  }, [])

  const classNames = [
    'turtle-node pipeline-ref-node',
    selected          ? 'node-selected'  : '',
    state === 'running'   ? 'node-running'   : '',
    state === 'completed' ? 'node-completed' : '',
    state === 'failed'    ? 'node-failed'    : '',
    isMounting            ? 'node-mounting'  : '',
  ].filter(Boolean).join(' ')

  const formatTime = (ms: number) => {
    const s = Math.round(ms / 1000)
    if (s < 60) return `${s}s`
    return `${Math.floor(s / 60)}m ${Math.round(s % 60)}s`
  }

  return (
    <div
      className={classNames}
      data-testid={`node-${id}`}
      aria-label={`${data.label} pipeline reference node`}
    >
      <Handle type="target" position={Position.Left} id="in" aria-label="input port" />

      <div className="node-header">
        <span style={{ color: 'var(--accent-purple)', fontSize: 13, lineHeight: 1, flexShrink: 0 }}>◆</span>
        <span className="node-title">{data.label}</span>
        <span className="node-badge badge-purple">{data.version}</span>
      </div>

      <div className="node-divider" />

      <div className="pipeline-ref-node node-namespace">{data.namespace}</div>

      <div className="node-body">
        <span className="node-io">
          {data.inputType}
          <span style={{ color: 'var(--text-tertiary)', margin: '0 3px' }}>→</span>
          {data.outputType}
        </span>
      </div>

      <div className="pipeline-ref-node node-expand-hint">
        <span className="hint-stages">▸ {data.stageCount} stages</span>
        {data.lastRunMs != null && (
          <span style={{ color: 'var(--text-tertiary)' }}>· last: {formatTime(data.lastRunMs)}</span>
        )}
      </div>

      <Handle type="source" position={Position.Right} id="out" aria-label="output port" />
    </div>
  )
})
