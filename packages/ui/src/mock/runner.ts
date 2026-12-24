import type { PipelineEvent } from '../types/events'
import type { Node } from '@xyflow/react'
import type { TurtleNodeData, StageData } from '../types/pipeline'

function delay(ms: number) {
  return new Promise<void>(resolve => setTimeout(resolve, ms))
}

export async function* mockRun(
  nodes: Node<TurtleNodeData>[],
  signal: AbortSignal,
): AsyncGenerator<PipelineEvent> {
  yield { type: 'pipeline_started', run_id: 'mock-001' }
  yield { type: 'log_line', text: '▶  Starting pipeline (mock)', level: 'info' }
  yield { type: 'queue_update', depth: 0 }

  const stageNodes = nodes.filter(n => (n.data as TurtleNodeData).kind === 'stage')

  if (stageNodes.length === 0) {
    // Minimum delay so UI can observe the running state
    await delay(300)
    yield { type: 'pipeline_completed', run_id: 'mock-001', duration_s: 0 }
    yield { type: 'log_line', text: '✓ Pipeline completed (no stages)', level: 'info' }
    yield { type: 'queue_update', depth: 0 }
    return
  }

  let totalElapsed = 0

  for (const node of stageNodes) {
    if (signal.aborted) return

    const data = node.data as StageData
    const durationMs = data.mockDurationMs ?? 2000
    const compute = data.compute ?? 'cpu'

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
      const pct = Math.round(((i + 1) / steps) * 100)
      yield {
        type: 'stage_progress',
        node_id: node.id,
        message: `${data.label}: ${pct}%`,
        elapsed_s: ((i + 1) * stepMs) / 1000,
      }
    }

    totalElapsed += durationMs
    const durationS = durationMs / 1000

    yield { type: 'stage_completed', node_id: node.id, duration_s: durationS, output_type: data.outputType ?? 'any' }
    yield { type: 'log_line', text: `  [${data.label}] ✓ completed in ${durationS.toFixed(1)}s`, level: 'info' }
  }

  yield { type: 'pipeline_completed', run_id: 'mock-001', duration_s: totalElapsed / 1000 }
  yield { type: 'log_line', text: `✓ Pipeline completed in ${(totalElapsed / 1000).toFixed(1)}s`, level: 'info' }
  yield { type: 'queue_update', depth: 0 }
}
