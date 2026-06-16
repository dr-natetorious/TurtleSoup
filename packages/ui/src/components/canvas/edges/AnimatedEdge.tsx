import { memo, useEffect, useRef, useState } from 'react'
import { getSmoothStepPath, MarkerType, type EdgeProps } from '@xyflow/react'
import { usePipeline } from '../../../context/PipelineContext'

/* Data type → stroke color */
function edgeColor(dataType?: string): string {
  const t = (dataType ?? '').toLowerCase()
  if (t === 'mesh' || t === '3d' || t === 'fbx' || t === 'glb' || t === 'blend' || t === 'uasset') return '#2DB896'
  if (t === 'image' || t === 'img' || t === 'png' || t === 'jpg' || t === 'cpp' || t === 'h') return '#E8A030'
  if (t === 'audio' || t === 'wav' || t === 'mp3') return '#9B6DD8'
  if (t === 'str' || t === 'text' || t === 'string') return '#5B6BD8'
  return '#6B7890'
}

function edgeGlowColor(dataType?: string): string {
  const t = (dataType ?? '').toLowerCase()
  if (t === 'mesh' || t === '3d' || t === 'fbx' || t === 'glb' || t === 'blend' || t === 'uasset') return 'rgba(45,184,150,0.7)'
  if (t === 'image' || t === 'img' || t === 'png' || t === 'jpg' || t === 'cpp' || t === 'h') return 'rgba(232,160,48,0.7)'
  if (t === 'audio' || t === 'wav' || t === 'mp3') return 'rgba(155,109,216,0.7)'
  if (t === 'str' || t === 'text' || t === 'string') return 'rgba(91,107,216,0.7)'
  return 'rgba(255,255,255,0.3)'
}

/* Spark particles on new connection */
function SparkParticles({ x, y, color }: { x: number; y: number; color: string }) {
  const angles = [0, 45, 90, 135, 180, 225, 270, 315]
  return (
    <g style={{ pointerEvents: 'none' }}>
      {angles.map((angle, i) => {
        const rad = (angle * Math.PI) / 180
        const dist = 20 + Math.random() * 14
        const px = Math.cos(rad) * dist
        const py = Math.sin(rad) * dist
        return (
          <circle
            key={i}
            cx={x}
            cy={y}
            r={2}
            fill={color}
            style={{
              animation: `particle-burst-svg 320ms ease-out ${i * 12}ms forwards`,
              opacity: 0,
              '--tx': `${px}px`,
              '--ty': `${py}px`,
            } as React.CSSProperties}
          />
        )
      })}
    </g>
  )
}

export const AnimatedEdge = memo(function AnimatedEdge({
  id, sourceX, sourceY, targetX, targetY,
  sourcePosition, targetPosition, data,
}: EdgeProps) {
  const { runningEdges } = usePipeline()
  const isRunning = runningEdges.has(id)
  const [showSparks, setShowSparks] = useState(true)
  const sparkTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  useEffect(() => {
    setShowSparks(true)
    sparkTimeoutRef.current = setTimeout(() => setShowSparks(false), 400)
    return () => {
      if (sparkTimeoutRef.current) clearTimeout(sparkTimeoutRef.current)
    }
  }, [])

  const [edgePath] = getSmoothStepPath({
    sourceX, sourceY, sourcePosition,
    targetX, targetY, targetPosition,
    borderRadius: 14,
  })

  const dataType = data?.dataType as string | undefined
  const stroke = edgeColor(dataType)
  const glow = edgeGlowColor(dataType)
  const midX = (sourceX + targetX) / 2
  const midY = (sourceY + targetY) / 2

  return (
    <g>
      {/* Hit area */}
      <path d={edgePath} fill="none" stroke="transparent" strokeWidth={14} />

      {/* Active pulse glow halo */}
      {isRunning && (
        <path
          d={edgePath}
          fill="none"
          stroke={stroke}
          strokeWidth={6}
          strokeOpacity={0}
          style={{
            animation: 'edge-pulse-glow 1.8s ease-in-out infinite',
            ['--edge-glow-color' as string]: glow,
          }}
        />
      )}

      {/* Main visible edge */}
      <path
        id={id}
        d={edgePath}
        fill="none"
        stroke={stroke}
        strokeWidth={isRunning ? 2 : 1.5}
        strokeOpacity={isRunning ? 1 : 0.6}
        strokeDasharray={isRunning ? '8 5' : undefined}
        style={isRunning ? {
          animation: 'edge-flow 600ms linear infinite',
          filter: `drop-shadow(0 0 4px ${glow})`,
        } : undefined}
        markerEnd={`url(#arrow-${isRunning ? 'active' : 'idle'}-${id})`}
      />

      {/* Per-edge arrow markers (colored to match) */}
      <defs>
        <marker
          id={`arrow-idle-${id}`}
          markerWidth="8" markerHeight="8"
          refX="7" refY="4"
          orient="auto"
          markerUnits="userSpaceOnUse"
        >
          <path d="M0,0 L0,8 L8,4 z" fill={stroke} opacity="0.45" />
        </marker>
        <marker
          id={`arrow-active-${id}`}
          markerWidth="8" markerHeight="8"
          refX="7" refY="4"
          orient="auto"
          markerUnits="userSpaceOnUse"
        >
          <path d="M0,0 L0,8 L8,4 z" fill={stroke} />
        </marker>
      </defs>

      {/* Spark particles on new connection (only first 400ms) */}
      {showSparks && (
        <SparkParticles x={midX} y={midY} color={stroke} />
      )}
    </g>
  )
})

export const edgeTypes = {
  animated: AnimatedEdge,
}

export const defaultEdgeOptions = {
  type: 'animated',
  markerEnd: {
    type: MarkerType.ArrowClosed,
    width: 8,
    height: 8,
  },
}

export function EdgeDefs() {
  return (
    <svg style={{ position: 'absolute', width: 0, height: 0, overflow: 'hidden' }}>
      <defs>
        <style>{`
          @keyframes particle-burst-svg {
            0%   { transform: translate(0,0) scale(1); opacity: 0.9; }
            100% { transform: translate(var(--tx,20px),var(--ty,-20px)) scale(0); opacity: 0; }
          }
        `}</style>
      </defs>
    </svg>
  )
}
