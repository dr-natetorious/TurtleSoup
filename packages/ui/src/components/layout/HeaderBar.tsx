import { useCompute } from '../../context/ComputeContext'
import { usePipeline } from '../../context/PipelineContext'

export function HeaderBar() {
  const { pipelineName, pipelineVersion, navigationStack } = usePipeline()
  const { compute } = useCompute()

  const gpuCompute = compute.filter(c => c.totalGb > 0)

  return (
    <header
      className="flex items-center px-3 gap-3 flex-shrink-0"
      style={{
        height: 44,
        background: 'rgba(8,10,14,0.96)',
        backdropFilter: 'blur(12px)',
        borderBottom: '1px solid rgba(255,255,255,0.06)',
        zIndex: 50,
      }}
      data-testid="header-bar"
    >
      {/* Logo */}
      <div className="flex items-center gap-2 flex-shrink-0">
        <span style={{ fontSize: 15 }} role="img" aria-label="turtle">🐢</span>
        <span
          style={{
            fontFamily: 'JetBrains Mono, monospace',
            fontSize: 11,
            fontWeight: 600,
            color: 'var(--text-primary)',
            letterSpacing: '0.06em',
            textTransform: 'uppercase',
          }}
        >
          turtle
        </span>
      </div>

      <div style={{ width: 0.5, height: 16, background: 'rgba(255,255,255,0.1)' }} />

      {/* Breadcrumb */}
      <nav className="flex items-center gap-1 flex-1 min-w-0" aria-label="pipeline navigation">
        <span
          style={{
            fontSize: 13,
            fontWeight: 500,
            color: 'var(--text-primary)',
            letterSpacing: '-0.01em',
            whiteSpace: 'nowrap',
          }}
        >
          {pipelineName}
        </span>
        <span
          className="node-badge"
          style={{ flexShrink: 0 }}
          aria-label={`version ${pipelineVersion}`}
        >
          v{pipelineVersion}
        </span>

        {navigationStack.map((level, i) => (
          <span key={level.id} className="flex items-center gap-1">
            <span style={{ color: 'var(--text-tertiary)', fontSize: 12 }}>›</span>
            <button
              style={{
                fontSize: 13,
                color: i === navigationStack.length - 1 ? 'var(--text-primary)' : 'var(--text-tertiary)',
                background: 'none',
                border: 'none',
                padding: 0,
                cursor: 'pointer',
                fontFamily: 'inherit',
              }}
            >
              {level.label}
            </button>
          </span>
        ))}
      </nav>

      {/* Compute status chips */}
      <div className="flex items-center gap-3 flex-shrink-0" data-testid="compute-status-chips">
        {gpuCompute.map(c => {
          const pct = c.totalGb > 0 ? c.usedGb / c.totalGb : 0
          const barColor = pct > 0.9 ? 'var(--vram-crit)' : pct > 0.7 ? 'var(--vram-warn)' : 'var(--vram-ok)'
          return (
            <div
              key={c.id}
              className="flex items-center gap-1.5"
              title={`${c.label}: ${c.usedGb.toFixed(1)} / ${c.totalGb}GB`}
            >
              <span
                className={`status-dot ${c.online ? 'online' : 'offline'}`}
                aria-label={c.online ? 'online' : 'offline'}
              />
              <span style={{
                fontSize: 10,
                color: 'var(--text-secondary)',
                fontFamily: 'JetBrains Mono, monospace',
                whiteSpace: 'nowrap',
              }}>
                {c.label}
              </span>
              <div
                style={{
                  width: 40,
                  height: 3,
                  background: 'rgba(255,255,255,0.08)',
                  borderRadius: 2,
                  overflow: 'hidden',
                }}
              >
                <div
                  style={{
                    width: `${Math.round(pct * 100)}%`,
                    height: '100%',
                    background: barColor,
                    borderRadius: 2,
                    transition: 'width 600ms ease, background-color 600ms ease',
                  }}
                />
              </div>
              <span style={{
                fontSize: 9,
                color: 'var(--text-tertiary)',
                fontFamily: 'JetBrains Mono, monospace',
              }}>
                {Math.round(pct * 100)}%
              </span>
            </div>
          )
        })}
      </div>
    </header>
  )
}
