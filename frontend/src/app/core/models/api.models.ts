// FICHIER GENERE par scripts/generate_ts_models.py a partir de /openapi.json : ne pas modifier a la main.
// Les dates (string) sont en heure locale du site, SANS fuseau horaire (ex. 2016-02-24T02:00:00).

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface BuildingDetail {
  building_id: number;
  site_id: number | null;
  primary_use: string | null;
  square_feet: number | null;
  year_built: number | null;
  floor_count: number | null;
  n_events: number;
  n_high: number;
  max_priority: 'faible' | 'moyenne' | 'haute' | null;
  events_by_priority: Record<string, number>;
  readings_first: string | null;
  readings_last: string | null;
  readings_count: number;
  expected_hours: number;
  coverage_ratio: number | null;
}

export interface BuildingSummary {
  building_id: number;
  site_id: number | null;
  primary_use: string | null;
  square_feet: number | null;
  year_built: number | null;
  floor_count: number | null;
  n_events: number;
  n_high: number;
  max_priority: 'faible' | 'moyenne' | 'haute' | null;
}

export interface ByUse {
  definition: string;
  total_events: number;
  total_buildings: number;
  items: UseBreakdown[];
}

export interface ComponentStatus {
  status: 'ok' | 'error' | 'not_configured';
  detail: string | null;
}

export interface Coverage {
  window_start: string | null;
  window_end: string | null;
  measured_hours: number;
  expected_hours: number;
  ratio: number | null;
}

export interface ErrorDetail {
  field: string | null;
  message: string;
  type: string | null;
}

export interface ErrorResponse {
  code: string;
  message: string;
  details: ErrorDetail[] | null;
}

export interface EventDetail {
  id: number;
  export_event_id: number;
  incident_id: number;
  building_id: number;
  site_id: number;
  primary_use: string | null;
  start: string;
  end: string;
  duration_hours: number;
  max_score: number;
  priority: 'faible' | 'moyenne' | 'haute';
  priority_points: number;
  category: string;
  cat_forme: string;
  cat_duree: string;
  cat_portee: string;
  cat_moment: string;
  has_explanation: boolean;
  peak_time: string;
  scored_hours: number;
  missing_hours: number;
  anomalous_hours: number;
  seed_hours: number;
  mean_score: number;
  ratio_min: number | null;
  ratio_mean: number | null;
  ratio_max: number | null;
  peak_meter_reading: number;
  peak_mediane_ref: number;
  peak_expected_reading: number | null;
  reading_range: number;
  flat_reading: boolean;
  site_buildings_affected: number;
  site_share_affected: number;
  priority_reasons: string;
  points_shape: number;
  points_duration: number;
  points_scope: number;
  points_score: number;
  points_constant: number;
  incident: IncidentSummary;
  evidence: Record<string, unknown> | null;
}

export interface EventSummary {
  id: number;
  export_event_id: number;
  incident_id: number;
  building_id: number;
  site_id: number;
  primary_use: string | null;
  start: string;
  end: string;
  duration_hours: number;
  max_score: number;
  priority: 'faible' | 'moyenne' | 'haute';
  priority_points: number;
  category: string;
  cat_forme: string;
  cat_duree: string;
  cat_portee: string;
  cat_moment: string;
  has_explanation: boolean;
}

export interface EventWindow {
  event: EventSummary;
  peak_time: string;
  window_start: string;
  window_end: string;
  points: ReadingPoint[];
  gaps: Gap[];
  coverage: Coverage;
}

export interface ExplanationCheck {
  action: string;
  reason: string;
}

export interface ExplanationContent {
  summary: string;
  observations: string[];
  cannot_conclude: string;
  checks: ExplanationCheck[];
  reliability_note: string | null;
}

export interface ExplanationFacts {
  priority: 'faible' | 'moyenne' | 'haute';
  priority_points: number;
  max_score: number;
}

export interface ExplanationIssue {
  code: string;
  detail: string;
}

export interface ExplanationOut {
  id: number | null;
  event_id: number;
  language: 'fr' | 'en';
  status: 'not_generated' | 'ok' | 'ok_with_issues' | 'provider_error' | 'validation_error';
  prompt_version: string | null;
  model: string | null;
  content: ExplanationContent | null;
  issues: ExplanationIssue[];
  sources: ExplanationSourceOut[];
  retrieval_query: string | null;
  retrieval_note: string | null;
  error_message: string | null;
  input_tokens: number | null;
  output_tokens: number | null;
  total_tokens: number | null;
  latency_seconds: number | null;
  created_at: string | null;
  facts: ExplanationFacts;
}

