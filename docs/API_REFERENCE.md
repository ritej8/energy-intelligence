# EnergyGuard API reference

Generated from the application (`python scripts/api_reference.py`). Interactive version: `/docs`.

- Every error has the same body: `{"code": str, "message": str, "details": [{"field", "message", "type"}] | null}`.
- Timestamps are local site time, **without a time zone**; a value sent with `Z` or an offset is refused (422).
- Phase 3 data endpoints read the **active pipeline run** and answer 503 `no_active_run` when none exists.
- Replay endpoints select `source_run_id` explicitly and store outputs separately from historical tables.
- Start/resume return 503 `replay_engine_unavailable` unless the worker holds its PostgreSQL advisory lock.
- Pause/stop persist state transitions; an interrupted batch is discarded and resumes from the last committed timestamp.
- Skipped measurements and invalid feature names are available from `GET /api/v1/simulations/{simulation_id}/skips`.
- On completion, replay scores are grouped into events with the model threshold and source-run event gap; source-run category/priority rules are applied and overlapping events are grouped into site incidents.
- Events or incidents touching a replay-period boundary are marked partial.
- Simulation event categories are exposed on events; the current simulation incident schema has no category field.

## GET `/api/v1/buildings`

List Buildings

| parameter | in | type | default | constraints |
|---|---|---|---|---|
| `page` | query | integer | 1 | >= 1 |
| `page_size` | query | integer | 50 | >= 1, <= 200 |
| `site_id` | query | integer or null | - |  |
| `primary_use` | query | string or null | - |  |
| `q` | query | string or null | - |  |
| `has_events` | query | boolean or null | - |  |
| `sort_by` | query | "building_id" / "n_events" / "n_high" | n_events |  |
| `order` | query | "asc" / "desc" | desc |  |

**200** → `Page_BuildingSummary_`

- `items`: BuildingSummary[]
- `total`: integer
- `page`: integer
- `page_size`: integer

Errors: 404, 409, 422, 503

## GET `/api/v1/buildings/{building_id}`

Building, its events by priority and the coverage of its series (measured / expected hours).

| parameter | in | type | default | constraints |
|---|---|---|---|---|
| `building_id` | path | integer | required |  |

**200** → `BuildingDetail`

- `building_id`: integer
- `site_id`: integer or null
- `primary_use`: string or null
- `square_feet`: integer or null
- `year_built`: integer or null
- `floor_count`: integer or null
- `n_events`: integer
- `n_high`: integer
- `max_priority`: "faible" / "moyenne" / "haute" or null
- `events_by_priority`: dict[str, integer]
- `readings_first`: datetime (local time, no time zone) or null
- `readings_last`: datetime (local time, no time zone) or null
- `readings_count`: integer
- `expected_hours`: integer
- `coverage_ratio`: number or null

Errors: 404, 409, 422, 503

## GET `/api/v1/buildings/{building_id}/events`

List Building Events

| parameter | in | type | default | constraints |
|---|---|---|---|---|
| `building_id` | path | integer | required |  |
| `page` | query | integer | 1 | >= 1 |
| `page_size` | query | integer | 50 | >= 1, <= 200 |
| `priority` | query | "faible" / "moyenne" / "haute"[] or null | - |  |
| `sort_by` | query | "priority" / "start" / "max_score" / "duration_hours" | start |  |
| `order` | query | "asc" / "desc" | desc |  |

**200** → `Page_EventSummary_`

- `items`: EventSummary[]
- `total`: integer
- `page`: integer
- `page_size`: integer

Errors: 404, 409, 422, 503

## GET `/api/v1/buildings/{building_id}/readings`

Time series of the building: measured hours only (a missing hour has no point), plus `gaps` and `coverage`.
Times are local site time, without a time zone.

| parameter | in | type | default | constraints |
|---|---|---|---|---|
| `building_id` | path | integer | required |  |
| `start` | query | datetime (local time, no time zone) or null | - |  |
| `end` | query | datetime (local time, no time zone) or null | - |  |
| `resolution` | query | "hourly" / "daily" | hourly |  |

**200** → `ReadingsResponse`

- `building_id`: integer
- `resolution`: "hourly" / "daily"
- `points`: ReadingPoint[]
- `gaps`: Gap[]
- `coverage`: Coverage

Errors: 404, 409, 422, 503

## GET `/api/v1/events`

