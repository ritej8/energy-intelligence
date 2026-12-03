import { MODEL_KEYS } from '../core/models/api.models';

/**
 * TEST DE CONTRAT : compare les réponses RÉELLES de l'API aux interfaces TypeScript.
 * Il n'est exécuté que si la variable API_URL est définie (sinon il est ignoré) :
 *   API_URL=http://localhost:8000/api/v1 npx ng test --watch=false
 * Un champ absent de la réponse, ou un champ de la réponse absent de l'interface, fait échouer le test : l'interface
 * et le backend ne peuvent pas diverger sans que ce soit détecté.
 */
declare const process: { env: Record<string, string | undefined> };
const API = process.env['API_URL'];
const live = API ? describe : describe.skip;

type Json = Record<string, unknown>;

async function get(path: string): Promise<{ status: number; body: Json }> {
  const response = await fetch(`${API}${path}`);
  return { status: response.status, body: (await response.json()) as Json };
}

function keysMatch(model: string, value: unknown, where: string): void {
  expect(typeof value, `${where} doit être un objet`).toBe('object');
  expect(Object.keys(value as Json).sort(), `${where} (interface ${model})`).toEqual([...MODEL_KEYS[model]].sort());
}

function pageOf(model: string, body: Json, where: string): void {
  expect(Object.keys(body).sort(), `${where} (page)`).toEqual(['items', 'page', 'page_size', 'total']);
  const items = body['items'] as Json[];
  expect(items.length, `${where} : la page ne doit pas être vide pour ce test`).toBeGreaterThan(0);
  keysMatch(model, items[0], `${where}.items[0]`);
}

