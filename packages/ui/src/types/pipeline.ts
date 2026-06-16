// Execution targets — three distinct classes of executor
export type LocalGPU    = 'local-5060ti' | 'local-3060x2'
export type CloudLLM    = 'litellm' | 'bedrock'
export type MCPServer   = 'mcp-unreal' | 'mcp-blender' | 'mcp-shell'
export type AgentTarget = 'agent-claude' | 'agent-qwen'
export type CPUTarget   = 'cpu'

export type ComputeTarget = LocalGPU | CloudLLM | MCPServer | AgentTarget | CPUTarget

export type NodeKind = 'stage' | 'pipeline_ref' | 'control_flow' | 'approve' | 'quality_gate' | 'pipeline_io'

export type NodeState = 'idle' | 'running' | 'completed' | 'failed' | 'skipped'

// Index signature required by @xyflow/react Node<T extends Record<string, unknown>>
export interface StageData extends Record<string, unknown> {
  kind: 'stage'
  label: string
  fnName: string
  inputType: string
  outputType: string
  compute: ComputeTarget
  retry?: number
  timeoutS?: number
  vramHintGb?: number
  mockDurationMs: number
  mockVramPeakGb?: number
}

export interface PipelineRefData extends Record<string, unknown> {
  kind: 'pipeline_ref'
  label: string
  namespace: string
  name: string
  version: string
  inputType: string
  outputType: string
  stageCount: number
  lastRunMs?: number
  mockDurationMs: number
}

export type TurtleNodeData = StageData | PipelineRefData

export interface RunLog {
  text: string
  level: 'info' | 'warn' | 'error'
  ts: number
}

export interface ComputeStatus {
  id: ComputeTarget
  label: string
  usedGb: number
  totalGb: number
  online: boolean
  activeJob?: string
}

export interface PipelineLevel {
  id: string
  label: string
  transform: { x: number; y: number; zoom: number }
}
