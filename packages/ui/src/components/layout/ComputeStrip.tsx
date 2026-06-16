import { useCompute } from '../../context/ComputeContext'

export function ComputeStrip() {
  const { compute } = useCompute()

  return (
    <div
      className="flex items-stretch flex-shrink-0"
      style={{
        height: 34,
        background: 'rgba(8,10,14,0.98)',
        borderTop: '1px solid rgba(255,255,255,0.05)',
      }}
      data-testid="compute-strip"
      aria-label="compute resource status"
    >
      {compute.map((c, i) => {
        const pct = c.totalGb > 0 ? c.usedGb / c.totalGb : 0
        const barColor = pct > 0.9 ? 'var(--vram-crit)'
                       : pct > 0.7 ? 'var(--vram-warn)'
                       : 'var(--vram-ok)'
        const isLast = i === compute.length - 1

        return (
          <div
            key={c.id}
            className="flex items-center gap-2 px-3"
            style={{
              flex: 1,
              borderRight: isLast ? 'none' : '1px solid rgba(255,255,255,0.04)',
              minWidth: 0,
            }}
            aria-label={`${c.label} compute: ${c.usedGb.toFixed(1)}GB used of ${c.totalGb}GB total`}
          >
            <span
              className={`status-dot ${c.online ? 'online' : 'offline'}`}
              aria-hidden="true"
            />
            <span style={{
              fontFamily: 'JetBrains Mono, monospace',
              fontSize: 10,
              color: 'var(--text-secondary)',
              flexShrink: 0,
              whiteSpace: 'nowrap',
            }}>
              {c.label}
            </span>

            {c.totalGb > 0 ? (
              <>
                <div
                  className="vram-bar"
                  style={{ flex: 1, maxWidth: 72 }}
                  role="progressbar"
                  aria-valuenow={Math.round(pct * 100)}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-label={`${c.label} VRAM usage`}
                >
                  <div
                    className="vram-bar-fill"
                    style={{ width: `${Math.round(pct * 100)}%`, background: barColor }}
                  />
                </div>
                <span style={{
                  fontFamily: 'JetBrains Mono, monospace',
                  fontSize: 9,
                  color: 'var(--text-tertiary)',
                  whiteSpace: 'nowrap',
                  flexShrink: 0,
                }}>
                  {c.usedGb.toFixed(1)}/{c.totalGb}GB
                </span>
              </>
            ) : (
              <span style={{ fontSize: 9, color: 'var(--text-tertiary)', fontFamily: 'JetBrains Mono, monospace' }}>
                –
              </span>
            )}

            <span style={{
              fontSize: 9,
              color: c.activeJob ? 'var(--text-secondary)' : 'var(--text-tertiary)',
              whiteSpace: 'nowrap',
              overflow: 'hidden',
              textOverflow: 'ellipsis',
              flex: 1,
              minWidth: 0,
            }}>
              {c.activeJob ?? 'idle'}
            </span>
          </div>
        )
      })}
    </div>
  )
}
