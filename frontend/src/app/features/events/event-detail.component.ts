import { AsyncPipe, DatePipe, DecimalPipe, NgFor, NgIf, PercentPipe } from '@angular/common';
import { Component, inject } from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { BehaviorSubject, combineLatest, map, Observable, switchMap } from 'rxjs';
import { EventDetail, EventWindow } from '../../core/models/api.models';
import { EventsService } from '../../core/services/events.service';
import { LoadState, toLoadState } from '../../core/utils/load-state';
import { alignSeries } from '../../core/utils/series';
import { ChartSeries } from '../../shared/components/chart-types';
import { LineChartComponent } from '../../shared/components/line-chart.component';
import { PageHeaderComponent } from '../../shared/components/page-header.component';
import { PriorityBadgeComponent } from '../../shared/components/priority-badge.component';
import { StateMessageComponent } from '../../shared/components/state-message.component';
import { ExplanationPanelComponent } from '../explanations/explanation-panel.component';
import { EvidenceViewerComponent } from './evidence-viewer.component';

interface WindowChart {
  labels: string[];
  series: ChartSeries[];
}

/** Page /events/:id : résultat de la Phase 3, mesures autour de l'événement, explication IA et preuve (Evidence Record). */
@Component({
  selector: 'app-event-detail',
  imports: [AsyncPipe, NgIf, NgFor, DatePipe, DecimalPipe, PercentPipe, RouterLink, PageHeaderComponent, PriorityBadgeComponent, StateMessageComponent, LineChartComponent, ExplanationPanelComponent, EvidenceViewerComponent],
  templateUrl: './event-detail.component.html',
  styleUrl: './event-detail.component.scss',
})
export class EventDetailComponent {
  private readonly route = inject(ActivatedRoute);
  private readonly events = inject(EventsService);

  readonly hourChoices = [24, 72, 168, 336];
  hours = 72;
  private readonly refresh$ = new BehaviorSubject<void>(undefined);
  private readonly hours$ = new BehaviorSubject<number>(this.hours);

  private readonly id$ = this.route.paramMap.pipe(map((params) => Number(params.get('id'))));

  readonly event$: Observable<LoadState<EventDetail>> = combineLatest([this.id$, this.refresh$]).pipe(
    switchMap(([id]) => toLoadState(this.events.get(id))),
  );

  /**
   * Les courbes sont calculées UNE fois, quand les données arrivent (map), et non dans le template : une méthode appelée
   * dans le template s'exécute à chaque détection de changements et recréerait le graphique en boucle.
   */
  readonly window$: Observable<{ state: LoadState<EventWindow>; chart: WindowChart | null }> = combineLatest([this.id$, this.hours$, this.refresh$]).pipe(
    switchMap(([id, hours]) =>
      toLoadState(this.events.window(id, hours, hours)).pipe(
        map((state) => ({ state, chart: state.status === 'loaded' ? this.buildChart(state.data) : null })),
      ),
    ),
  );

  retry(): void {
    this.refresh$.next();
  }

  onHours(event: Event): void {
    this.hours = Number((event.target as HTMLSelectElement).value);
    this.hours$.next(this.hours);
  }

  /**
   * Prépare les courbes. Les heures non mesurées reçoivent `null` (trou) : une mesure manquante n'est jamais un zéro.
   * La courbe rouge reprend le relevé uniquement pendant l'événement.
   */
  private buildChart(window: EventWindow): WindowChart {
    const { window_start: start, window_end: end } = window.coverage.window_start ? { window_start: window.coverage.window_start, window_end: window.coverage.window_end } : window;
    const reading = alignSeries(window.points, start, end, 'hourly', (p) => p.meter_reading);
    const during = reading.labels.map((label, i) => (label >= window.event.start && label <= window.event.end ? reading.values[i] : null));
    const pick = (getter: (p: EventWindow['points'][number]) => number | null) => alignSeries(window.points, start, end, 'hourly', getter).values;
    return {
      labels: reading.labels,
      series: [
        { label: 'Relevé', data: reading.values, color: '#1f5fd1', width: 1.4 },
        { label: "Pendant l'événement", data: during, color: '#d64545', width: 3, points: true },
        { label: 'Attendu (même heure, 4 semaines)', data: pick((p) => p.expected_reading), color: '#2f8a5b', dashed: true },
        { label: 'Niveau habituel (28 jours)', data: pick((p) => p.mediane_ref), color: '#8a94a8', dashed: true },
        { label: 'Score (axe de droite)', data: pick((p) => p.score), color: '#c9741a', axis: 'right', width: 1 },
      ],
    };
  }
}
