import type { Node, Edge } from '@xyflow/react'
import type { TurtleNodeData } from '../types/pipeline'

export const MOCK_NODES: Node<TurtleNodeData>[] = [
  {
    id: 'blend_export',
    type: 'stage',
    position: { x: 60, y: 200 },
    data: {
      kind: 'stage',
      label: 'blender_export',
      fnName: 'blender_export',
      inputType: 'blend',
      outputType: 'FBX',
      compute: 'cpu',
      retry: 1,
      timeoutS: 60,
      mockDurationMs: 2800,
    },
  },
  {
    id: 'ue_import',
    type: 'stage',
    position: { x: 300, y: 200 },
    data: {
      kind: 'stage',
      label: 'ue_import',
      fnName: 'ue_import',
      inputType: 'FBX',
      outputType: 'UAsset',
      compute: 'mcp-unreal',
      retry: 2,
      timeoutS: 120,
      mockDurationMs: 3500,
    },
  },
  {
    id: 'assign_mats',
    type: 'stage',
    position: { x: 540, y: 200 },
    data: {
      kind: 'stage',
      label: 'assign_materials',
      fnName: 'assign_materials',
      inputType: 'UAsset',
      outputType: 'UAsset',
      compute: 'mcp-unreal',
      retry: 1,
      timeoutS: 30,
      mockDurationMs: 1200,
    },
  },
  {
    id: 'gen_cpp',
    type: 'stage',
    position: { x: 780, y: 200 },
    data: {
      kind: 'stage',
      label: 'generate_cpp',
      fnName: 'generate_cpp',
      inputType: 'UAsset',
      outputType: 'cpp',
      compute: 'agent-claude',
      retry: 2,
      timeoutS: 60,
      mockDurationMs: 4500,
    },
  },
  {
    id: 'compile',
    type: 'stage',
    position: { x: 1020, y: 200 },
    data: {
      kind: 'stage',
      label: 'compile_ue',
      fnName: 'compile_ue',
      inputType: 'cpp',
      outputType: 'UAsset',
      compute: 'mcp-unreal',
      retry: 1,
      timeoutS: 300,
      mockDurationMs: 6000,
    },
  },
]

export const MOCK_EDGES: Edge[] = [
  {
    id: 'e1',
    source: 'blend_export',
    target: 'ue_import',
    type: 'animated',
    data: { dataType: 'FBX' },
  },
  {
    id: 'e2',
    source: 'ue_import',
    target: 'assign_mats',
    type: 'animated',
    data: { dataType: 'UAsset' },
  },
  {
    id: 'e3',
    source: 'assign_mats',
    target: 'gen_cpp',
    type: 'animated',
    data: { dataType: 'UAsset' },
  },
  {
    id: 'e4',
    source: 'gen_cpp',
    target: 'compile',
    type: 'animated',
    data: { dataType: 'cpp' },
  },
]

export const MOCK_PIPELINE_NAME = 'firetruck_asset'
export const MOCK_PIPELINE_VERSION = '1.0'

export const MOCK_LIBRARY_SECTIONS = [
  {
    id: 'ue5-pipeline',
    label: 'UE5 Pipeline',
    defaultOpen: true,
    items: [
      { id: 'blender_export',    label: 'blender_export',    kind: 'stage' as const, compute: 'cpu' as const },
      { id: 'ue_import',         label: 'ue_import',         kind: 'stage' as const, compute: 'cpu' as const },
      { id: 'assign_materials',  label: 'assign_materials',  kind: 'stage' as const, compute: 'cpu' as const },
      { id: 'generate_cpp',      label: 'generate_cpp',      kind: 'stage' as const, compute: 'litellm' as const },
      { id: 'compile_ue',        label: 'compile_ue',        kind: 'stage' as const, compute: 'cpu' as const },
    ],
  },
  {
    id: 'ai-gen',
    label: 'AI Generation',
    defaultOpen: false,
    items: [
      { id: 'txt2img',         label: 'txt2img',         kind: 'stage' as const, compute: 'local-5060ti' as const },
      { id: 'hy3d_generate',   label: 'hy3d_generate',   kind: 'stage' as const, compute: 'local-5060ti' as const },
      { id: 'texture_refine',  label: 'texture_refine',  kind: 'stage' as const, compute: 'local-5060ti' as const },
      { id: 'refine_prompt',   label: 'refine_prompt',   kind: 'stage' as const, compute: 'litellm' as const },
    ],
  },
  {
    id: 'code-dev',
    label: 'Code Dev',
    defaultOpen: false,
    items: [
      { id: 'git_diff',      label: 'git_diff',      kind: 'stage' as const, compute: 'cpu' as const },
      { id: 'code_review',   label: 'code_review',   kind: 'stage' as const, compute: 'litellm' as const },
      { id: 'test_generate', label: 'test_generate', kind: 'stage' as const, compute: 'litellm' as const },
      { id: 'test_run',      label: 'test_run',      kind: 'stage' as const, compute: 'cpu' as const },
    ],
  },
  {
    id: 'mcp-agents',
    label: 'MCP / Agents',
    defaultOpen: false,
    items: [
      { id: 'mcp-unreal',   label: 'mcp:unreal',   kind: 'stage' as const, compute: 'mcp-unreal' as const },
      { id: 'mcp-blender',  label: 'mcp:blender',  kind: 'stage' as const, compute: 'mcp-blender' as const },
      { id: 'mcp-shell',    label: 'mcp:shell',    kind: 'stage' as const, compute: 'mcp-shell' as const },
      { id: 'agent-claude', label: 'agent:claude', kind: 'stage' as const, compute: 'agent-claude' as const },
      { id: 'agent-qwen',   label: 'agent:qwen',   kind: 'stage' as const, compute: 'agent-qwen' as const },
    ],
  },
  {
    id: 'shared',
    label: 'Shared',
    defaultOpen: false,
    items: [
      { id: 'llm',          label: 'llm',          kind: 'stage' as const, compute: 'litellm' as const },
      { id: 'human_gate',   label: 'human_gate',   kind: 'stage' as const, compute: 'cpu' as const },
      { id: 'quality_gate', label: 'quality_gate', kind: 'stage' as const, compute: 'cpu' as const },
      { id: 'shell',        label: 'shell',        kind: 'stage' as const, compute: 'cpu' as const },
    ],
  },
]