Events of the active export: filters, sorting and pagination. `total` counts every match, not only the page.

| parameter | in | type | default | constraints |
|---|---|---|---|---|
| `start_from` | query | datetime (local time, no time zone) or null | - |  |
| `start_to` | query | datetime (local time, no time zone) or null | - |  |
| `page` | query | integer | 1 | >= 1 |
| `page_size` | query | integer | 50 | >= 1, <= 200 |
| `priority` | query | "faible" / "moyenne" / "haute"[] or null | - |  |
| `building_id` | query | integer or null | - |  |
| `site_id` | query | integer or null | - |  |
| `incident_id` | query | integer or null | - |  |
| `primary_use` | query | string or null | - |  |
| `cat_forme` | query | "arrêt complet" / "chute profonde" / "baisse partielle" / "pic" / "écart modéré" / "indéterminée" or null | - |  |
| `cat_duree` | query | "ponctuelle" / "courte" / "soutenue" or null | - |  |
| `cat_portee` | query | "majorité du site" / "plusieurs bâtiments" / "propre au bâtiment" or null | - |  |
| `cat_moment` | query | "sur plusieurs jours" / "week-end" / "nuit" / "journée de semaine" or null | - |  |
| `flat_reading` | query | boolean or null | - |  |
| `has_explanation` | query | boolean or null | - |  |
| `min_score` | query | number or null | - |  |
| `sort_by` | query | "priority" / "start" / "max_score" / "duration_hours" | priority |  |
| `order` | query | "asc" / "desc" | desc |  |

**200** → `Page_EventSummary_`

- `items`: EventSummary[]
- `total`: integer
- `page`: integer
- `page_size`: integer

Errors: 404, 409, 422, 503

## GET `/api/v1/events/{event_id}`

Event, its Phase 3 evidence record (whole) and its incident. Score and priority come from Phase 3 only.

| parameter | in | type | default | constraints |
|---|---|---|---|---|
| `event_id` | path | integer | required |  |

**200** → `EventDetail`

- `id`: integer
- `export_event_id`: integer
- `incident_id`: integer
- `building_id`: integer
- `site_id`: integer
- `primary_use`: string or null
- `start`: datetime (local time, no time zone)
- `end`: datetime (local time, no time zone)
- `duration_hours`: number
- `max_score`: number
- `priority`: "faible" / "moyenne" / "haute"
- `priority_points`: integer
- `category`: string
- `cat_forme`: string
- `cat_duree`: string
- `cat_portee`: string
- `cat_moment`: string
- `has_explanation`: boolean
- `peak_time`: datetime (local time, no time zone)
- `scored_hours`: integer
- `missing_hours`: number
- `anomalous_hours`: integer
- `seed_hours`: integer
- `mean_score`: number
- `ratio_min`: number or null
- `ratio_mean`: number or null
- `ratio_max`: number or null
- `peak_meter_reading`: number
- `peak_mediane_ref`: number
- `peak_expected_reading`: number or null
- `reading_range`: number
- `flat_reading`: boolean
- `site_buildings_affected`: integer
- `site_share_affected`: number
- `priority_reasons`: string
- `points_shape`: integer
- `points_duration`: integer
- `points_scope`: integer
- `points_score`: integer
- `points_constant`: integer
- `incident`: IncidentSummary
- `evidence`: object or null

Errors: 404, 409, 422, 503

## GET `/api/v1/events/{event_id}/explanation`

The stored explanation, or status `not_generated`. Never calls the LLM.

| parameter | in | type | default | constraints |
|---|---|---|---|---|
| `event_id` | path | integer | required |  |
| `language` | query | "fr" / "en" | fr |  |

**200** → `ExplanationOut`

- `id`: integer or null (optional)
- `event_id`: integer
- `language`: "fr" / "en"
- `status`: "not_generated" / "ok" / "ok_with_issues" / "provider_error" / "validation_error"
- `prompt_version`: string or null (optional)
- `model`: string or null (optional)
- `content`: ExplanationContent or null (optional)
- `issues`: ExplanationIssue[] (optional)
- `sources`: ExplanationSourceOut[] (optional)
- `retrieval_query`: string or null (optional)
- `retrieval_note`: string or null (optional)
- `error_message`: string or null (optional)
- `input_tokens`: integer or null (optional)
- `output_tokens`: integer or null (optional)
- `total_tokens`: integer or null (optional)
- `latency_seconds`: number or null (optional)
- `created_at`: datetime (local time, no time zone) or null (optional)
- `facts`: ExplanationFacts