export interface ExplanationSourceOut {
  label: string;
  rank: number;
  doc_id: string;
  title: string;
  url: string | null;
  page: number;
  score: number;
  excerpt: string | null;
  cited: boolean;
}

export interface ExplanationSummary {
  explanation_id: number | null;
  event_id: number;
  incident_id: number;
  building_id: number;
  priority: 'faible' | 'moyenne' | 'haute';
  priority_points: number;
  language: 'fr' | 'en';
  status: 'not_generated' | 'ok' | 'ok_with_issues' | 'provider_error' | 'validation_error';
  prompt_version: string | null;
  model: string | null;
  summary: string | null;
  n_sources: number;
  n_cited: number;
  n_issues: number;
  created_at: string | null;
}

export interface Gap {
  start: string;
  end: string;
  hours: number;
}

export interface Health {
  status: 'ok' | 'degraded';
  components: Record<string, ComponentStatus>;
}

export interface IncidentDetail {
  id: number;
  export_incident_id: number;
  site_id: number;
  start: string;
  end: string;
  duration_hours: number;
  n_events: number;
  n_buildings: number;
  total_event_hours: number;
  max_score: number | null;
  site_share_affected: number | null;
  main_event_id: number | null;
  main_category: string | null;
  priority: 'faible' | 'moyenne' | 'haute';
  priority_points: number;
  events: EventSummary[];
}

export interface IncidentExplanations {
  incident_id: number;
  language: 'fr' | 'en';
  total_events: number;
  explained_events: number;
  items: ExplanationSummary[];
}

export interface IncidentSummary {
  id: number;
  export_incident_id: number;
  site_id: number;
  start: string;
  end: string;
  duration_hours: number;
  n_events: number;
  n_buildings: number;
  total_event_hours: number;
  max_score: number | null;
  site_share_affected: number | null;
  main_event_id: number | null;
  main_category: string | null;
  priority: 'faible' | 'moyenne' | 'haute';
  priority_points: number;
}

export interface Metric {
  value: number | null;
  numerator: number;
  denominator: number;
  definition: string;
}

export interface Overview {
  run: RunInfo;
  counts: Record<string, number>;
  metrics: Record<string, Metric>;
  events_by_priority: Record<string, number>;
  incidents_by_priority: Record<string, number>;
  events_by_shape: Record<string, number>;
  period_start: string | null;
  period_end: string | null;
  readings: Record<string, unknown> | null;
}

export interface PriorityCounts {
  faible: number;
  moyenne: number;
  haute: number;
}

export interface ReadingPoint {
  ts: string;
  meter_reading: number | null;
  mediane_ref: number | null;
  expected_reading: number | null;
  score: number | null;
  n_hours: number;
  expected_hours: number;
  partial: boolean;
}

export interface ReadingsResponse {
  building_id: number;
  resolution: 'hourly' | 'daily';
  points: ReadingPoint[];
  gaps: Gap[];
  coverage: Coverage;
}

export interface RulesResponse {
  run: RunInfo;
  rules: Record<string, unknown> | null;
}

export interface RunInfo {
  id: number;
  label: string;
  created_at: string;
  model: string | null;
  threshold: number | null;
  continue_threshold: number | null;
  max_gap_hours: number | null;
  evidence_schema_version: string | null;
}

export interface SimulationCreate {
  source_run_id: number;
  period_start: string;
  period_end: string;
  building_ids: number[];
  speed?: 1 | 5 | 10 | 60;
}

export interface SimulationEventOut {
  id: number;
  incident_id: number | null;
  building_id: number;
  site_id: number;
  period_start: string;
  period_end: string;
  peak_time: string;
  duration_hours: number;
  scored_hours: number;
  missing_hours: number;
  anomalous_hours: number;
  seed_hours: number;
  max_score: number;
  mean_score: number;
  ratio_min: number | null;
  ratio_mean: number | null;
  ratio_max: number | null;
  category: string;
  priority_points: number;
  priority: 'faible' | 'moyenne' | 'haute';
  is_partial: boolean;
}

