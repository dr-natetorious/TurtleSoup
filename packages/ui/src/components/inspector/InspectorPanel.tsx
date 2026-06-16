import { useState, useRef, useCallback } from 'react'
import { usePipeline } from '../../context/PipelineContext'
import { useCompute } from '../../context/ComputeContext'
import type { StageData, ComputeTarget, TurtleNodeData } from '../../types/pipeline'

const MIN_WIDTH = 160
const MAX_WIDTH = 380
const DEFAULT_WIDTH = 240

const COMPUTE_OPTIONS: { id: ComputeTarget; label: string; group: string }[] = [
  { id: 'local-5060ti',  label: '5060Ti',       group: 'GPU' },
  { id: 'local-3060x2',  label: '3060×2',       group: 'GPU' },
  { id: 'litellm',       label: 'litellm',       group: 'LLM' },
  { id: 'bedrock',       label: 'Bedrock',       group: 'LLM' },
  { id: 'agent-claude',  label: 'agent:claude',  group: 'Agent' },
  { id: 'agent-qwen',    label: 'agent:qwen',    group: 'Agent' },
  { id: 'mcp-unreal',    label: 'mcp:unreal',    group: 'MCP' },
  { id: 'mcp-blender',   label: 'mcp:blender',   group: 'MCP' },
  { id: 'mcp-shell',     label: 'mcp:shell',     group: 'MCP' },
  { id: 'cpu',           label: 'CPU',           group: 'CPU' },
]

export function InspectorPanel() {
  const [width, setWidth] = useState(DEFAULT_WIDTH)
  const [collapsed, setCollapsed] = useState(false)
  const { selectedNodeId, nodes, setNodes } = usePipeline()
  const { compute } = useCompute()
  const dragRef = useRef<{ startX: number; startW: number } | null>(null)

  const selectedNode = nodes.find(n => n.id === selectedNodeId)

  const onDragStart = useCallback((e: React.MouseEvent) => {
    e.preventDefault()
    dragRef.current = { startX: e.clientX, startW: width }

    const onMove = (ev: MouseEvent) => {
      if (!dragRef.current) return
      const delta = dragRef.current.startX - ev.clientX
      const next = Math.max(MIN_WIDTH, Math.min(MAX_WIDTH, dragRef.current.startW + delta))
      setWidth(next)
      if (next <= MIN_WIDTH + 20) setCollapsed(true)
      else setCollapsed(false)
    }
    const onUp = () => {
      dragRef.current = null
      document.removeEventListener('mousemove', onMove)
      document.removeEventListener('mouseup', onUp)
    }
    document.addEventListener('mousemove', onMove)
    document.addEventListener('mouseup', onUp)
  }, [width])

  const updateData = useCallback((patch: Partial<StageData>) => {
    if (!selectedNodeId) return
    setNodes(prev => prev.map(n => {
      if (n.id !== selectedNodeId) return n
      return { ...n, data: { ...n.data, ...patch } as TurtleNodeData }
    }))
  }, [selectedNodeId, setNodes])

  return (
    <aside
      className="panel border-l flex-shrink-0 relative"
      style={{ width: collapsed ? 48 : width }}
      data-testid="inspector-panel"
      aria-label="node inspector"
    >
      {/* Drag handle */}
      <div
        onMouseDown={onDragStart}
        style={{
          position: 'absolute',
          left: 0,
          top: 0,
          bottom: 0,
          width: 4,
          cursor: 'ew-resize',
          zIndex: 10,
        }}
        aria-hidden="true"
      />

      {collapsed ? (
        <button
          onClick={() => setCollapsed(false)}
          style={{
            width: 48,
            height: '100%',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            background: 'transparent',
            border: 'none',
            cursor: 'pointer',
            color: 'var(--text-secondary)',
          }}
          aria-label="expand inspector panel"
        >
          ≡
        </button>
      ) : (
        <div className="flex flex-col h-full overflow-y-auto">
          {!selectedNode ? (
            <div
              style={{
                flex: 1,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                color: 'var(--text-tertiary)',
                fontSize: 11,
                textAlign: 'center',
                padding: 16,
              }}
              aria-label="no node selected"
            >
              select a node<br />to inspect
            </div>
          ) : (
            <NodeInspector
              node={selectedNode}
              computeStatus={compute}
              onUpdate={updateData}
            />
          )}
        </div>
      )}
    </aside>
  )
}

type NodeInspectorProps = {
  node: ReturnType<typeof usePipeline>['nodes'][0]
  computeStatus: ReturnType<typeof useCompute>['compute']
  onUpdate: (patch: Partial<StageData>) => void
}