Errors: 404, 409, 422, 503

## POST `/api/v1/events/{event_id}/explanation`

Generate the explanation (can take up to a minute). Returns 200 with `status`: a provider failure is a
status (`provider_error`, `validation_error`), not an HTTP error. 503 only if no LLM is configured.

| parameter | in | type | default | constraints |
|---|---|---|---|---|
| `event_id` | path | integer | required |  |
| `language` | query | "fr" / "en" | fr |  |
| `force` | query | boolean | False |  |

**200** → `ExplanationOut`

- `id`: integer or null (optional)
- `event_id`: integer
- `language`: "fr" / "en"
- `status`: "not_generated" / "ok" / "ok_with_issues" / "provider_error" / "validation_error"
- `prompt_version`: string or null (optional)
- `model`: string or null (optional)
- `content`: ExplanationContent or null (optional)
- `issues`: ExplanationIssue[] (optional)
- `sources`: ExplanationSourceOut[] (optional)
- `retrieval_query`: string or null (optional)
- `retrieval_note`: string or null (optional)
- `error_message`: string or null (optional)
- `input_tokens`: integer or null (optional)
- `output_tokens`: integer or null (optional)
- `total_tokens`: integer or null (optional)
- `latency_seconds`: number or null (optional)
- `created_at`: datetime (local time, no time zone) or null (optional)
- `facts`: ExplanationFacts

Errors: 404, 409, 422, 503

## GET `/api/v1/events/{event_id}/window`

Measured hours before, during and after the event, with the gaps and the coverage of the window.

| parameter | in | type | default | constraints |
|---|---|---|---|---|
| `event_id` | path | integer | required |  |
| `before_hours` | query | integer | 72 | >= 0, <= 720 |
| `after_hours` | query | integer | 72 | >= 0, <= 720 |
| `resolution` | query | "hourly" / "daily" | hourly |  |

**200** → `EventWindow`

- `event`: EventSummary
- `peak_time`: datetime (local time, no time zone)
- `window_start`: datetime (local time, no time zone)
- `window_end`: datetime (local time, no time zone)
- `points`: ReadingPoint[]
- `gaps`: Gap[]
- `coverage`: Coverage

Errors: 404, 409, 422, 503

## GET `/api/v1/explanations`

Stored explanations (paginated, filterable by event, incident, building, priority, status, language).
Read-only: it works even when the LLM and the RAG are down. Events without an explanation are not listed here.

| parameter | in | type | default | constraints |
|---|---|---|---|---|
| `page` | query | integer | 1 | >= 1 |
| `page_size` | query | integer | 50 | >= 1, <= 200 |
| `event_id` | query | integer or null | - |  |
| `incident_id` | query | integer or null | - |  |
| `building_id` | query | integer or null | - |  |
| `priority` | query | "faible" / "moyenne" / "haute"[] or null | - |  |
| `status` | query | "ok" / "ok_with_issues" / "provider_error" / "validation_error"[] or null | - |  |
| `language` | query | "fr" / "en" or null | - |  |
| `sort_by` | query | "created_at" / "priority" | created_at |  |
| `order` | query | "asc" / "desc" | desc |  |

**200** → `Page_ExplanationSummary_`

- `items`: ExplanationSummary[]
- `total`: integer
- `page`: integer
- `page_size`: integer

Errors: 404, 409, 422, 503

## GET `/api/v1/explanations/{explanation_id}`

One stored explanation with its content, issues and sources (`cited` tells which passages the text cites).

| parameter | in | type | default | constraints |
|---|---|---|---|---|
| `explanation_id` | path | integer | required |  |

**200** → `ExplanationOut`

- `id`: integer or null (optional)
- `event_id`: integer
- `language`: "fr" / "en"
- `status`: "not_generated" / "ok" / "ok_with_issues" / "provider_error" / "validation_error"
- `prompt_version`: string or null (optional)
- `model`: string or null (optional)
- `content`: ExplanationContent or null (optional)
- `issues`: ExplanationIssue[] (optional)
- `sources`: ExplanationSourceOut[] (optional)
- `retrieval_query`: string or null (optional)
- `retrieval_note`: string or null (optional)
- `error_message`: string or null (optional)
- `input_tokens`: integer or null (optional)
- `output_tokens`: integer or null (optional)
- `total_tokens`: integer or null (optional)
- `latency_seconds`: number or null (optional)
- `created_at`: datetime (local time, no time zone) or null (optional)
- `facts`: ExplanationFacts

