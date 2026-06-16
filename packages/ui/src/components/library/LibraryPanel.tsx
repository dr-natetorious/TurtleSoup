import { useState, useRef, useCallback, useMemo, useEffect } from 'react'
import { Search, Plus, ChevronDown, ChevronRight } from 'lucide-react'
import { MOCK_LIBRARY_SECTIONS } from '../../mock/pipeline'
import { useStages } from '../../api/stages'
import type { StageInfo } from '../../api/types'

const MIN_WIDTH = 160
const MAX_WIDTH = 380
const DEFAULT_WIDTH = 220

interface LibraryItem {
  id: string
  label: string
  kind: 'stage' | 'pipeline_ref'
  compute?: string
}

interface LibrarySection {
  id: string
  label: string
  defaultOpen: boolean
  items: LibraryItem[]
}

interface SectionState {
  [id: string]: boolean
}

const COMPUTE_GROUP_LABELS: Record<string, string> = {
  gpu: 'GPU Compute',
  mcp: 'MCP Servers',
  agent: 'Agents',
  llm: 'LLM',
  cpu: 'Shared',
  approve: 'Approvals',
}

function stagesToSections(stages: StageInfo[]): LibrarySection[] {
  const groups: Map<string, StageInfo[]> = new Map()
  for (const stage of stages) {
    const key = stage.compute
    if (!groups.has(key)) groups.set(key, [])
    groups.get(key)!.push(stage)
  }

  const sections: LibrarySection[] = []
  for (const [compute, group] of groups) {
    sections.push({
      id: `api-${compute}`,
      label: COMPUTE_GROUP_LABELS[compute] ?? compute,
      defaultOpen: compute === 'gpu' || compute === 'mcp',
      items: group.map(s => ({
        id: s.fn_name,
        label: s.fn_name,
        kind: 'stage' as const,
        compute: s.compute_target,
      })),
    })
  }
  return sections
}

