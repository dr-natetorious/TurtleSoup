import { apiFetch } from './client'
import type { PipelineRecord } from './types'

export interface PipelineCreatePayload {
  name: string
  file_path?: string
  graph_json?: string
}

export interface PipelinePatchPayload {
  name?: string
  graph_json?: string
}

export async function createPipeline(payload: PipelineCreatePayload): Promise<PipelineRecord> {
  return apiFetch<PipelineRecord>('/api/pipelines', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export async function patchPipeline(id: string, payload: PipelinePatchPayload): Promise<PipelineRecord> {
  return apiFetch<PipelineRecord>(`/api/pipelines/${id}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  })
}

export async function getPipeline(id: string): Promise<PipelineRecord> {
  return apiFetch<PipelineRecord>(`/api/pipelines/${id}`)
}

export async function listPipelines(): Promise<PipelineRecord[]> {
  return apiFetch<PipelineRecord[]>('/api/pipelines')
}