Errors: 404, 409, 422, 503

## GET `/api/v1/health`

The database is required; the LLM and the RAG are optional and never make the API fail.
The LLM is not called here (no cost, no quota): only its configuration is checked.

**200** → `Health`

- `status`: "ok" / "degraded"
- `components`: dict[str, ComponentStatus]

## GET `/api/v1/incidents`

Incidents (events of one site that overlap in time): one alert for a power cut touching several buildings.

| parameter | in | type | default | constraints |
|---|---|---|---|---|
| `start_from` | query | datetime (local time, no time zone) or null | - |  |
| `start_to` | query | datetime (local time, no time zone) or null | - |  |
| `page` | query | integer | 1 | >= 1 |
| `page_size` | query | integer | 50 | >= 1, <= 200 |
| `priority` | query | "faible" / "moyenne" / "haute"[] or null | - |  |
| `site_id` | query | integer or null | - |  |
| `min_buildings` | query | integer or null | - |  |
| `sort_by` | query | "priority" / "start" / "n_buildings" / "duration_hours" | priority |  |
| `order` | query | "asc" / "desc" | desc |  |

**200** → `Page_IncidentSummary_`

- `items`: IncidentSummary[]
- `total`: integer
- `page`: integer
- `page_size`: integer

Errors: 404, 409, 422, 503

## GET `/api/v1/incidents/{incident_id}`

Get Incident

| parameter | in | type | default | constraints |
|---|---|---|---|---|
| `incident_id` | path | integer | required |  |

**200** → `IncidentDetail`

- `id`: integer
- `export_incident_id`: integer
- `site_id`: integer
- `start`: datetime (local time, no time zone)
- `end`: datetime (local time, no time zone)
- `duration_hours`: number
- `n_events`: integer
- `n_buildings`: integer
- `total_event_hours`: number
- `max_score`: number or null
- `site_share_affected`: number or null
- `main_event_id`: integer or null
- `main_category`: string or null
- `priority`: "faible" / "moyenne" / "haute"
- `priority_points`: integer
- `events`: EventSummary[]

Errors: 404, 409, 422, 503

## GET `/api/v1/incidents/{incident_id}/explanations`

Every event of the incident with its explanation status; events without one have status `not_generated`.

| parameter | in | type | default | constraints |
|---|---|---|---|---|
| `incident_id` | path | integer | required |  |
| `language` | query | "fr" / "en" | fr |  |

**200** → `IncidentExplanations`

- `incident_id`: integer
- `language`: "fr" / "en"
- `total_events`: integer
- `explained_events`: integer
- `items`: ExplanationSummary[]

Errors: 404, 409, 422, 503

## GET `/api/v1/overview`

Counts and ratios of the active export; each ratio gives its numerator, denominator and definition.

**200** → `Overview`

- `run`: RunInfo
- `counts`: dict[str, integer]
- `metrics`: dict[str, Metric]
- `events_by_priority`: dict[str, integer]
- `incidents_by_priority`: dict[str, integer]
- `events_by_shape`: dict[str, integer]
- `period_start`: datetime (local time, no time zone) or null
- `period_end`: datetime (local time, no time zone) or null
- `readings`: object or null

Errors: 404, 409, 422, 503

## GET `/api/v1/overview/by-use`

Events, buildings and measured hours per building usage. See `definition` in the response.

| parameter | in | type | default | constraints |
|---|---|---|---|---|
| `site_id` | query | integer or null | - |  |

**200** → `ByUse`

- `definition`: string
- `total_events`: integer
- `total_buildings`: integer
- `items`: UseBreakdown[]

Errors: 404, 409, 422, 503

## GET `/api/v1/overview/timeline`

Events per day, week (Monday to Monday) or month, with the hours measured in each bucket so that partial
buckets can be compared fairly. See `definition` in the response.

| parameter | in | type | default | constraints |
|---|---|---|---|---|
| `start_from` | query | datetime (local time, no time zone) or null | - |  |
| `start_to` | query | datetime (local time, no time zone) or null | - |  |
| `bucket` | query | "day" / "week" / "month" | week |  |
| `building_id` | query | integer or null | - |  |
| `site_id` | query | integer or null | - |  |
| `primary_use` | query | string or null | - |  |

