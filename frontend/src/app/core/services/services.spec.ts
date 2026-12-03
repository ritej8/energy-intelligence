import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { ApiError } from '../http/api-error';
import { errorInterceptor } from '../http/error.interceptor';
import { API_BASE_URL } from '../config/api-base-url.token';
import { EVENT_QUERY } from '../query/events.query';
import { BuildingsService } from './buildings.service';
import { EventsService } from './events.service';
import { ExplanationsService } from './explanations.service';
import { IncidentsService } from './incidents.service';
import { OverviewService } from './overview.service';

describe('Services HTTP (URL, paramètres, erreurs)', () => {
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(withInterceptors([errorInterceptor])),
        provideHttpClientTesting(),
        { provide: API_BASE_URL, useValue: '/api/v1' },
      ],
    });
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify()); // aucune requête inattendue

  it('EventsService.list : paramètres de l\'API, listes répétées, valeurs vides ignorées', () => {
    TestBed.inject(EventsService)
      .list({ ...EVENT_QUERY.defaults, priority: ['haute', 'moyenne'], building_id: 1009, flat_reading: false, cat_forme: null })
      .subscribe();
    const request = http.expectOne((r) => r.url === '/api/v1/events');
    expect(request.request.method).toBe('GET');
    expect(request.request.params.getAll('priority')).toEqual(['haute', 'moyenne']);
    expect(request.request.params.get('building_id')).toBe('1009');
    expect(request.request.params.get('flat_reading')).toBe('false');
    expect(request.request.params.has('cat_forme')).toBe(false);
    expect(request.request.params.get('sort_by')).toBe('priority');
    request.flush({ items: [], total: 0, page: 1, page_size: 25 });
  });

  it('EventsService.get et window', () => {
    const service = TestBed.inject(EventsService);
    service.get(27).subscribe();
    http.expectOne('/api/v1/events/27').flush({});
    service.window(27, 72, 72).subscribe();
    const window = http.expectOne((r) => r.url === '/api/v1/events/27/window');
    expect(window.request.params.get('before_hours')).toBe('72');
    expect(window.request.params.get('after_hours')).toBe('72');
    expect(window.request.params.get('resolution')).toBe('hourly');
    window.flush({});
  });

  it('ExplanationsService : GET sans LLM, POST pour générer', () => {
    const service = TestBed.inject(ExplanationsService);
    service.forEvent(5).subscribe();
    const get = http.expectOne((r) => r.url === '/api/v1/events/5/explanation');
    expect(get.request.method).toBe('GET');
    expect(get.request.params.get('language')).toBe('fr');
    get.flush({});

    service.generate(5, 'fr', true).subscribe();
    const post = http.expectOne((r) => r.url === '/api/v1/events/5/explanation');
    expect(post.request.method).toBe('POST');
    expect(post.request.params.get('force')).toBe('true');
    post.flush({});

    service.list({ status: ['ok'], page: 2 }).subscribe();
    const list = http.expectOne((r) => r.url === '/api/v1/explanations');
    expect(list.request.params.getAll('status')).toEqual(['ok']);
    list.flush({ items: [], total: 0, page: 2, page_size: 25 });
    service.get(3).subscribe();
    http.expectOne('/api/v1/explanations/3').flush({});
  });

  it('BuildingsService.readings : période locale sans fuseau, résolution', () => {
    TestBed.inject(BuildingsService).readings(1009, { resolution: 'hourly', start: '2016-04-01T00:00:00', end: '2016-04-14T23:59:59' }).subscribe();
    const request = http.expectOne((r) => r.url === '/api/v1/buildings/1009/readings');
    expect(request.request.params.get('start')).toBe('2016-04-01T00:00:00');
    expect(request.request.params.get('end')).toBe('2016-04-14T23:59:59');
    expect(request.request.params.get('resolution')).toBe('hourly');
    request.flush({});
  });

  it('BuildingsService.readings sans période : pas de start ni de end', () => {
    TestBed.inject(BuildingsService).readings(1, { resolution: 'daily' }).subscribe();
    const request = http.expectOne((r) => r.url === '/api/v1/buildings/1/readings');
    expect(request.request.params.has('start')).toBe(false);
    expect(request.request.params.has('end')).toBe(false);
    request.flush({});
  });

  it('IncidentsService et OverviewService', () => {
    TestBed.inject(IncidentsService).explanations(4, 'fr').subscribe();
    http.expectOne((r) => r.url === '/api/v1/incidents/4/explanations').flush({});
    TestBed.inject(OverviewService).getTimeline('week').subscribe();
    const timeline = http.expectOne((r) => r.url === '/api/v1/overview/timeline');
    expect(timeline.request.params.get('bucket')).toBe('week');
    timeline.flush({});
    TestBed.inject(OverviewService).getByUse().subscribe();
    http.expectOne('/api/v1/overview/by-use').flush({});
  });

  describe('intercepteur d\'erreurs', () => {
    it("transforme une erreur de l'API en ApiError (code, message, détails)", () => {
      let captured: unknown;
      TestBed.inject(EventsService).get(1).subscribe({ error: (e) => (captured = e) });
      http.expectOne('/api/v1/events/1').flush(
        { code: 'not_found', message: 'Event 1 not found', details: null },
        { status: 404, statusText: 'Not Found' },
      );
      expect(captured).toBeInstanceOf(ApiError);
      expect((captured as ApiError).status).toBe(404);
      expect((captured as ApiError).code).toBe('not_found');
    });

    it('signale une API injoignable (erreur réseau)', () => {
      let captured: unknown;
      TestBed.inject(EventsService).get(1).subscribe({ error: (e) => (captured = e) });
      http.expectOne('/api/v1/events/1').error(new ProgressEvent('error'));
      expect((captured as ApiError).code).toBe('network_error');
    });

    it('503 llm_not_configured lors de la génération', () => {
      let captured: unknown;
      TestBed.inject(ExplanationsService).generate(1).subscribe({ error: (e) => (captured = e) });
      http.expectOne((r) => r.url === '/api/v1/events/1/explanation').flush(
        { code: 'llm_not_configured', message: 'The explanation service is not configured.', details: null },
        { status: 503, statusText: 'Service Unavailable' },
      );
      expect((captured as ApiError).code).toBe('llm_not_configured');
      expect((captured as ApiError).status).toBe(503);
    });
  });
});