export function LibraryPanel() {
  const [width, setWidth] = useState(DEFAULT_WIDTH)
  const [collapsed, setCollapsed] = useState(false)
  const [search, setSearch] = useState('')

  const stages = useStages()

  const activeSections: LibrarySection[] = useMemo(
    () => (stages.length > 0 ? stagesToSections(stages) : MOCK_LIBRARY_SECTIONS),
    [stages],
  )

  const [sections, setSections] = useState<SectionState>(() =>
    Object.fromEntries(activeSections.map(s => [s.id, s.defaultOpen])),
  )

  // Sync open/closed state when sections change (e.g. server stages loaded after mount)
  useEffect(() => {
    setSections(prev => {
      const next = { ...prev }
      let changed = false
      for (const s of activeSections) {
        if (!(s.id in next)) {
          next[s.id] = s.defaultOpen
          changed = true
        }
      }
      return changed ? next : prev
    })
  }, [activeSections])

  const dragRef = useRef<{ startX: number; startW: number } | null>(null)

  const onResizeDrag = useCallback(
    (e: React.MouseEvent) => {
      e.preventDefault()
      dragRef.current = { startX: e.clientX, startW: width }

      const onMove = (ev: MouseEvent) => {
        if (!dragRef.current) return
        const delta = ev.clientX - dragRef.current.startX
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
    },
    [width],
  )

  const toggleSection = (id: string) => setSections(p => ({ ...p, [id]: !p[id] }))

  const query = search.toLowerCase()
  const filteredSections = activeSections
    .map(section => ({
      ...section,
      items: query ? section.items.filter(item => item.label.includes(query)) : section.items,
    }))
    .filter(s => !query || s.items.length > 0)

  return (
    <aside
      className="panel border-r flex-shrink-0 relative"
      style={{ width: collapsed ? 48 : width }}
      data-testid="library-panel"
      aria-label="library"
    >
      {/* Drag handle */}
      <div
        onMouseDown={onResizeDrag}
        style={{
          position: 'absolute',
          right: 0,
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
          aria-label="expand library"
        >
          ≡
        </button>
      ) : (
        <div className="flex flex-col h-full overflow-hidden">
          {/* Search */}
          <div className="p-2">
            <div className="relative">
              <Search
                size={11}
                style={{
                  position: 'absolute',
                  left: 8,
                  top: '50%',
                  transform: 'translateY(-50%)',
                  color: 'var(--text-tertiary)',
                  pointerEvents: 'none',
                }}
              />
              <input
                type="search"
                placeholder="search stages..."
                value={search}
                onChange={e => setSearch(e.target.value)}
                className="turtle-input"
                style={{ paddingLeft: 24, fontSize: 11 }}
                aria-label="search library"
              />
            </div>
          </div>

          {/* Library sections */}
          <div className="flex-1 overflow-y-auto py-1">
            {filteredSections.map(section => (
              <div key={section.id}>
                <button
                  onClick={() => toggleSection(section.id)}
                  className="panel-section-header w-full text-left flex items-center justify-between cursor-pointer hover:opacity-80"
                  style={{ background: 'transparent', border: 'none' }}
                  aria-expanded={sections[section.id]}
                >
                  <span>{section.label}</span>
                  {sections[section.id] ? (
                    <ChevronDown size={9} style={{ color: 'var(--text-tertiary)' }} />
                  ) : (
                    <ChevronRight size={9} style={{ color: 'var(--text-tertiary)' }} />
                  )}
                </button>

                {(sections[section.id] || !!query) && (
                  <ul style={{ listStyle: 'none', padding: '0 0 4px 0', margin: 0 }}>
                    {section.items.map(item => (
                      <StageItem key={item.id} item={item} />
                    ))}
                  </ul>
                )}
              </div>
            ))}
          </div>

          {/* New pipeline button */}
          <div style={{ padding: '8px 12px', borderTop: '0.5px solid var(--border-subtle)' }}>
            <button
              aria-label="create new pipeline"
              style={{
                width: '100%',
                display: 'flex',
                alignItems: 'center',
                gap: 6,
                padding: '6px 8px',
                borderRadius: 4,
                border: '0.5px dashed var(--border-default)',
                background: 'transparent',
                color: 'var(--text-tertiary)',
                fontSize: 11,
                cursor: 'pointer',
                fontFamily: 'Inter, sans-serif',
              }}
            >
              <Plus size={11} />
              New pipeline
            </button>
          </div>
        </div>
      )}
    </aside>
  )
}

type StageItemProps = {
  item: { id: string; label: string; kind: 'stage' | 'pipeline_ref'; compute?: string }
}

function StageItem({ item }: StageItemProps) {
  const dotColor =
    item.kind === 'pipeline_ref'
      ? 'var(--accent-purple)'
      : item.compute?.startsWith('local')
        ? 'var(--accent-blue)'
        : 'var(--accent-teal)'

  return (
    <li>
      <div
        data-testid={`stage-item-${item.id}`}
        draggable
        onDragStart={e => {
          e.dataTransfer.setData('application/turtle-node', JSON.stringify(item))
          e.dataTransfer.effectAllowed = 'copy'
        }}
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: 8,
          padding: '4px 12px',
          cursor: 'grab',
          fontSize: 12,
          color: 'var(--text-secondary)',
          opacity: 0.82,
          transition: 'opacity 120ms ease, background 120ms ease',
          userSelect: 'none',
        }}
        onMouseEnter={e => {
          const el = e.currentTarget as HTMLElement
          el.style.opacity = '1.0'
          el.style.background = 'rgba(255,255,255,0.04)'
        }}
        onMouseLeave={e => {
          const el = e.currentTarget as HTMLElement
          el.style.opacity = '0.82'
          el.style.background = ''
        }}
        role="button"
        aria-label={`drag ${item.label}`}
      >
        <span
          style={{ width: 5, height: 5, borderRadius: 1, background: dotColor, flexShrink: 0 }}
          aria-hidden="true"
        />
        <span style={{ fontFamily: 'JetBrains Mono, monospace', fontSize: 11 }}>
          {item.label}
        </span>
      </div>
    </li>
  )
}