export interface SimulationIncidentOut {
  id: number;
  site_id: number;
  period_start: string;
  period_end: string;
  duration_hours: number;
  n_events: number;
  n_buildings: number;
  total_event_hours: number;
  max_score: number | null;
  priority_points: number;
  priority: 'faible' | 'moyenne' | 'haute';
  is_partial: boolean;
}

export interface SimulationOut {
  id: number;
  source_run_id: number;
  period_start: string;
  period_end: string;
  building_ids: number[];
  speed: 1 | 5 | 10 | 60;
  state: 'idle' | 'running' | 'paused' | 'completed' | 'failed' | 'stopped';
  last_processed_ts: string | null;
  total_measurements: number;
  processed_measurements: number;
  scored_measurements: number;
  skipped_measurements: number;
  anomaly_count: number;
  incident_count: number;
  progress_percent: number;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  error_code: string | null;
  error_message: string | null;
}

export interface SimulationResults {
  simulation_run_id: number;
  state: 'idle' | 'running' | 'paused' | 'completed' | 'failed' | 'stopped';
  total_measurements: number;
  processed_measurements: number;
  scored_measurements: number;
  skipped_measurements: number;
  anomaly_count: number;
  incident_count: number;
  scores_count: number;
  events_count: number;
  incidents_count: number;
  progress_percent: number;
}

export interface SimulationSkipOut {
  simulation_run_id: number;
  building_id: number;
  ts: string;
  invalid_features: string[];
}

export interface SimulationSpeedUpdate {
  speed: 1 | 5 | 10 | 60;
}

export interface Timeline {
  bucket: 'day' | 'week' | 'month';
  definition: string;
  window_start: string | null;
  window_end: string | null;
  total_events: number;
  buckets: TimelineBucket[];
}

export interface TimelineBucket {
  bucket_start: string;
  bucket_end: string;
  hours_in_bucket: number;
  hours_in_window: number;
  partial: boolean;
  measured_hours: number;
  events_total: number;
  events_by_priority: PriorityCounts;
  events_per_1000_measured_hours: number | null;
}

export interface UseBreakdown {
  primary_use: string | null;
  label: string;
  buildings: number;
  buildings_with_events: number;
  events: number;
  events_by_priority: PriorityCounts;
  share_of_events: number | null;
  events_per_building: number | null;
  measured_hours: number;
  events_per_1000_measured_hours: number | null;
  mean_hourly_reading: number | null;
}

