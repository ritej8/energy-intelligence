import { AsyncPipe, DecimalPipe, NgClass, NgFor, NgIf } from '@angular/common';
import { Component, inject } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import {
  BehaviorSubject, catchError, combineLatest, concat, EMPTY, expand, forkJoin, map, Observable, of, shareReplay,
  switchMap, tap, timer,
} from 'rxjs';
import { ApiError, errorMessage, toApiError } from '../../core/http/api-error';
import {
  BuildingSummary, Overview, Page, SimulationCreate, SimulationEventOut, SimulationIncidentOut, SimulationOut,
  SimulationResults,
} from '../../core/models/api.models';
import { BuildingsService } from '../../core/services/buildings.service';
import { OverviewService } from '../../core/services/overview.service';
import { SimulationSpeed, SimulationsService } from '../../core/services/simulations.service';
import { LoadState, toLoadState } from '../../core/utils/load-state';
import { PageHeaderComponent } from '../../shared/components/page-header.component';
import { StateMessageComponent } from '../../shared/components/state-message.component';

interface Sources {
  overview: LoadState<Overview>;
  buildings: LoadState<Page<BuildingSummary>>;
}

interface SimulationDetails {
  run: SimulationOut;
  results: SimulationResults;
  events: Page<SimulationEventOut>;
  incidents: Page<SimulationIncidentOut>;
}

interface DetailQuery {
  id: number | null;
  eventsPage: number;
  incidentsPage: number;
}

function isSimulationSpeed(value: number): value is SimulationSpeed {
  return value === 1 || value === 5 || value === 10 || value === 60;
}

const SIMULATION_POLL_INTERVAL_MS = 2000;

@Component({
  selector: 'app-simulations',
  imports: [AsyncPipe, DecimalPipe, NgClass, NgFor, NgIf, ReactiveFormsModule, PageHeaderComponent, StateMessageComponent],
  templateUrl: './simulations.component.html',
  styleUrl: './simulations.component.scss',
})
export class SimulationsComponent {
  private readonly formBuilder = inject(FormBuilder);
  private readonly overviewService = inject(OverviewService);
  private readonly buildingsService = inject(BuildingsService);
  private readonly simulationsService = inject(SimulationsService);

  readonly speeds: { value: SimulationSpeed; label: string }[] = [
    { value: 1, label: '×1 — 1 heure simulée par seconde' },
    { value: 5, label: '×5 — 5 heures simulées par seconde' },
    { value: 10, label: '×10 — 10 heures simulées par seconde' },
    { value: 60, label: '×60 — 60 heures simulées par seconde' },
  ];

  readonly form = this.formBuilder.nonNullable.group({
    period_start: ['', Validators.required],
    period_end: ['', Validators.required],
    speed: [1 as SimulationSpeed, Validators.required],
  });

  private readonly sourcesRefresh$ = new BehaviorSubject<void>(undefined);
  private readonly simulationsRefresh$ = new BehaviorSubject<void>(undefined);
  private readonly detailQuery$ = new BehaviorSubject<DetailQuery>({
    id: null,
    eventsPage: 1,
    incidentsPage: 1,
  });

  readonly sources$: Observable<Sources> = this.sourcesRefresh$.pipe(
    switchMap(() =>
      combineLatest({
        overview: toLoadState(this.overviewService.getOverview()),
        buildings: toLoadState(this.buildingsService.list({ page: 1, page_size: 200 })),
      }),
    ),
    tap((sources) => this.updateSources(sources)),
    shareReplay({ bufferSize: 1, refCount: true }),
  );

  readonly simulations$ = this.simulationsRefresh$.pipe(
    switchMap(() =>
      this.pollLoadState(
        () => this.simulationsService.list(1, 100),
        (page) => page.items.some((run) => run.state === 'running' || run.state === 'paused'),
      ),
    ),
  );

  readonly details$: Observable<LoadState<SimulationDetails> | null> = this.detailQuery$.pipe(
    switchMap(({ id, eventsPage, incidentsPage }) =>
      id === null
        ? of(null)
        : this.pollLoadState(
            () =>
              forkJoin({
                run: this.simulationsService.get(id),
                results: this.simulationsService.results(id),
                events: this.simulationsService.events(id, eventsPage, 25),
                incidents: this.simulationsService.incidents(id, incidentsPage, 25),
              }),
            (details) => details.run.state === 'running' || details.run.state === 'paused',
          ),
    ),
  );

