import { useEffect, useRef, useState } from 'react'
import { Play, Square, GitBranch } from 'lucide-react'
import { usePipeline } from '../../context/PipelineContext'

export function ExecutionBar() {
  const { isRunning, logs, runPipeline, stopPipeline, nodeStates } = usePipeline()
  const logRef = useRef<HTMLDivElement>(null)
  const [elapsed, setElapsed] = useState(0)
  const startRef = useRef<number | null>(null)
  const [initialInput, setInitialInput] = useState('')

  useEffect(() => {
    if (isRunning) {
      startRef.current = Date.now()
      const timer = setInterval(() => {
        setElapsed(Math.floor((Date.now() - (startRef.current ?? Date.now())) / 1000))
      }, 1000)
      return () => clearInterval(timer)
    } else {
      startRef.current = null
      setElapsed(0)
    }
  }, [isRunning])

  useEffect(() => {
    if (logRef.current) {
      logRef.current.scrollLeft = logRef.current.scrollWidth
    }
  }, [logs])

  const lastLog = logs[logs.length - 1]

  const completedCount = Object.values(nodeStates).filter(s => s === 'completed').length
  const failedCount   = Object.values(nodeStates).filter(s => s === 'failed').length
  const totalCount = Object.keys(nodeStates).length || 5

  const formatElapsed = (s: number) => {
    if (s < 60) return `${s}s`
    return `${Math.floor(s / 60)}m ${s % 60}s`
  }

  let statusColor = 'var(--accent-blue)'
  let statusLabel = 'running'
  if (!isRunning && completedCount === totalCount) { statusColor = 'var(--accent-teal)'; statusLabel = 'completed' }
  if (!isRunning && failedCount > 0)               { statusColor = 'var(--accent-coral)'; statusLabel = 'failed' }
  if (!isRunning && completedCount === 0 && failedCount === 0) statusLabel = 'idle'

  return (
    <div
      className="flex items-center gap-3 px-3 flex-shrink-0"
      style={{
        height: 48,
        background: 'rgba(8,10,14,0.97)',
        borderTop: '1px solid rgba(255,255,255,0.06)',
      }}
      data-testid="execution-bar"
    >
      {/* Run / Stop button */}
      <button
        onClick={isRunning ? stopPipeline : () => runPipeline(initialInput || undefined)}
        data-testid={isRunning ? 'stop-button' : 'run-button'}
        aria-label={isRunning ? 'stop pipeline' : 'run pipeline'}
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: 6,
          padding: '6px 14px',
          borderRadius: 6,
          border: 'none',
          cursor: 'pointer',
          fontFamily: 'Inter, sans-serif',
          fontSize: 12,
          fontWeight: 500,
          transition: 'background 150ms ease, box-shadow 150ms ease',
          background: isRunning
            ? 'rgba(255,255,255,0.07)'
            : 'linear-gradient(135deg, #2DB896, #24A080)',
          color: isRunning ? 'var(--text-secondary)' : '#fff',
          flexShrink: 0,
          boxShadow: isRunning
            ? 'none'
            : '0 0 16px 4px rgba(45,184,150,0.25), inset 0 1px 0 rgba(255,255,255,0.15)',
        }}
      >
        {isRunning ? (
          <>
            <Square size={11} strokeWidth={2} />
            {formatElapsed(elapsed)}
          </>
        ) : (
          <>
            <Play size={11} strokeWidth={2} fill="currentColor" />
            Run
          </>
        )}
      </button>

      {/* Branch button */}
      <button
        aria-label="create pipeline branch"
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: 5,
          padding: '5px 10px',
          borderRadius: 6,
          border: '0.5px solid rgba(255,255,255,0.1)',
          cursor: 'pointer',
          fontFamily: 'Inter, sans-serif',
          fontSize: 11,
          background: 'transparent',
          color: 'var(--text-secondary)',
          flexShrink: 0,
          transition: 'border-color 100ms ease, color 100ms ease',
        }}
      >
        <GitBranch size={11} strokeWidth={2} />
        Branch
      </button>

      {/* Initial input */}
      <input
        type="text"
        value={initialInput}
        onChange={e => setInitialInput(e.target.value)}
        placeholder="input…"
        disabled={isRunning}
        aria-label="pipeline initial input"
        style={{
          width: 120,
          flexShrink: 0,
          padding: '4px 8px',
          borderRadius: 4,
          border: '0.5px solid rgba(255,255,255,0.1)',
          background: 'rgba(255,255,255,0.04)',
          color: 'var(--text-secondary)',
          fontFamily: 'JetBrains Mono, monospace',
          fontSize: 11,
          outline: 'none',
        }}
      />

      <div style={{ width: 0.5, height: 16, background: 'rgba(255,255,255,0.08)', flexShrink: 0 }} />

      {/* Log stream */}
      <div
        ref={logRef}
        data-testid="log-stream"
        aria-live="polite"
        aria-label="pipeline log output"
        style={{
          flex: 1,
          fontFamily: 'JetBrains Mono, monospace',
          fontSize: 11,
          color: lastLog?.level === 'error' ? 'var(--accent-coral)'
               : lastLog?.level === 'warn'  ? 'var(--accent-amber)'
               : 'var(--text-tertiary)',
          whiteSpace: 'nowrap',
          overflow: 'hidden',
          textOverflow: 'ellipsis',
          minWidth: 0,
        }}
      >
        {lastLog?.text ?? (statusLabel === 'idle' ? '— ready' : '')}
      </div>

      {/* Status indicator */}
      {statusLabel !== 'idle' && (
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 6,
            flexShrink: 0,
            fontSize: 11,
            color: 'var(--text-secondary)',
          }}
        >
          <span style={{
            width: 6,
            height: 6,
            borderRadius: '50%',
            background: statusColor,
            flexShrink: 0,
            boxShadow: isRunning ? `0 0 8px 2px ${statusColor}` : 'none',
            transition: 'box-shadow 300ms ease',
          }} />
          {statusLabel}
          {isRunning && (
            <span style={{ color: 'var(--text-tertiary)' }}>{formatElapsed(elapsed)}</span>
          )}
        </div>
      )}
    </div>
  )
}