/** Champs de chaque interface (pour le test de contrat contre l'API reelle). */
export const MODEL_KEYS: Record<string, readonly string[]> = {
  BuildingDetail: ["building_id", "site_id", "primary_use", "square_feet", "year_built", "floor_count", "n_events", "n_high", "max_priority", "events_by_priority", "readings_first", "readings_last", "readings_count", "expected_hours", "coverage_ratio"],
  BuildingSummary: ["building_id", "site_id", "primary_use", "square_feet", "year_built", "floor_count", "n_events", "n_high", "max_priority"],
  ByUse: ["definition", "total_events", "total_buildings", "items"],
  ComponentStatus: ["status", "detail"],
  Coverage: ["window_start", "window_end", "measured_hours", "expected_hours", "ratio"],
  ErrorDetail: ["field", "message", "type"],
  ErrorResponse: ["code", "message", "details"],
  EventDetail: ["id", "export_event_id", "incident_id", "building_id", "site_id", "primary_use", "start", "end", "duration_hours", "max_score", "priority", "priority_points", "category", "cat_forme", "cat_duree", "cat_portee", "cat_moment", "has_explanation", "peak_time", "scored_hours", "missing_hours", "anomalous_hours", "seed_hours", "mean_score", "ratio_min", "ratio_mean", "ratio_max", "peak_meter_reading", "peak_mediane_ref", "peak_expected_reading", "reading_range", "flat_reading", "site_buildings_affected", "site_share_affected", "priority_reasons", "points_shape", "points_duration", "points_scope", "points_score", "points_constant", "incident", "evidence"],
  EventSummary: ["id", "export_event_id", "incident_id", "building_id", "site_id", "primary_use", "start", "end", "duration_hours", "max_score", "priority", "priority_points", "category", "cat_forme", "cat_duree", "cat_portee", "cat_moment", "has_explanation"],
  EventWindow: ["event", "peak_time", "window_start", "window_end", "points", "gaps", "coverage"],
  ExplanationCheck: ["action", "reason"],
  ExplanationContent: ["summary", "observations", "cannot_conclude", "checks", "reliability_note"],
  ExplanationFacts: ["priority", "priority_points", "max_score"],
  ExplanationIssue: ["code", "detail"],
  ExplanationOut: ["id", "event_id", "language", "status", "prompt_version", "model", "content", "issues", "sources", "retrieval_query", "retrieval_note", "error_message", "input_tokens", "output_tokens", "total_tokens", "latency_seconds", "created_at", "facts"],
  ExplanationSourceOut: ["label", "rank", "doc_id", "title", "url", "page", "score", "excerpt", "cited"],
  ExplanationSummary: ["explanation_id", "event_id", "incident_id", "building_id", "priority", "priority_points", "language", "status", "prompt_version", "model", "summary", "n_sources", "n_cited", "n_issues", "created_at"],
  Gap: ["start", "end", "hours"],
  Health: ["status", "components"],
  IncidentDetail: ["id", "export_incident_id", "site_id", "start", "end", "duration_hours", "n_events", "n_buildings", "total_event_hours", "max_score", "site_share_affected", "main_event_id", "main_category", "priority", "priority_points", "events"],
  IncidentExplanations: ["incident_id", "language", "total_events", "explained_events", "items"],
  IncidentSummary: ["id", "export_incident_id", "site_id", "start", "end", "duration_hours", "n_events", "n_buildings", "total_event_hours", "max_score", "site_share_affected", "main_event_id", "main_category", "priority", "priority_points"],
  Metric: ["value", "numerator", "denominator", "definition"],
  Overview: ["run", "counts", "metrics", "events_by_priority", "incidents_by_priority", "events_by_shape", "period_start", "period_end", "readings"],
  PriorityCounts: ["faible", "moyenne", "haute"],
  ReadingPoint: ["ts", "meter_reading", "mediane_ref", "expected_reading", "score", "n_hours", "expected_hours", "partial"],
  ReadingsResponse: ["building_id", "resolution", "points", "gaps", "coverage"],
  RulesResponse: ["run", "rules"],
  RunInfo: ["id", "label", "created_at", "model", "threshold", "continue_threshold", "max_gap_hours", "evidence_schema_version"],
  SimulationCreate: ["source_run_id", "period_start", "period_end", "building_ids", "speed"],
  SimulationEventOut: ["id", "incident_id", "building_id", "site_id", "period_start", "period_end", "peak_time", "duration_hours", "scored_hours", "missing_hours", "anomalous_hours", "seed_hours", "max_score", "mean_score", "ratio_min", "ratio_mean", "ratio_max", "category", "priority_points", "priority", "is_partial"],
  SimulationIncidentOut: ["id", "site_id", "period_start", "period_end", "duration_hours", "n_events", "n_buildings", "total_event_hours", "max_score", "priority_points", "priority", "is_partial"],
  SimulationOut: ["id", "source_run_id", "period_start", "period_end", "building_ids", "speed", "state", "last_processed_ts", "total_measurements", "processed_measurements", "scored_measurements", "skipped_measurements", "anomaly_count", "incident_count", "progress_percent", "created_at", "started_at", "finished_at", "error_code", "error_message"],
  SimulationResults: ["simulation_run_id", "state", "total_measurements", "processed_measurements", "scored_measurements", "skipped_measurements", "anomaly_count", "incident_count", "scores_count", "events_count", "incidents_count", "progress_percent"],
  SimulationSkipOut: ["simulation_run_id", "building_id", "ts", "invalid_features"],
  SimulationSpeedUpdate: ["speed"],
  Timeline: ["bucket", "definition", "window_start", "window_end", "total_events", "buckets"],
  TimelineBucket: ["bucket_start", "bucket_end", "hours_in_bucket", "hours_in_window", "partial", "measured_hours", "events_total", "events_by_priority", "events_per_1000_measured_hours"],
  UseBreakdown: ["primary_use", "label", "buildings", "buildings_with_events", "events", "events_by_priority", "share_of_events", "events_per_building", "measured_hours", "events_per_1000_measured_hours", "mean_hourly_reading"],
};
