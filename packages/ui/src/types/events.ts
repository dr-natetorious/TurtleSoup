export type PipelineEvent =
  | { type: 'pipeline_started';   run_id: string }
  | { type: 'stage_started';      node_id: string; compute: string; started_at: string }
  | { type: 'stage_progress';     node_id: string; message: string; elapsed_s: number }
  | { type: 'stage_completed';    node_id: string; duration_s: number; output_type: string }
  | { type: 'stage_failed';       node_id: string; error: string; duration_s: number }
  | { type: 'pipeline_completed'; run_id: string; duration_s: number }
  | { type: 'pipeline_failed';    run_id: string; error: string }
  | { type: 'vram_update';        compute: string; used_gb: number; total_gb: number }
  | { type: 'log_line';           text: string; level: 'info' | 'warn' | 'error' }
  | { type: 'queue_update';       depth: number }
