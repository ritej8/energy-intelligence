import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { API_BASE_URL } from '../../core/config/api-base-url.token';
import { SimulationsComponent } from './simulations.component';

describe('SimulationsComponent', () => {
  let http: HttpTestingController;

  const idleRun = {
    id: 12, source_run_id: 8, period_start: '2016-02-01T00:00:00', period_end: '2016-02-02T00:00:00',
    building_ids: [101], speed: 1, state: 'idle', last_processed_ts: null, total_measurements: 24,
    processed_measurements: 0, scored_measurements: 0, skipped_measurements: 0, anomaly_count: 0,
    incident_count: 0, progress_percent: 0, created_at: '2016-02-01T00:00:00+00:00',
    started_at: null, finished_at: null, error_code: null, error_message: null,
  };

  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [SimulationsComponent],
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        { provide: API_BASE_URL, useValue: '/api/v1' },
      ],
    });
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  function flushInitialRequests(fixture: ComponentFixture<SimulationsComponent>): void {
    http.expectOne('/api/v1/overview').flush({
      run: { id: 8, label: 'historique', created_at: '2016-02-01T00:00:00+00:00' },
      period_start: '2016-02-01T00:00:00',
      period_end: '2016-02-02T00:00:00',
    });
    http.expectOne((request) => request.url === '/api/v1/buildings').flush({
      items: [{
        building_id: 101, site_id: 1, primary_use: 'Office', square_feet: null,
        year_built: null, floor_count: null, n_events: 0, n_high: 0, max_priority: null,
      }],
      total: 1,
      page: 1,
      page_size: 200,
    });
    http.expectOne((request) => request.url === '/api/v1/simulations').flush({
      items: [idleRun],
      total: 1,
      page: 1,
      page_size: 100,
    });
    fixture.detectChanges();
  }

  function button(fixture: ComponentFixture<SimulationsComponent>, label: string): HTMLButtonElement {
    const found = [...(fixture.nativeElement as HTMLElement).querySelectorAll('button')]
      .find((candidate) => candidate.textContent?.trim() === label);
    if (!found) throw new Error(`Button "${label}" was not rendered.`);
    return found;
  }

  function flushRunList(state: string): void {
    const run = { ...idleRun, state };
    http.expectOne((request) => request.url === '/api/v1/simulations').flush({
      items: [run],
      total: 1,
      page: 1,
      page_size: 100,
    });
  }

  it('loads the active source and buildings, and enables controls according to the simulation state', () => {
    const fixture = TestBed.createComponent(SimulationsComponent);
    fixture.detectChanges();
    flushInitialRequests(fixture);

    const element = fixture.nativeElement as HTMLElement;
    expect(element.textContent).toContain('Résultats produits à la fin du replay.');
    expect(element.textContent).toContain('Simulation #12');
    expect(button(fixture, 'Démarrer').disabled).toBe(false);
    expect(button(fixture, 'Pause').disabled).toBe(true);
    expect(button(fixture, 'Reprendre').disabled).toBe(true);
    expect(button(fixture, 'Annuler').disabled).toBe(false);

    const createButton = [...element.querySelectorAll('button')].find((button) => button.textContent?.includes('Créer la simulation'));
    expect(createButton?.disabled).toBe(true);
  });

  it('sends Start, Pause, Resume, and Stop commands and refreshes the state', () => {
    const fixture = TestBed.createComponent(SimulationsComponent);
    fixture.detectChanges();
    flushInitialRequests(fixture);

    button(fixture, 'Démarrer').click();
    const start = http.expectOne('/api/v1/simulations/12/start');
    expect(start.request.method).toBe('POST');
    start.flush({ ...idleRun, state: 'running' });
    flushRunList('running');
    fixture.detectChanges();
    expect(button(fixture, 'Pause').disabled).toBe(false);
    expect(button(fixture, 'Arrêter').disabled).toBe(false);

    button(fixture, 'Pause').click();
    const pause = http.expectOne('/api/v1/simulations/12/pause');
    expect(pause.request.method).toBe('POST');
    pause.flush({ ...idleRun, state: 'paused' });
    flushRunList('paused');
    fixture.detectChanges();
    expect(button(fixture, 'Reprendre').disabled).toBe(false);

    button(fixture, 'Reprendre').click();
    const resume = http.expectOne('/api/v1/simulations/12/resume');
    expect(resume.request.method).toBe('POST');
    resume.flush({ ...idleRun, state: 'running' });
    flushRunList('running');
    fixture.detectChanges();

    button(fixture, 'Arrêter').click();
    const stop = http.expectOne('/api/v1/simulations/12/stop');
    expect(stop.request.method).toBe('POST');
    stop.flush({ ...idleRun, state: 'stopped' });
    flushRunList('stopped');
    fixture.detectChanges();
    expect(button(fixture, 'Démarrer').disabled).toBe(true);
    expect(button(fixture, 'Pause').disabled).toBe(true);
    expect(button(fixture, 'Reprendre').disabled).toBe(true);
    expect(button(fixture, 'Arrêter').disabled).toBe(true);
  });

  it('surfaces a worker-unavailable response instead of hiding the command failure', () => {
    const fixture = TestBed.createComponent(SimulationsComponent);
    fixture.detectChanges();
    flushInitialRequests(fixture);

    button(fixture, 'Démarrer').click();
    http.expectOne('/api/v1/simulations/12/start').flush(
      { code: 'replay_engine_unavailable', message: 'No replay worker is active.', details: [] },
      { status: 503, statusText: 'Service Unavailable' },
    );
    fixture.detectChanges();

    expect((fixture.nativeElement as HTMLElement).textContent).toContain(
      'Le worker de replay est actuellement indisponible.',
    );
    expect(button(fixture, 'Démarrer').disabled).toBe(false);
  });

  it('displays real event and incident attributes, including categories and partial periods', () => {
    const fixture = TestBed.createComponent(SimulationsComponent);
    fixture.detectChanges();
    flushInitialRequests(fixture);

    button(fixture, 'Résultats').click();
    http.expectOne('/api/v1/simulations/12').flush(idleRun);
    http.expectOne('/api/v1/simulations/12/results').flush({
      simulation_run_id: 12, state: 'completed', total_measurements: 24, processed_measurements: 24,
      scored_measurements: 24, skipped_measurements: 0, anomaly_count: 2, incident_count: 1,
      scores_count: 24, events_count: 1, incidents_count: 1, progress_percent: 100,
    });
    http.expectOne('/api/v1/simulations/12/events?page=1&page_size=25').flush({
      items: [{
        id: 21, incident_id: 31, building_id: 101, site_id: 1, period_start: '2016-02-01T04:00:00',
        period_end: '2016-02-01T05:00:00', peak_time: '2016-02-01T04:00:00', duration_hours: 2,
        scored_hours: 2, missing_hours: 0, anomalous_hours: 2, seed_hours: 1, max_score: 0.99,
        mean_score: 0.95, ratio_min: null, ratio_mean: null, ratio_max: null, category: 'shutdown',
        priority_points: 5, priority: 'haute', is_partial: true,
      }],
      total: 1, page: 1, page_size: 25,
    });
    http.expectOne('/api/v1/simulations/12/incidents?page=1&page_size=25').flush({
      items: [{
        id: 31, site_id: 1, period_start: '2016-02-01T04:00:00', period_end: '2016-02-01T05:00:00',
        duration_hours: 2, n_events: 1, n_buildings: 1, total_event_hours: 2, max_score: 0.99,
        priority_points: 5, priority: 'haute', is_partial: true,
      }],
      total: 1, page: 1, page_size: 25,
    });
    fixture.detectChanges();

    const text = (fixture.nativeElement as HTMLElement).textContent ?? '';
    expect(text).toContain('shutdown');
    expect(text).toContain('haute');
    expect(text).toContain('Partielle');
    expect(text).toContain('Incidents simulés');
    expect(text).toContain('2016-02-01 04:00');
    fixture.destroy();
  });

  it('refreshes active simulations and stops polling after a terminal state', async () => {
    const fixture = TestBed.createComponent(SimulationsComponent);
    fixture.detectChanges();
    flushInitialRequests(fixture);

    button(fixture, 'Démarrer').click();
    http.expectOne('/api/v1/simulations/12/start').flush({ ...idleRun, state: 'running' });
    flushRunList('running');

    await new Promise<void>((resolve) => setTimeout(resolve, 2100));
    http.expectOne((request) => request.url === '/api/v1/simulations').flush({
      items: [{ ...idleRun, state: 'completed' }],
      total: 1,
      page: 1,
      page_size: 100,
    });
    fixture.detectChanges();
    await new Promise<void>((resolve) => setTimeout(resolve, 2100));
    http.expectNone((request) => request.url === '/api/v1/simulations');
    fixture.destroy();
  });
});
