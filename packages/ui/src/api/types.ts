export interface StageInfo {
  id: string
  fn_name: string
  compute: string
  compute_target: string
  input_type: string
  output_type: string
  retry: number
  timeout_s: number
}

export interface PipelineRecord {
  id: string
  name: string
  file_path: string
  graph_json: string
  created_at: string
  updated_at: string
}

export interface RunRecord {
  id: string
  pipeline_id: string | null
  status: string
  started_at: string | null
  completed_at: string | null
}

export interface RunCreatePayload {
  pipeline_id?: string
  stages: string[]          // ordered fn_names from canvas topo sort
  initial_input?: string    // JSON-encoded first-stage input
}

export interface RunEvent {
  id: number
  run_id: string
  seq: number
  event_type: string
  stage_id: string | null
  payload: Record<string, unknown>
  ts: string
}
