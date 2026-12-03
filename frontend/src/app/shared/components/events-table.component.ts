import { DatePipe, DecimalPipe, NgClass, NgFor, NgIf } from '@angular/common';
import { Component, EventEmitter, Input, Output } from '@angular/core';
import { RouterLink } from '@angular/router';
import { EventSummary } from '../../core/models/api.models';
import { SortOrder } from '../../core/models/labels';
import { PriorityBadgeComponent } from './priority-badge.component';
import { ScoreBarComponent } from './score-bar.component';
import { SortChange, SortHeaderComponent } from './sort-header.component';

/**
 * Tableau d'événements réutilisable : tableau de bord (version compacte), page Événements, page Bâtiment, page Incident.
 * Il ne charge rien lui-même : le parent lui PASSE les lignes (@Input) et reçoit le tri demandé (@Output).
 */
@Component({
  selector: 'app-events-table',
  imports: [NgFor, NgIf, NgClass, DatePipe, DecimalPipe, RouterLink, PriorityBadgeComponent, ScoreBarComponent, SortHeaderComponent],
  template: `
    <div class="table-wrap">
      <table class="data">
        <thead>
          <tr>
            <th>N°</th>
            <th app-sort-header label="Début" field="start" [enabled]="sortable" [sortBy]="sortBy" [order]="order" (sortChange)="sortChange.emit($event)"></th>
            <th *ngIf="!hideBuilding">Bâtiment</th>
            <th *ngIf="!compact">Site</th>
            <th app-sort-header class="num" label="Durée (h)" field="duration_hours" [enabled]="sortable" [sortBy]="sortBy" [order]="order" (sortChange)="sortChange.emit($event)"></th>
            <th app-sort-header label="Priorité" field="priority" [enabled]="sortable" [sortBy]="sortBy" [order]="order" (sortChange)="sortChange.emit($event)"></th>
            <th app-sort-header label="Score max" field="max_score" [enabled]="sortable" [sortBy]="sortBy" [order]="order" (sortChange)="sortChange.emit($event)"></th>
            <th>Forme</th>
            <th *ngIf="!compact">Portée</th>
            <th *ngIf="!compact">Moment</th>
            <th *ngIf="!compact" title="Une explication existe-t-elle ?">Expl.</th>
          </tr>
        </thead>
        <tbody>
          <tr *ngFor="let event of events; trackBy: trackById" [ngClass]="'row-' + event.priority">
            <td><a [routerLink]="['/events', event.id]">#{{ event.id }}</a></td>
            <td class="nowrap">{{ event.start | date: 'dd/MM/yyyy HH:mm' }}</td>
            <td *ngIf="!hideBuilding"><a [routerLink]="['/buildings', event.building_id]">{{ event.building_id }}</a></td>
            <td *ngIf="!compact">{{ event.site_id }}</td>
            <td class="num">{{ event.duration_hours | number: '1.0-1' }}</td>
            <td class="nowrap">
              <app-priority-badge [level]="event.priority"></app-priority-badge>
              <span class="muted small"> {{ event.priority_points }} pts</span>
            </td>
            <td><app-score-bar [value]="event.max_score"></app-score-bar></td>
            <td>{{ event.cat_forme }}</td>
            <td *ngIf="!compact">{{ event.cat_portee }}</td>
            <td *ngIf="!compact">{{ event.cat_moment }}</td>
            <td *ngIf="!compact"><span *ngIf="event.has_explanation" class="badge badge-ok">oui</span><span *ngIf="!event.has_explanation" class="muted">—</span></td>
          </tr>
        </tbody>
      </table>
    </div>
  `,
})
export class EventsTableComponent {
  @Input() events: EventSummary[] = [];
  @Input() sortable = false;
  @Input() compact = false;
  /** Masque la colonne Bâtiment (inutile sur la fiche d'un bâtiment : tous les événements sont les siens). */
  @Input() hideBuilding = false;
  @Input() sortBy: string | null = null;
  @Input() order: SortOrder = 'desc';
  @Output() sortChange = new EventEmitter<SortChange>();

  trackById(_index: number, event: EventSummary): number {
    return event.id;
  }
}
