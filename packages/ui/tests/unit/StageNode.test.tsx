import { describe, it, expect, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import { ReactFlowProvider } from '@xyflow/react'
import { StageNode } from '../../src/components/canvas/nodes/StageNode'
import type { StageData } from '../../src/types/pipeline'

vi.mock('../../src/context/PipelineContext', () => ({
  usePipeline: () => ({
    nodeStates: {},
    nodeElapsed: {},
    nodeDurations: {},
    nodeErrors: {},
  }),
}))

const baseData: StageData = {
  kind: 'stage',
  label: 'txt2img',
  fnName: 'txt2img',
  inputType: 'str',
  outputType: 'Image',
  compute: 'local-5060ti',
  mockDurationMs: 4000,
}

type NodeOverrides = {
  selected?: boolean
  data?: StageData
}

function renderNode(overrides: NodeOverrides = {}) {
  const props = {
    id: 'test-node',
    data: baseData,
    selected: false,
    type: 'stage' as const,
    dragging: false as const,
    draggable: true as const,
    selectable: true as const,
    deletable: true as const,
    zIndex: 1,
    isConnectable: true,
    positionAbsoluteX: 0,
    positionAbsoluteY: 0,
    ...overrides,
  }
  return render(
    <ReactFlowProvider>
      <StageNode {...props} />
    </ReactFlowProvider>
  )
}

describe('StageNode', () => {
  it('renders node label', () => {
    renderNode()
    expect(screen.getByText('txt2img')).toBeInTheDocument()
  })

  it('renders compute badge', () => {
    renderNode()
    expect(screen.getByText('5060ti')).toBeInTheDocument()
  })

  it('renders I/O types', () => {
    renderNode()
    expect(screen.getByText('str')).toBeInTheDocument()
    expect(screen.getByText('Image')).toBeInTheDocument()
  })

  it('has correct testid and aria-label', () => {
    renderNode()
    const node = screen.getByTestId('node-test-node')
    expect(node).toBeInTheDocument()
    expect(node).toHaveAttribute('aria-label', expect.stringContaining('txt2img'))
  })

  it('shows selected state', () => {
    renderNode({ selected: true })
    expect(screen.getByTestId('node-test-node')).toHaveClass('node-selected')
  })
})

describe('StageNode compute badges', () => {
  it('renders litellm badge with cloud style', () => {
    renderNode({ data: { ...baseData, compute: 'litellm' as const } })
    const badge = screen.getByText('litellm')
    expect(badge).toHaveClass('badge-cloud')
  })
})