**200** → `Timeline`

- `bucket`: "day" / "week" / "month"
- `definition`: string
- `window_start`: datetime (local time, no time zone) or null
- `window_end`: datetime (local time, no time zone) or null
- `total_events`: integer
- `buckets`: TimelineBucket[]

Errors: 404, 409, 422, 503

## GET `/api/v1/rules`

Detector settings and the priority / category rules of the active export.

**200** → `RulesResponse`

- `run`: RunInfo
- `rules`: object or null

Errors: 404, 409, 422, 503

## POST `/api/v1/simulations`

Create an isolated replay configuration; period bounds must align to whole hours.

**Request body** → `SimulationCreate`

- `source_run_id`: integer
- `period_start`: datetime (local time, no time zone)
- `period_end`: datetime (local time, no time zone)
- `building_ids`: integer[]
- `speed`: 1 / 5 / 10 / 60 (optional)

**201** → `SimulationOut`

- `id`: integer
- `source_run_id`: integer
- `period_start`: datetime (local time, no time zone)
- `period_end`: datetime (local time, no time zone)
- `building_ids`: integer[]
- `speed`: 1 / 5 / 10 / 60
- `state`: "idle" / "running" / "paused" / "completed" / "failed" / "stopped"
- `last_processed_ts`: datetime (local time, no time zone) or null
- `total_measurements`: integer
- `processed_measurements`: integer
- `scored_measurements`: integer
- `skipped_measurements`: integer
- `anomaly_count`: integer
- `incident_count`: integer
- `progress_percent`: number
- `created_at`: datetime (local time, no time zone)
- `started_at`: datetime (local time, no time zone) or null
- `finished_at`: datetime (local time, no time zone) or null
- `error_code`: string or null
- `error_message`: string or null

Errors: 404, 409, 422, 503

## GET `/api/v1/simulations`

List replay runs, newest first.

| parameter | in | type | default | constraints |
|---|---|---|---|---|
| `page` | query | integer | 1 | >= 1 |
| `page_size` | query | integer | 50 | >= 1, <= 200 |

**200** → `Page_SimulationOut_`

- `items`: SimulationOut[]
- `total`: integer
- `page`: integer
- `page_size`: integer

Errors: 404, 409, 422, 503

## GET `/api/v1/simulations/{simulation_id}`

Current configuration, state and progress for one replay.

| parameter | in | type | default | constraints |
|---|---|---|---|---|
| `simulation_id` | path | integer | required | >= 1 |

**200** → `SimulationOut`

- `id`: integer
- `source_run_id`: integer
- `period_start`: datetime (local time, no time zone)
- `period_end`: datetime (local time, no time zone)
- `building_ids`: integer[]
- `speed`: 1 / 5 / 10 / 60
- `state`: "idle" / "running" / "paused" / "completed" / "failed" / "stopped"
- `last_processed_ts`: datetime (local time, no time zone) or null
- `total_measurements`: integer
- `processed_measurements`: integer
- `scored_measurements`: integer
- `skipped_measurements`: integer
- `anomaly_count`: integer
- `incident_count`: integer
- `progress_percent`: number
- `created_at`: datetime (local time, no time zone)
- `started_at`: datetime (local time, no time zone) or null
- `finished_at`: datetime (local time, no time zone) or null
- `error_code`: string or null
- `error_message`: string or null

Errors: 404, 409, 422, 503

## GET `/api/v1/simulations/{simulation_id}/events`

List persisted simulated events with filters, sorting and pagination.

| parameter | in | type | default | constraints |
|---|---|---|---|---|
| `simulation_id` | path | integer | required | >= 1 |
| `start_from` | query | datetime (local time, no time zone) or null | - |  |
| `start_to` | query | datetime (local time, no time zone) or null | - |  |
| `page` | query | integer | 1 | >= 1 |
| `page_size` | query | integer | 50 | >= 1, <= 200 |
| `priority` | query | "faible" / "moyenne" / "haute"[] or null | - |  |
| `building_id` | query | integer or null | - |  |
| `site_id` | query | integer or null | - |  |
| `incident_id` | query | integer or null | - |  |
| `category` | query | string or null | - |  |
| `min_score` | query | number or null | - |  |
| `is_partial` | query | boolean or null | - |  |
| `sort_by` | query | "priority" / "start" / "max_score" / "duration_hours" | start |  |
| `order` | query | "asc" / "desc" | asc |  |

