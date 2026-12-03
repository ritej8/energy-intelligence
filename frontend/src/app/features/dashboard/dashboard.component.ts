import { AsyncPipe, DatePipe, DecimalPipe, NgFor, NgIf } from '@angular/common';
import { Component, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { BehaviorSubject, combineLatest, map, Observable, switchMap } from 'rxjs';
import { ByUse, Metric, Overview, Timeline } from '../../core/models/api.models';
import { PRIORITIES, PRIORITY_COLORS } from '../../core/models/labels';
import { EventsService } from '../../core/services/events.service';
import { IncidentsService } from '../../core/services/incidents.service';
import { Bucket, OverviewService } from '../../core/services/overview.service';
import { LoadState, toLoadState } from '../../core/utils/load-state';
import { BarChartComponent } from '../../shared/components/bar-chart.component';
import { ChartSeries } from '../../shared/components/chart-types';
import { EventsTableComponent } from '../../shared/components/events-table.component';
import { IncidentsTableComponent } from '../../shared/components/incidents-table.component';
import { PageHeaderComponent } from '../../shared/components/page-header.component';
import { PriorityBadgeComponent } from '../../shared/components/priority-badge.component';
import { StatCardComponent } from '../../shared/components/stat-card.component';
import { StateMessageComponent } from '../../shared/components/state-message.component';

interface Kpi {
  label: string;
  value: string;
  caption: string;
  hint: string | null;
  tone: 'default' | 'primary' | 'danger' | 'warn' | 'ok';
}

const percent = new Intl.NumberFormat('fr-FR', { style: 'percent', maximumFractionDigits: 1 });
const integer = new Intl.NumberFormat('fr-FR');
const asPercent = (metric: Metric): string => (metric.value === null ? 'non disponible' : percent.format(metric.value));

/**
 * Tableau de bord. Chaque bloc (indicateurs, chronologie, usages, événements récents, incidents) a son PROPRE flux et son
 * propre état : si un appel échoue, les autres blocs s'affichent quand même.
 */
@Component({
  selector: 'app-dashboard',
  imports: [AsyncPipe, NgIf, NgFor, DatePipe, DecimalPipe, RouterLink, PageHeaderComponent, StatCardComponent, StateMessageComponent, BarChartComponent, EventsTableComponent, IncidentsTableComponent, PriorityBadgeComponent],
  templateUrl: './dashboard.component.html',
  styleUrl: './dashboard.component.scss',
})
export class DashboardComponent {
  private readonly overviewService = inject(OverviewService);
  private readonly eventsService = inject(EventsService);
  private readonly incidentsService = inject(IncidentsService);

  readonly buckets: { value: Bucket; label: string }[] = [
    { value: 'day', label: 'Par jour' },
    { value: 'week', label: 'Par semaine' },
    { value: 'month', label: 'Par mois' },
  ];
  bucket: Bucket = 'week';
  readonly priorities = PRIORITIES;

  private readonly refresh$ = new BehaviorSubject<void>(undefined);
  private readonly bucket$ = new BehaviorSubject<Bucket>(this.bucket);

  readonly overview$: Observable<{ state: LoadState<Overview>; kpis: Kpi[]; priorityChart: ChartSeries[] }> = this.refresh$.pipe(
    switchMap(() =>
      toLoadState(this.overviewService.getOverview()).pipe(
        map((state) => ({
          state,
          kpis: state.status === 'loaded' ? this.toKpis(state.data) : [],
          priorityChart: state.status === 'loaded' ? this.toPriorityChart(state.data) : [],
        })),
      ),
    ),
  );

  readonly timeline$: Observable<{ state: LoadState<Timeline>; labels: string[]; series: ChartSeries[]; partial: number }> = combineLatest([this.bucket$, this.refresh$]).pipe(
    switchMap(([bucket]) =>
      toLoadState(this.overviewService.getTimeline(bucket)).pipe(
        map((state) => {
          const buckets = state.status === 'loaded' ? state.data.buckets : [];
          return {
            state,
            labels: buckets.map((b) => b.bucket_start),
            series: PRIORITIES.slice().reverse().map((level) => ({
              label: level,
              data: buckets.map((b) => b.events_by_priority[level] ?? 0),
              color: PRIORITY_COLORS[level],
            })),
            partial: buckets.filter((b) => b.partial).length,
          };
        }),
      ),
    ),
  );

  readonly byUse$: Observable<{ state: LoadState<ByUse>; labels: string[]; series: ChartSeries[] }> = this.refresh$.pipe(
    switchMap(() =>
      toLoadState(this.overviewService.getByUse()).pipe(
        map((state) => {
          const items = state.status === 'loaded' ? state.data.items : [];
          return {
            state,
            labels: items.map((i) => i.label),
            series: PRIORITIES.slice().reverse().map((level) => ({
              label: level,
              data: items.map((i) => i.events_by_priority[level] ?? 0),
              color: PRIORITY_COLORS[level],
            })),
          };
        }),
      ),
    ),
  );

  readonly recentEvents$ = this.refresh$.pipe(
    switchMap(() => toLoadState(this.eventsService.list({ page: 1, page_size: 8, sort_by: 'start', order: 'desc' }))),
  );

  /** « Incidents importants » : les plus prioritaires d'abord (tri par défaut de l'API), six lignes. */
  readonly incidents$ = this.refresh$.pipe(
    switchMap(() => toLoadState(this.incidentsService.list({ page: 1, page_size: 6, sort_by: 'priority', order: 'desc' }))),
  );

  onBucket(event: Event): void {
    this.bucket = (event.target as HTMLSelectElement).value as Bucket;
    this.bucket$.next(this.bucket);
  }

  reload(): void {
    this.refresh$.next();
  }

  private toKpis(o: Overview): Kpi[] {
    const m = o.metrics;
    const c = o.counts;
    return [
      { label: 'Événements', value: integer.format(c['events']), caption: `sur ${c['buildings_with_events']} bâtiments`, hint: null, tone: 'primary' },
      { label: 'Incidents', value: integer.format(c['incidents']), caption: `${c['sites']} sites`, hint: 'Événements simultanés d\'un même site regroupés en une alerte.', tone: 'primary' },
      {
        label: 'Priorité haute', value: integer.format(o.events_by_priority['haute'] ?? 0),
        caption: `${asPercent(m['high_priority_event_share'])} des événements`, hint: m['high_priority_event_share'].definition, tone: 'danger',
      },
      {
        label: 'Bâtiments touchés', value: asPercent(m['buildings_with_events_share']),
        caption: `${m['buildings_with_events_share'].numerator} sur ${m['buildings_with_events_share'].denominator}`, hint: m['buildings_with_events_share'].definition, tone: 'warn',
      },
      {
        label: 'Couverture des mesures', value: asPercent(m['data_coverage']),
        caption: `${integer.format(m['data_coverage'].numerator)} h mesurées sur ${integer.format(m['data_coverage'].denominator)}`, hint: m['data_coverage'].definition, tone: 'ok',
      },
      {
        label: 'Événements expliqués', value: asPercent(m['explained_event_share']),
        caption: `${m['explained_event_share'].numerator} sur ${m['explained_event_share'].denominator}`, hint: m['explained_event_share'].definition, tone: 'default',
      },
    ];
  }

  private toPriorityChart(o: Overview): ChartSeries[] {
    return [{
      label: 'Événements',
      data: PRIORITIES.map((level) => o.events_by_priority[level] ?? 0),
      color: PRIORITY_COLORS.haute,
      colors: PRIORITIES.map((level) => PRIORITY_COLORS[level]),
    }];
  }
}
