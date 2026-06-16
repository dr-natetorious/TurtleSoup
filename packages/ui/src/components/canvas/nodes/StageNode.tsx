import { memo, useEffect, useRef, useState } from 'react'
import { Handle, Position, type NodeProps } from '@xyflow/react'
import { Check } from 'lucide-react'
import type { StageData } from '../../../types/pipeline'
import { usePipeline } from '../../../context/PipelineContext'

const COMPUTE_BADGE: Record<string, string> = {
  'local-5060ti': 'badge-local',
  'local-3060x2': 'badge-local',
  'litellm':      'badge-cloud',
  'bedrock':      'badge-cloud',
  'agent-claude': 'badge-agent',
  'agent-qwen':   'badge-agent',
  'mcp-unreal':   'badge-mcp',
  'mcp-blender':  'badge-mcp',
  'mcp-shell':    'badge-mcp',
  'cpu':          'badge-cpu',
}

const COMPUTE_LABEL: Record<string, string> = {
  'local-5060ti': '5060ti',
  'local-3060x2': '3060×2',
  'litellm':      'litellm',
  'bedrock':      'bedrock',
  'agent-claude': 'claude',
  'agent-qwen':   'qwen',
  'mcp-unreal':   'mcp:unreal',
  'mcp-blender':  'mcp:blender',
  'mcp-shell':    'mcp:shell',
  'cpu':          'cpu',
}

const COMPUTE_ACCENT: Record<string, string> = {
  'local-5060ti': 'var(--accent-blue)',
  'local-3060x2': 'var(--accent-blue)',
  'litellm':      'var(--accent-teal)',
  'bedrock':      'var(--accent-teal)',
  'agent-claude': 'var(--accent-purple)',
  'agent-qwen':   'var(--accent-purple)',
  'mcp-unreal':   'var(--accent-amber)',
  'mcp-blender':  'var(--accent-amber)',
  'mcp-shell':    'var(--accent-amber)',
  'cpu':          'var(--accent-gray)',
}

function typeColor(t: string): string {
  const l = t.toLowerCase()
  if (l === 'mesh' || l === '3d' || l === 'fbx' || l === 'glb' || l === 'blend' || l === 'uasset') return '#2DB896'
  if (l === 'image' || l === 'img' || l === 'png' || l === 'jpg') return '#E8A030'
  if (l === 'audio' || l === 'wav' || l === 'mp3') return '#9B6DD8'
  if (l === 'cpp' || l === 'h' || l === 'code') return '#E8A030'
  if (l === 'str' || l === 'text' || l === 'string') return '#5B6BD8'
  return '#5A6070'
}

interface StageNodeInner extends NodeProps {
  data: StageData
}

export const StageNode = memo(function StageNode({ id, data, selected }: StageNodeInner) {
  const { nodeStates, nodeElapsed, nodeDurations, nodeErrors } = usePipeline()
  const state = nodeStates[id] ?? 'idle'
  const elapsed = nodeElapsed[id] ?? 0
  const duration = nodeDurations[id]
  const error = nodeErrors[id]

  const [isMounting, setIsMounting] = useState(true)
  const [isShaking, setIsShaking] = useState(false)
  const prevState = useRef(state)

  useEffect(() => {
    const t = setTimeout(() => setIsMounting(false), 300)
    return () => clearTimeout(t)
  }, [])

  useEffect(() => {
    if (prevState.current !== 'failed' && state === 'failed') {
      setIsShaking(true)
      const t = setTimeout(() => setIsShaking(false), 450)
      return () => clearTimeout(t)
    }
    prevState.current = state
  }, [state])

  const isCloud = data.compute === 'litellm' || data.compute === 'bedrock'

  const classNames = [
    'turtle-node',
    selected              ? 'node-selected'  : '',
    state === 'running'   ? 'node-running'   : '',
    state === 'running' && isCloud ? 'accent-teal' : '',
    state === 'completed' ? 'node-completed' : '',
    state === 'failed'    ? 'node-failed'    : '',
    isShaking             ? 'node-shake'     : '',
    isMounting            ? 'node-mounting'  : '',
  ].filter(Boolean).join(' ')

  const badgeClass = COMPUTE_BADGE[data.compute] ?? 'badge-cpu'
  const accentColor = COMPUTE_ACCENT[data.compute] ?? 'var(--accent-gray)'

  const formatTime = (s: number) => {
    if (s < 60) return `${Math.round(s)}s`
    return `${Math.floor(s / 60)}m ${Math.round(s % 60)}s`
  }

  return (
    <div
      className={classNames}
      style={{ '--node-accent': accentColor } as React.CSSProperties}
      data-testid={`node-${id}`}
      aria-label={`${data.label} stage node, state: ${state}`}
    >
      <Handle
        type="target"
        position={Position.Left}
        id="in"
        aria-label="input port"
      />

      {state === 'completed' && (
        <Check
          className="node-checkmark"
          size={12}
          strokeWidth={2.5}
          aria-label="completed"
        />
      )}

      <div className="node-header">
        <span className="node-title">{data.label}</span>
        <span className={`node-badge ${badgeClass}`}>
          {COMPUTE_LABEL[data.compute] ?? data.compute}
        </span>
      </div>

      <div className="node-divider" />

      <div className="node-body">
        <span className="node-io">
          <span style={{
            fontFamily: 'JetBrains Mono, monospace',
            fontSize: 10,
            color: typeColor(data.inputType),
            opacity: 0.6,
          }}>{data.inputType}</span>
          <span style={{ color: 'var(--text-tertiary)', margin: '0 4px', fontSize: 10 }}>→</span>
          <span style={{
            fontFamily: 'JetBrains Mono, monospace',
            fontSize: 10,
            fontWeight: 500,
            color: typeColor(data.outputType),
            background: `${typeColor(data.outputType)}18`,
            border: `0.5px solid ${typeColor(data.outputType)}40`,
            borderRadius: 3,
            padding: '1px 5px',
          }}>{data.outputType}</span>
        </span>
        <span className="node-runtime">
          {state === 'running'   && formatTime(elapsed)}
          {state === 'completed' && duration != null && (
            <span title="last run duration">~{formatTime(duration)}</span>
          )}
        </span>
      </div>

      {state === 'failed' && error && (
        <div className="node-error-badge">✕ {error.slice(0, 40)}</div>
      )}

      <Handle
        type="source"
        position={Position.Right}
        id="out"
        aria-label="output port"
      />
    </div>
  )
})
