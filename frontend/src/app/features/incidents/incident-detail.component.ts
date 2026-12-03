import { AsyncPipe, DatePipe, DecimalPipe, NgFor, NgIf, PercentPipe } from '@angular/common';
import { Component, inject } from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { BehaviorSubject, combineLatest, map, switchMap } from 'rxjs';
import { IncidentsService } from '../../core/services/incidents.service';
import { toLoadState } from '../../core/utils/load-state';
import { EventsTableComponent } from '../../shared/components/events-table.component';
import { PageHeaderComponent } from '../../shared/components/page-header.component';
import { PriorityBadgeComponent } from '../../shared/components/priority-badge.component';
import { StateMessageComponent } from '../../shared/components/state-message.component';
import { StatusBadgeComponent } from '../../shared/components/status-badge.component';

/** Page /incidents/:id : résumé de l'incident, événements associés et état des explications de chacun. */
@Component({
  selector: 'app-incident-detail',
  imports: [AsyncPipe, NgIf, NgFor, DatePipe, DecimalPipe, PercentPipe, RouterLink, PageHeaderComponent, PriorityBadgeComponent, StateMessageComponent, StatusBadgeComponent, EventsTableComponent],
  templateUrl: './incident-detail.component.html',
})
export class IncidentDetailComponent {
  private readonly route = inject(ActivatedRoute);
  private readonly incidents = inject(IncidentsService);

  readonly refresh$ = new BehaviorSubject<void>(undefined);
  private readonly id$ = this.route.paramMap.pipe(map((params) => Number(params.get('id'))));

  readonly incident$ = combineLatest([this.id$, this.refresh$]).pipe(switchMap(([id]) => toLoadState(this.incidents.get(id))));

  /** Deux appels indépendants : si les explications échouent, l'incident et ses événements restent affichés. */
  readonly explanations$ = combineLatest([this.id$, this.refresh$]).pipe(switchMap(([id]) => toLoadState(this.incidents.explanations(id))));
}