**200** → `Page_SimulationEventOut_`

- `items`: SimulationEventOut[]
- `total`: integer
- `page`: integer
- `page_size`: integer

Errors: 404, 409, 422, 503

## GET `/api/v1/simulations/{simulation_id}/incidents`

List persisted site incidents for one replay with filters, sorting and pagination.

| parameter | in | type | default | constraints |
|---|---|---|---|---|
| `simulation_id` | path | integer | required | >= 1 |
| `start_from` | query | datetime (local time, no time zone) or null | - |  |
| `start_to` | query | datetime (local time, no time zone) or null | - |  |
| `page` | query | integer | 1 | >= 1 |
| `page_size` | query | integer | 50 | >= 1, <= 200 |
| `priority` | query | "faible" / "moyenne" / "haute"[] or null | - |  |
| `site_id` | query | integer or null | - |  |
| `min_buildings` | query | integer or null | - |  |
| `min_score` | query | number or null | - |  |
| `is_partial` | query | boolean or null | - |  |
| `sort_by` | query | "priority" / "start" / "n_buildings" / "duration_hours" | priority |  |
| `order` | query | "asc" / "desc" | desc |  |

**200** → `Page_SimulationIncidentOut_`

- `items`: SimulationIncidentOut[]
- `total`: integer
- `page`: integer
- `page_size`: integer

Errors: 404, 409, 422, 503

## POST `/api/v1/simulations/{simulation_id}/pause`

Pause a running replay at the next committed batch boundary.

| parameter | in | type | default | constraints |
|---|---|---|---|---|
| `simulation_id` | path | integer | required | >= 1 |

**200** → `SimulationOut`

- `id`: integer
- `source_run_id`: integer
- `period_start`: datetime (local time, no time zone)
- `period_end`: datetime (local time, no time zone)
- `building_ids`: integer[]
- `speed`: 1 / 5 / 10 / 60
- `state`: "idle" / "running" / "paused" / "completed" / "failed" / "stopped"
- `last_processed_ts`: datetime (local time, no time zone) or null
- `total_measurements`: integer
- `processed_measurements`: integer
- `scored_measurements`: integer
- `skipped_measurements`: integer
- `anomaly_count`: integer
- `incident_count`: integer
- `progress_percent`: number
- `created_at`: datetime (local time, no time zone)
- `started_at`: datetime (local time, no time zone) or null
- `finished_at`: datetime (local time, no time zone) or null
- `error_code`: string or null
- `error_message`: string or null

Errors: 404, 409, 422, 503

## GET `/api/v1/simulations/{simulation_id}/results`

Read counters and persisted result counts without invoking inference.

| parameter | in | type | default | constraints |
|---|---|---|---|---|
| `simulation_id` | path | integer | required | >= 1 |

**200** → `SimulationResults`

- `simulation_run_id`: integer
- `state`: "idle" / "running" / "paused" / "completed" / "failed" / "stopped"
- `total_measurements`: integer
- `processed_measurements`: integer
- `scored_measurements`: integer
- `skipped_measurements`: integer
- `anomaly_count`: integer
- `incident_count`: integer
- `scores_count`: integer
- `events_count`: integer
- `incidents_count`: integer
- `progress_percent`: number

Errors: 404, 409, 422, 503

## POST `/api/v1/simulations/{simulation_id}/resume`

Resume a paused replay only when the replay worker is running.

| parameter | in | type | default | constraints |
|---|---|---|---|---|
| `simulation_id` | path | integer | required | >= 1 |

**200** → `SimulationOut`

- `id`: integer
- `source_run_id`: integer
- `period_start`: datetime (local time, no time zone)
- `period_end`: datetime (local time, no time zone)
- `building_ids`: integer[]
- `speed`: 1 / 5 / 10 / 60
- `state`: "idle" / "running" / "paused" / "completed" / "failed" / "stopped"
- `last_processed_ts`: datetime (local time, no time zone) or null
- `total_measurements`: integer
- `processed_measurements`: integer
- `scored_measurements`: integer
- `skipped_measurements`: integer
- `anomaly_count`: integer
- `incident_count`: integer
- `progress_percent`: number
- `created_at`: datetime (local time, no time zone)
- `started_at`: datetime (local time, no time zone) or null
- `finished_at`: datetime (local time, no time zone) or null
- `error_code`: string or null
- `error_message`: string or null