live('Contrat API <-> interfaces TypeScript (API réelle)', () => {
  let eventId: number;
  let incidentId: number;
  let buildingId: number;
  let explanationId: number;
  let explainedEventId: number;

  beforeAll(async () => {
    eventId = ((await get('/events?page_size=1&priority=haute')).body['items'] as Json[])[0]['id'] as number;
    incidentId = ((await get('/incidents?page_size=1')).body['items'] as Json[])[0]['id'] as number;
    buildingId = ((await get('/buildings?page_size=1&sort_by=n_events&order=desc')).body['items'] as Json[])[0]['building_id'] as number;
    const explanation = ((await get('/explanations?status=ok&page_size=1')).body['items'] as Json[])[0];
    explanationId = explanation['explanation_id'] as number;
    explainedEventId = explanation['event_id'] as number;
  });

  it('GET /health', async () => {
    const { status, body } = await get('/health');
    expect(status).toBe(200);
    expect(Object.keys(body).sort()).toEqual(['components', 'status']);
    for (const component of Object.values(body['components'] as Json)) {
      keysMatch('ComponentStatus', component, 'components.*');
    }
  });

  it('GET /overview, /overview/timeline, /overview/by-use, /rules', async () => {
    const overview = (await get('/overview')).body;
    keysMatch('Overview', overview, 'overview');
    keysMatch('RunInfo', overview['run'], 'overview.run');
    for (const [name, metric] of Object.entries(overview['metrics'] as Json)) {
      keysMatch('Metric', metric, `overview.metrics.${name}`);
    }
    for (const bucket of ['day', 'week', 'month']) {
      const timeline = (await get(`/overview/timeline?bucket=${bucket}`)).body;
      keysMatch('Timeline', timeline, `timeline(${bucket})`);
      keysMatch('TimelineBucket', (timeline['buckets'] as Json[])[0], `timeline(${bucket}).buckets[0]`);
    }
    const byUse = (await get('/overview/by-use')).body;
    keysMatch('ByUse', byUse, 'by-use');
    keysMatch('UseBreakdown', (byUse['items'] as Json[])[0], 'by-use.items[0]');
    keysMatch('RulesResponse', (await get('/rules')).body, 'rules');
  });

  it('GET /events, /events/{id}, /events/{id}/window', async () => {
    pageOf('EventSummary', (await get('/events?page_size=2')).body, 'events');
    const detail = (await get(`/events/${eventId}`)).body;
    keysMatch('EventDetail', detail, 'event');
    keysMatch('IncidentSummary', detail['incident'], 'event.incident');
    expect(typeof detail['evidence']).toBe('object');
    const window = (await get(`/events/${eventId}/window?before_hours=24&after_hours=24`)).body;
    keysMatch('EventWindow', window, 'window');
    keysMatch('Coverage', window['coverage'], 'window.coverage');
    keysMatch('ReadingPoint', (window['points'] as Json[])[0], 'window.points[0]');
    keysMatch('EventSummary', window['event'], 'window.event');
  });

  it('GET /incidents, /incidents/{id}, /incidents/{id}/explanations', async () => {
    pageOf('IncidentSummary', (await get('/incidents?page_size=2')).body, 'incidents');
    const detail = (await get(`/incidents/${incidentId}`)).body;
    keysMatch('IncidentDetail', detail, 'incident');
    keysMatch('EventSummary', (detail['events'] as Json[])[0], 'incident.events[0]');
    const explanations = (await get(`/incidents/${incidentId}/explanations`)).body;
    keysMatch('IncidentExplanations', explanations, 'incident explanations');
    keysMatch('ExplanationSummary', (explanations['items'] as Json[])[0], 'incident explanations.items[0]');
  });

  it('GET /buildings, /buildings/{id}, /buildings/{id}/readings, /buildings/{id}/events', async () => {
    pageOf('BuildingSummary', (await get('/buildings?page_size=2')).body, 'buildings');
    keysMatch('BuildingDetail', (await get(`/buildings/${buildingId}`)).body, 'building');
    for (const resolution of ['daily', 'hourly']) {
      const range = resolution === 'hourly' ? '&start=2016-03-10T00:00:00&end=2016-03-12T23:59:59' : '';
      const readings = (await get(`/buildings/${buildingId}/readings?resolution=${resolution}${range}`)).body;
      keysMatch('ReadingsResponse', readings, `readings(${resolution})`);
      keysMatch('Coverage', readings['coverage'], `readings(${resolution}).coverage`);
      keysMatch('ReadingPoint', (readings['points'] as Json[])[0], `readings(${resolution}).points[0]`);
    }
    pageOf('EventSummary', (await get(`/buildings/${buildingId}/events`)).body, 'building events');
  });

  it('GET /explanations, /explanations/{id}, /events/{id}/explanation (stockée et non générée)', async () => {
    pageOf('ExplanationSummary', (await get('/explanations?page_size=2')).body, 'explanations');
    for (const path of [`/explanations/${explanationId}`, `/events/${explainedEventId}/explanation`]) {
      const explanation = (await get(path)).body;
      keysMatch('ExplanationOut', explanation, path);
      keysMatch('ExplanationContent', explanation['content'], `${path}.content`);
      keysMatch('ExplanationCheck', ((explanation['content'] as Json)['checks'] as Json[])[0], `${path}.content.checks[0]`);
      keysMatch('ExplanationSourceOut', (explanation['sources'] as Json[])[0], `${path}.sources[0]`);
      keysMatch('ExplanationFacts', explanation['facts'], `${path}.facts`);
    }
    const stored = new Set((((await get('/explanations?page_size=200')).body['items']) as Json[]).map((i) => i['event_id']));
    const unexplained = (((await get('/events?page_size=100')).body['items']) as Json[]).find((e) => !stored.has(e['id']))!['id'];
    const missing = (await get(`/events/${unexplained}/explanation`)).body;
    keysMatch('ExplanationOut', missing, 'explication non générée');
    expect(missing['status']).toBe('not_generated');
  });

  it('erreurs : même forme {code, message, details}', async () => {
    const notFound = await get('/events/999999');
    expect(notFound.status).toBe(404);
    keysMatch('ErrorResponse', notFound.body, '404');
    const invalid = await get('/events?page_size=500');
    expect(invalid.status).toBe(422);
    keysMatch('ErrorResponse', invalid.body, '422');
    keysMatch('ErrorDetail', (invalid.body['details'] as Json[])[0], '422.details[0]');
  });
});