function NodeInspector({ node, computeStatus, onUpdate }: NodeInspectorProps) {
  const data = node.data as StageData
  if (data.kind !== 'stage') return null

  return (
    <div>
      {/* Node title */}
      <div style={{ padding: '12px 12px 8px' }}>
        <div style={{ fontSize: 14, fontWeight: 500, color: 'var(--text-primary)' }}>{data.label}</div>
        <div style={{ fontSize: 11, color: 'var(--text-secondary)', marginTop: 2 }}>
          Stage · {data.compute} · {data.outputType} out
        </div>
      </div>

      <SectionDivider />

      {/* Properties */}
      <Section label="Properties">
        <Field label="output type">
          <input
            className="turtle-input"
            value={data.outputType}
            onChange={e => onUpdate({ outputType: e.target.value })}
            aria-label="output type"
          />
        </Field>
        <Field label="vram hint (GB)">
          <input
            className="turtle-input"
            type="number"
            min={0}
            max={64}
            value={data.vramHintGb ?? ''}
            onChange={e => onUpdate({ vramHintGb: parseFloat(e.target.value) || undefined })}
            aria-label="VRAM hint in gigabytes"
          />
        </Field>
      </Section>

      <SectionDivider />

      {/* Compute target */}
      <Section label="Compute Target">
        <div style={{ display: 'flex', flexDirection: 'column', gap: 1 }}>
          {(() => {
            const groups = ['GPU', 'LLM', 'Agent', 'MCP', 'CPU']
            return groups.map(group => {
              const opts = COMPUTE_OPTIONS.filter(o => o.group === group)
              return (
                <div key={group}>
                  <div style={{
                    fontSize: 9,
                    fontFamily: 'JetBrains Mono, monospace',
                    fontWeight: 600,
                    letterSpacing: '0.08em',
                    textTransform: 'uppercase',
                    color: 'var(--text-tertiary)',
                    padding: '6px 8px 2px',
                  }}>{group}</div>
                  {opts.map(opt => {
                    const status = computeStatus.find(c => c.id === opt.id)
                    const isSelected = data.compute === opt.id
                    const freeGb = status ? status.totalGb - status.usedGb : null
                    const accentColor = group === 'MCP' ? 'var(--accent-amber)'
                      : group === 'Agent' ? 'var(--accent-purple)'
                      : 'var(--accent-blue)'

                    return (
                      <label
                        key={opt.id}
                        data-testid={`compute-option-${opt.id}`}
                        style={{
                          display: 'flex',
                          alignItems: 'center',
                          gap: 8,
                          padding: '4px 8px',
                          borderRadius: 5,
                          cursor: 'pointer',
                          fontSize: 11,
                          fontFamily: 'JetBrains Mono, monospace',
                          color: isSelected ? 'var(--text-primary)' : 'var(--text-secondary)',
                          background: isSelected ? `color-mix(in srgb, ${accentColor} 10%, transparent)` : 'transparent',
                          border: isSelected ? `1px solid color-mix(in srgb, ${accentColor} 40%, transparent)` : '1px solid transparent',
                          transition: 'background 100ms ease, border-color 100ms ease',
                        }}
                      >
                        <input
                          type="radio"
                          name={`compute-${node.id}`}
                          value={opt.id}
                          checked={isSelected}
                          onChange={() => onUpdate({ compute: opt.id })}
                          style={{ accentColor }}
                          aria-label={`set compute target to ${opt.label}`}
                        />
                        <span style={{ flex: 1 }}>{opt.label}</span>
                        {freeGb !== null && freeGb > 0 && (
                          <span style={{ fontSize: 9, color: 'var(--text-tertiary)', fontFamily: 'JetBrains Mono, monospace' }}>
                            {freeGb.toFixed(0)}GB
                          </span>
                        )}
                        {status && (
                          <span
                            className={`status-dot ${status.online ? 'online' : 'offline'}`}
                            aria-label={status.online ? 'online' : 'offline'}
                          />
                        )}
                      </label>
                    )
                  })}
                </div>
              )
            })
          })()}
        </div>
        {data.vramHintGb != null && (
          <div style={{
            marginTop: 8,
            padding: '4px 8px',
            background: 'var(--bg-base)',
            borderRadius: 4,
            fontSize: 10,
            color: 'var(--text-tertiary)',
            fontFamily: 'JetBrains Mono, monospace',
          }}>
            VRAM required: ~{data.vramHintGb}GB
          </div>
        )}
      </Section>

      <SectionDivider />

      {/* Resilience */}
      <Section label="Resilience">
        <Field label="retry">
          <input
            className="turtle-input"
            type="number"
            min={0}
            max={10}
            value={data.retry ?? 1}
            onChange={e => onUpdate({ retry: parseInt(e.target.value) })}
            aria-label="retry count"
          />
        </Field>
        <Field label="timeout (s)">
          <input
            className="turtle-input"
            type="number"
            min={0}
            value={data.timeoutS ?? 600}
            onChange={e => onUpdate({ timeoutS: parseInt(e.target.value) })}
            aria-label="timeout in seconds"
          />
        </Field>
      </Section>

      <SectionDivider />

      {/* Outputs */}
      <Section label="Outputs">
        <div style={{
          fontSize: 12,
          color: 'var(--text-secondary)',
          fontFamily: 'JetBrains Mono, monospace',
          padding: '2px 0',
        }}>
          <span style={{ color: 'var(--text-tertiary)' }}>→ </span>{data.outputType}
        </div>
      </Section>
    </div>
  )
}

function SectionDivider() {
  return <div style={{ height: 0.5, background: 'var(--border-subtle)', margin: '0 0' }} />
}

function Section({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div style={{ padding: '10px 12px' }}>
      <div className="panel-section-header" style={{ padding: '0 0 8px 0' }}>{label}</div>
      {children}
    </div>
  )
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div style={{ marginBottom: 8 }}>
      <div style={{ fontSize: 11, color: 'var(--text-secondary)', marginBottom: 3 }}>{label}</div>
      {children}
    </div>
  )
}