Errors: 404, 409, 422, 503

## GET `/api/v1/simulations/{simulation_id}/skips`

List measured hours skipped because one or more inference features were invalid.

| parameter | in | type | default | constraints |
|---|---|---|---|---|
| `simulation_id` | path | integer | required | >= 1 |
| `page` | query | integer | 1 | >= 1 |
| `page_size` | query | integer | 50 | >= 1, <= 200 |

**200** → `Page_SimulationSkipOut_`

- `items`: SimulationSkipOut[]
- `total`: integer
- `page`: integer
- `page_size`: integer

Errors: 404, 409, 422, 503

## POST `/api/v1/simulations/{simulation_id}/speed`

Set replay speed while the run is idle or paused.

| parameter | in | type | default | constraints |
|---|---|---|---|---|
| `simulation_id` | path | integer | required | >= 1 |

**Request body** → `SimulationSpeedUpdate`

- `speed`: 1 / 5 / 10 / 60

**200** → `SimulationOut`

- `id`: integer
- `source_run_id`: integer
- `period_start`: datetime (local time, no time zone)
- `period_end`: datetime (local time, no time zone)
- `building_ids`: integer[]
- `speed`: 1 / 5 / 10 / 60
- `state`: "idle" / "running" / "paused" / "completed" / "failed" / "stopped"
- `last_processed_ts`: datetime (local time, no time zone) or null
- `total_measurements`: integer
- `processed_measurements`: integer
- `scored_measurements`: integer
- `skipped_measurements`: integer
- `anomaly_count`: integer
- `incident_count`: integer
- `progress_percent`: number
- `created_at`: datetime (local time, no time zone)
- `started_at`: datetime (local time, no time zone) or null
- `finished_at`: datetime (local time, no time zone) or null
- `error_code`: string or null
- `error_message`: string or null

Errors: 404, 409, 422, 503

## POST `/api/v1/simulations/{simulation_id}/start`

Start a replay only when the replay worker is running.

| parameter | in | type | default | constraints |
|---|---|---|---|---|
| `simulation_id` | path | integer | required | >= 1 |

**200** → `SimulationOut`

- `id`: integer
- `source_run_id`: integer
- `period_start`: datetime (local time, no time zone)
- `period_end`: datetime (local time, no time zone)
- `building_ids`: integer[]
- `speed`: 1 / 5 / 10 / 60
- `state`: "idle" / "running" / "paused" / "completed" / "failed" / "stopped"
- `last_processed_ts`: datetime (local time, no time zone) or null
- `total_measurements`: integer
- `processed_measurements`: integer
- `scored_measurements`: integer
- `skipped_measurements`: integer
- `anomaly_count`: integer
- `incident_count`: integer
- `progress_percent`: number
- `created_at`: datetime (local time, no time zone)
- `started_at`: datetime (local time, no time zone) or null
- `finished_at`: datetime (local time, no time zone) or null
- `error_code`: string or null
- `error_message`: string or null

Errors: 404, 409, 422, 503

## POST `/api/v1/simulations/{simulation_id}/stop`

Stop a replay; an active worker discards its uncommitted batch.

| parameter | in | type | default | constraints |
|---|---|---|---|---|
| `simulation_id` | path | integer | required | >= 1 |

**200** → `SimulationOut`

- `id`: integer
- `source_run_id`: integer
- `period_start`: datetime (local time, no time zone)
- `period_end`: datetime (local time, no time zone)
- `building_ids`: integer[]
- `speed`: 1 / 5 / 10 / 60
- `state`: "idle" / "running" / "paused" / "completed" / "failed" / "stopped"
- `last_processed_ts`: datetime (local time, no time zone) or null
- `total_measurements`: integer
- `processed_measurements`: integer
- `scored_measurements`: integer
- `skipped_measurements`: integer
- `anomaly_count`: integer
- `incident_count`: integer
- `progress_percent`: number
- `created_at`: datetime (local time, no time zone)
- `started_at`: datetime (local time, no time zone) or null
- `finished_at`: datetime (local time, no time zone) or null
- `error_code`: string or null
- `error_message`: string or null

Errors: 404, 409, 422, 503
