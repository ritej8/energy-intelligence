import { AsyncPipe, DatePipe, DecimalPipe, NgFor, NgIf, PercentPipe } from '@angular/common';
import { Component, inject } from '@angular/core';
import { FormBuilder, ReactiveFormsModule } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { BehaviorSubject, combineLatest, map, Observable, switchMap, tap } from 'rxjs';
import { BuildingDetail, ReadingsResponse } from '../../core/models/api.models';
import { BuildingsService, ReadingsQuery } from '../../core/services/buildings.service';
import { LoadState, toLoadState } from '../../core/utils/load-state';
import { addHours, dateOnly, endOfDay, startOfDay } from '../../core/utils/local-date';
import { alignSeries } from '../../core/utils/series';
import { ChartSeries } from '../../shared/components/chart-types';
import { EventsTableComponent } from '../../shared/components/events-table.component';
import { LineChartComponent } from '../../shared/components/line-chart.component';
import { PageHeaderComponent } from '../../shared/components/page-header.component';
import { PaginationComponent } from '../../shared/components/pagination.component';
import { PriorityBadgeComponent } from '../../shared/components/priority-badge.component';
import { StateMessageComponent } from '../../shared/components/state-message.component';

interface ReadingsChart {
  labels: string[];
  series: ChartSeries[];
  step: 'hourly' | 'daily';
}

/** Page /buildings/:id : fiche du bâtiment, série de consommation (jour ou heure) et événements associés. */
@Component({
  selector: 'app-building-detail',
  imports: [AsyncPipe, NgIf, NgFor, DatePipe, DecimalPipe, PercentPipe, RouterLink, ReactiveFormsModule, PageHeaderComponent, PriorityBadgeComponent, StateMessageComponent, LineChartComponent, EventsTableComponent, PaginationComponent],
  templateUrl: './building-detail.component.html',
})
export class BuildingDetailComponent {
  private readonly route = inject(ActivatedRoute);
  private readonly buildings = inject(BuildingsService);
  private readonly fb = inject(FormBuilder);

  readonly refresh$ = new BehaviorSubject<void>(undefined);
  private readonly id$ = this.route.paramMap.pipe(map((params) => Number(params.get('id'))));

  /** Dernière date de mesure du bâtiment : sert à proposer une fenêtre horaire courte. */
  private lastReading: string | null = null;

  readonly building$: Observable<LoadState<BuildingDetail>> = combineLatest([this.id$, this.refresh$]).pipe(
    switchMap(([id]) => toLoadState(this.buildings.get(id))),
    tap((state) => {
      if (state.status === 'loaded') {
        this.lastReading = state.data.readings_last;
      }
    }),
  );

  // ---- série de consommation ---------------------------------------------------------------------
  /** Par défaut : valeurs journalières sur toute la période (un point par jour, léger). L'horaire demande une période. */
  readonly readingsForm = this.fb.nonNullable.group({ resolution: 'daily' as 'daily' | 'hourly', start: '', end: '' });
  private readonly readingsQuery$ = new BehaviorSubject<ReadingsQuery>({ resolution: 'daily' });
  readingsError: string | null = null;

  /** Courbes calculées une seule fois par réponse (dans le flux), pas dans le template. */
  readonly readings$: Observable<{ state: LoadState<ReadingsResponse>; chart: ReadingsChart | null }> = combineLatest([this.id$, this.readingsQuery$, this.refresh$]).pipe(
    switchMap(([id, query]) =>
      toLoadState(this.buildings.readings(id, query)).pipe(
        map((state) => ({ state, chart: state.status === 'loaded' ? this.buildChart(state.data) : null })),
      ),
    ),
  );

  // ---- événements du bâtiment ---------------------------------------------------------------------
  readonly eventsPage$ = new BehaviorSubject<number>(1);
  readonly eventsPageSize = 10;
  readonly events$ = combineLatest([this.id$, this.eventsPage$, this.refresh$]).pipe(
    switchMap(([id, page]) => toLoadState(this.buildings.events(id, page, this.eventsPageSize))),
  );

  applyReadings(): void {
    const v = this.readingsForm.getRawValue();
    this.readingsError = null;
    let start = v.start ? startOfDay(v.start) : null;
    let end = v.end ? endOfDay(v.end) : null;
    if (start && end && start > end) {
      this.readingsError = 'La date de début doit précéder la date de fin.';
      return;
    }
    // Une série horaire sur une année entière est inutilement lourde : sans dates, on propose les 14 derniers jours mesurés.
    if (v.resolution === 'hourly' && !start && !end && this.lastReading) {
      end = this.lastReading;
      start = addHours(this.lastReading, -14 * 24 + 1);
      this.readingsForm.patchValue({ start: dateOnly(start), end: dateOnly(end) });
    }
    this.readingsQuery$.next({ resolution: v.resolution, start, end });
  }

  resetReadings(): void {
    this.readingsForm.reset({ resolution: 'daily', start: '', end: '' });
    this.readingsError = null;
    this.readingsQuery$.next({ resolution: 'daily' });
  }

  retry(): void {
    this.refresh$.next();
  }

  private buildChart(data: ReadingsResponse): ReadingsChart {
    const step = data.resolution;
    const { window_start: start, window_end: end } = data.coverage;
    const reading = alignSeries(data.points, start, end, step, (p) => p.meter_reading);
    const usual = alignSeries(data.points, start, end, step, (p) => p.mediane_ref).values;
    const expected = alignSeries(data.points, start, end, step, (p) => p.expected_reading).values;
    const series: ChartSeries[] = [{ label: step === 'daily' ? 'Relevé (moyenne du jour)' : 'Relevé', data: reading.values, color: '#1f5fd1', width: 1.5 }];
    if (usual.some((v) => v !== null)) {
      series.push({ label: 'Niveau habituel (28 jours)', data: usual, color: '#8a94a8', dashed: true });
    }
    if (expected.some((v) => v !== null)) {
      series.push({ label: 'Attendu (même heure, 4 semaines)', data: expected, color: '#2f8a5b', dashed: true });
    }
    return { labels: reading.labels, series, step };
  }
}