  availableBuildings: BuildingSummary[] = [];
  selectedBuildingIds = new Set<number>();
  buildingSearch = '';
  activeRunId: number | null = null;
  selectedSimulationId: number | null = null;
  creating = false;
  pendingActionId: number | null = null;
  createError: string | null = null;
  actionError: string | null = null;
  successMessage: string | null = null;

  get filteredBuildings(): BuildingSummary[] {
    const query = this.buildingSearch.trim().toLocaleLowerCase('fr');
    if (!query) return this.availableBuildings;
    return this.availableBuildings.filter((building) =>
      `${building.building_id} ${building.primary_use ?? ''} ${building.site_id ?? ''}`.toLocaleLowerCase('fr').includes(query),
    );
  }

  get canCreate(): boolean {
    const { period_start, period_end } = this.form.getRawValue();
    return this.activeRunId !== null
      && this.form.valid
      && period_start <= period_end
      && this.selectedBuildingIds.size > 0
      && !this.creating;
  }

  createSimulation(): void {
    this.form.markAllAsTouched();
    this.createError = null;
    this.successMessage = null;
    if (!this.canCreate || this.activeRunId === null) {
      if (this.form.controls.period_start.value > this.form.controls.period_end.value) {
        this.createError = 'La date de début doit précéder ou être égale à la date de fin.';
      } else if (this.selectedBuildingIds.size === 0) {
        this.createError = 'Sélectionnez au moins un bâtiment.';
      }
      return;
    }

    const values = this.form.getRawValue();
    const request: SimulationCreate = {
      source_run_id: this.activeRunId,
      period_start: values.period_start,
      period_end: values.period_end,
      building_ids: [...this.selectedBuildingIds].sort((a, b) => a - b),
      speed: values.speed,
    };

    this.creating = true;
    this.simulationsService.create(request).subscribe({
      next: (run) => {
        this.creating = false;
        this.successMessage = `La simulation #${run.id} a été créée. Son état est « en attente ».`;
        this.simulationsRefresh$.next();
        this.showDetails(run.id);
      },
      error: (error: unknown) => {
        this.creating = false;
        this.createError = this.describeError(error);
      },
    });
  }

  toggleBuilding(buildingId: number, event: Event): void {
    const checked = (event.target as HTMLInputElement).checked;
    const next = new Set(this.selectedBuildingIds);
    if (checked) next.add(buildingId);
    else next.delete(buildingId);
    this.selectedBuildingIds = next;
  }

  selectAllBuildings(): void {
    this.selectedBuildingIds = new Set(this.availableBuildings.map((building) => building.building_id));
  }

  clearBuildings(): void {
    this.selectedBuildingIds = new Set();
  }

  updateBuildingSearch(event: Event): void {
    this.buildingSearch = (event.target as HTMLInputElement).value;
  }

  showDetails(simulationId: number): void {
    this.selectedSimulationId = simulationId;
    this.detailQuery$.next({ id: simulationId, eventsPage: 1, incidentsPage: 1 });
    this.actionError = null;
  }

  setEventsPage(page: number): void {
    const query = this.detailQuery$.value;
    if (query.id !== null && page >= 1) this.detailQuery$.next({ ...query, eventsPage: page });
  }

  setIncidentsPage(page: number): void {
    const query = this.detailQuery$.value;
    if (query.id !== null && page >= 1) this.detailQuery$.next({ ...query, incidentsPage: page });
  }

  pageCount(total: number, pageSize: number): number {
    return Math.max(1, Math.ceil(total / pageSize));
  }

  updateSpeed(run: SimulationOut, event: Event): void {
    const speed = Number((event.target as HTMLSelectElement).value);
    if (!isSimulationSpeed(speed) || this.pendingActionId !== null) return;

    this.pendingActionId = run.id;
    this.actionError = null;
    this.simulationsService.setSpeed(run.id, speed).subscribe({
      next: () => this.finishAction(run.id, 'Vitesse mise à jour.'),
      error: (error: unknown) => this.failAction(error),
    });
  }

