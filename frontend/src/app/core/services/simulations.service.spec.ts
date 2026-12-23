import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { errorInterceptor } from '../http/error.interceptor';
import { API_BASE_URL } from '../config/api-base-url.token';
import { SimulationsService } from './simulations.service';

describe('SimulationsService', () => {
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

  afterEach(() => http.verify());

  it('creates and lists simulations with the documented HTTP contract', () => {
    const service = TestBed.inject(SimulationsService);
    service.create({
      source_run_id: 3,
      period_start: '2016-02-01T00:00',
      period_end: '2016-02-02T00:00',
      building_ids: [101, 102],
      speed: 5,
    }).subscribe();
    const create = http.expectOne('/api/v1/simulations');
    expect(create.request.method).toBe('POST');
    expect(create.request.body.building_ids).toEqual([101, 102]);
    create.flush({});

    service.list(2, 25).subscribe();
    const list = http.expectOne((request) => request.url === '/api/v1/simulations');
    expect(list.request.method).toBe('GET');
    expect(list.request.params.get('page')).toBe('2');
    expect(list.request.params.get('page_size')).toBe('25');
    list.flush({ items: [], total: 0, page: 2, page_size: 25 });
  });

  it('sends lifecycle controls and reads results and events', () => {
    const service = TestBed.inject(SimulationsService);
    for (const [action, call] of [
      ['start', () => service.start(4)],
      ['pause', () => service.pause(4)],
      ['resume', () => service.resume(4)],
      ['stop', () => service.stop(4)],
    ] as const) {
      call().subscribe();
      const request = http.expectOne(`/api/v1/simulations/4/${action}`);
      expect(request.request.method).toBe('POST');
      request.flush({});
    }

    service.setSpeed(4, 10).subscribe();
    const speed = http.expectOne('/api/v1/simulations/4/speed');
    expect(speed.request.body).toEqual({ speed: 10 });
    speed.flush({});

    service.results(4).subscribe();
    http.expectOne('/api/v1/simulations/4/results').flush({});
    service.events(4).subscribe();
    const events = http.expectOne((request) => request.url === '/api/v1/simulations/4/events');
    expect(events.request.params.get('page')).toBe('1');
    expect(events.request.params.get('page_size')).toBe('50');
    events.flush({ items: [], total: 0, page: 1, page_size: 50 });

    service.events(4, 2, 25, { priority: ['haute'], is_partial: true, category: 'shutdown' }).subscribe();
    const filteredEvents = http.expectOne((request) => request.url === '/api/v1/simulations/4/events'
      && request.params.get('page') === '2');
    expect(filteredEvents.request.params.get('page_size')).toBe('25');
    expect(filteredEvents.request.params.getAll('priority')).toEqual(['haute']);
    expect(filteredEvents.request.params.get('is_partial')).toBe('true');
    expect(filteredEvents.request.params.get('category')).toBe('shutdown');
    filteredEvents.flush({ items: [], total: 0, page: 2, page_size: 25 });

    service.incidents(4, 1, 25, { site_id: 1, min_buildings: 2, is_partial: false }).subscribe();
    const incidents = http.expectOne('/api/v1/simulations/4/incidents?page=1&page_size=25&site_id=1&min_buildings=2&is_partial=false');
    expect(incidents.request.method).toBe('GET');
    incidents.flush({ items: [], total: 0, page: 1, page_size: 25 });
  });
});
