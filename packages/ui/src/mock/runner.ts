import type { PipelineEvent } from '../types/events'
import type { Node } from '@xyflow/react'
import type { TurtleNodeData, StageData } from '../types/pipeline'

function delay(ms: number) {
  return new Promise<void>(resolve => setTimeout(resolve, ms))
}

const STAGE_ORDER = ['blend_export', 'ue_import', 'assign_mats', 'gen_cpp', 'compile']

export async function* mockRun(
  nodes: Node<TurtleNodeData>[],
  signal: AbortSignal,
): AsyncGenerator<PipelineEvent> {
  yield { type: 'pipeline_started', run_id: 'mock-001' }
  yield { type: 'log_line', text: '▶  Starting firetruck_asset pipeline', level: 'info' }
  yield { type: 'queue_update', depth: 0 }

  const orderedNodes = STAGE_ORDER
    .map(id => nodes.find(n => n.id === id))
    .filter((n): n is Node<TurtleNodeData> => n != null)

  let totalElapsed = 0

  for (const node of orderedNodes) {
    if (signal.aborted) return

    const data = node.data as StageData
    const durationMs = data.mockDurationMs
    const compute = data.compute

    yield {
      type: 'stage_started',
      node_id: node.id,
      compute,
      started_at: new Date().toISOString(),
    }
    yield { type: 'log_line', text: `  [${data.label}] starting on ${compute}`, level: 'info' }

    const steps = Math.max(2, Math.floor(durationMs / 600))
    const stepMs = durationMs / steps

    for (let i = 0; i < steps; i++) {
      if (signal.aborted) return
      await delay(stepMs)
      const elapsedS = ((i + 1) * stepMs) / 1000

      yield {
        type: 'stage_progress',
        node_id: node.id,
        message: getProgressMessage(data.label, i, steps),
        elapsed_s: elapsedS,
      }
    }

    totalElapsed += durationMs
    const durationS = durationMs / 1000

    yield { type: 'stage_completed', node_id: node.id, duration_s: durationS, output_type: data.outputType }
    yield { type: 'log_line', text: `  [${data.label}] ✓ completed in ${durationS.toFixed(1)}s`, level: 'info' }
  }

  yield { type: 'pipeline_completed', run_id: 'mock-001', duration_s: totalElapsed / 1000 }
  yield { type: 'log_line', text: `✓ firetruck_asset completed in ${(totalElapsed / 1000).toFixed(1)}s`, level: 'info' }
  yield { type: 'queue_update', depth: 0 }
}

function getProgressMessage(label: string, step: number, total: number): string {
  const pct = Math.round((step / total) * 100)
  const messages: Record<string, string[]> = {
    blender_export: [
      'Opening FireTruck.blend...',
      'Fixing material slots...',
      `Exporting FBX... ${pct}%`,
      'Validating geometry...',
    ],
    ue_import: [
      'Launching UnrealEditor-Cmd...',
      'Importing FBX via Python API...',
      `Generating LODs... ${pct}%`,
      'Writing to Content/Vehicle/FireTruck/',
    ],
    assign_materials: [
      'Locating M_FireTruck_Body...',
      'Assigning material slots...',
      'Saving UAsset...',
    ],
    generate_cpp: [
      'Sending schema to Qwen3...',
      'Generating VehicleBase subclass...',
      'Writing FireTruck.h / FireTruck.cpp...',
      `Validating syntax... ${pct}%`,
    ],
    compile_ue: [
      'Running UnrealBuildTool...',
      `Compiling FireTruck.cpp... ${pct}%`,
      'Linking game module...',
      'Hot-reloading editor...',
    ],
  }
  const msgs = messages[label] ?? [`Processing... ${pct}%`]
  return msgs[Math.min(step, msgs.length - 1)] ?? `Processing... ${pct}%`
}