  stop(run: SimulationOut): void {
    this.runAction(run, 'stop', `Simulation #${run.id} arrêtée.`);
  }

  start(run: SimulationOut): void {
    this.runAction(run, 'start', `Simulation #${run.id} démarrée.`);
  }

  pause(run: SimulationOut): void {
    this.runAction(run, 'pause', `Simulation #${run.id} mise en pause.`);
  }

  resume(run: SimulationOut): void {
    this.runAction(run, 'resume', `Simulation #${run.id} reprise.`);
  }

  private runAction(
    run: SimulationOut,
    action: 'start' | 'pause' | 'resume' | 'stop',
    message: string,
  ): void {
    if (this.pendingActionId !== null) return;
    this.pendingActionId = run.id;
    this.actionError = null;
    this.simulationsService[action](run.id).subscribe({
      next: () => this.finishAction(run.id, message),
      error: (error: unknown) => this.failAction(error),
    });
  }

  reload(): void {
    this.sourcesRefresh$.next();
    this.simulationsRefresh$.next();
    if (this.selectedSimulationId !== null) this.refreshDetails();
  }

  stateLabel(state: SimulationOut['state']): string {
    return {
      idle: 'En attente',
      running: 'En cours',
      paused: 'En pause',
      completed: 'Terminée',
      failed: 'Échec',
      stopped: 'Arrêtée',
    }[state];
  }

  stateClass(state: SimulationOut['state']): string {
    return {
      idle: 'badge-neutral',
      running: 'badge-info',
      paused: 'badge-warn',
      completed: 'badge-ok',
      failed: 'badge-error',
      stopped: 'badge-neutral',
    }[state];
  }

  localTime(timestamp: string | null): string {
    return timestamp ? timestamp.replace('T', ' ').slice(0, 16) : '—';
  }

  isTerminal(state: SimulationOut['state']): boolean {
    return state === 'completed' || state === 'failed' || state === 'stopped';
  }

  private updateSources(sources: Sources): void {
    this.activeRunId = sources.overview.status === 'loaded' ? sources.overview.data.run.id : null;
    this.availableBuildings = sources.buildings.status === 'loaded' ? sources.buildings.data.items : [];
    if (sources.overview.status !== 'loaded') return;

    const overview = sources.overview.data;
    if (!this.form.controls.period_start.value && overview.period_start) {
      this.form.controls.period_start.setValue(overview.period_start.slice(0, 16));
    }
    if (!this.form.controls.period_end.value && overview.period_end) {
      this.form.controls.period_end.setValue(overview.period_end.slice(0, 16));
    }
  }

  private finishAction(simulationId: number, message: string): void {
    this.pendingActionId = null;
    this.successMessage = message;
    this.simulationsRefresh$.next();
    if (this.selectedSimulationId === simulationId) this.refreshDetails();
  }

  private refreshDetails(): void {
    this.detailQuery$.next({ ...this.detailQuery$.value });
  }

  private failAction(error: unknown): void {
    this.pendingActionId = null;
    this.actionError = this.describeError(error);
  }

  private pollLoadState<T>(
    request: () => Observable<T>,
    shouldPoll: (data: T) => boolean,
  ): Observable<LoadState<T>> {
    const fetch = () =>
      request().pipe(
        map((data): LoadState<T> => ({ status: 'loaded', data })),
        catchError((error) => of<LoadState<T>>({ status: 'error', error: toApiError(error) })),
      );

    return concat(of<LoadState<T>>({ status: 'loading' }), fetch()).pipe(
      expand((state) =>
        state.status === 'loaded' && shouldPoll(state.data)
          ? timer(SIMULATION_POLL_INTERVAL_MS).pipe(switchMap(() => fetch()))
          : EMPTY,
      ),
    );
  }

  private describeError(error: unknown): string {
    const apiError: ApiError = toApiError(error);
    const details = apiError.details.map((detail) => detail.message).filter(Boolean).join(' ');
    return details ? `${errorMessage(apiError)} ${details}` : errorMessage(apiError);
  }
}
