import { DatePipe, DecimalPipe, NgClass, NgFor, NgIf, PercentPipe } from '@angular/common';
import { Component, EventEmitter, Input, Output } from '@angular/core';
import { RouterLink } from '@angular/router';
import { IncidentSummary } from '../../core/models/api.models';
import { SortOrder } from '../../core/models/labels';
import { PriorityBadgeComponent } from './priority-badge.component';
import { ScoreBarComponent } from './score-bar.component';
import { SortChange, SortHeaderComponent } from './sort-header.component';

/** Tableau d'incidents réutilisable (tableau de bord et page Incidents). Même principe que EventsTableComponent. */
@Component({
  selector: 'app-incidents-table',
  imports: [NgFor, NgIf, NgClass, DatePipe, DecimalPipe, PercentPipe, RouterLink, PriorityBadgeComponent, ScoreBarComponent, SortHeaderComponent],
  template: `
    <div class="table-wrap">
      <table class="data">
        <thead>
          <tr>
            <th>N°</th>
            <th app-sort-header label="Début" field="start" [enabled]="sortable" [sortBy]="sortBy" [order]="order" (sortChange)="sortChange.emit($event)"></th>
            <th>Site</th>
            <th app-sort-header class="num" label="Durée (h)" field="duration_hours" [enabled]="sortable" [sortBy]="sortBy" [order]="order" (sortChange)="sortChange.emit($event)"></th>
            <th class="num">Événements</th>
            <th app-sort-header class="num" label="Bâtiments" field="n_buildings" [enabled]="sortable" [sortBy]="sortBy" [order]="order" (sortChange)="sortChange.emit($event)"></th>
            <th class="num" title="Part des bâtiments d'entraînement du site touchés">Part du site</th>
            <th>Score max</th>
            <th app-sort-header label="Priorité" field="priority" [enabled]="sortable" [sortBy]="sortBy" [order]="order" (sortChange)="sortChange.emit($event)"></th>
            <th>Catégorie principale</th>
          </tr>
        </thead>
        <tbody>
          <tr *ngFor="let incident of incidents; trackBy: trackById" [ngClass]="'row-' + incident.priority">
            <td><a [routerLink]="['/incidents', incident.id]">#{{ incident.id }}</a></td>
            <td class="nowrap">{{ incident.start | date: 'dd/MM/yyyy HH:mm' }}</td>
            <td>{{ incident.site_id }}</td>
            <td class="num">{{ incident.duration_hours | number: '1.0-1' }}</td>
            <td class="num">{{ incident.n_events }}</td>
            <td class="num">{{ incident.n_buildings }}</td>
            <td class="num">{{ incident.site_share_affected === null ? '—' : (incident.site_share_affected | percent: '1.0-0') }}</td>
            <td>
              <app-score-bar *ngIf="incident.max_score !== null" [value]="incident.max_score"></app-score-bar>
              <span *ngIf="incident.max_score === null" class="muted">—</span>
            </td>
            <td class="nowrap">
              <app-priority-badge [level]="incident.priority"></app-priority-badge>
              <span class="muted small"> {{ incident.priority_points }} pts</span>
            </td>
            <td class="small">{{ incident.main_category }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  `,
})
export class IncidentsTableComponent {
  @Input() incidents: IncidentSummary[] = [];
  @Input() sortable = false;
  @Input() sortBy: string | null = null;
  @Input() order: SortOrder = 'desc';
  @Output() sortChange = new EventEmitter<SortChange>();

  trackById(_index: number, incident: IncidentSummary): number {
    return incident.id;
  }
}
