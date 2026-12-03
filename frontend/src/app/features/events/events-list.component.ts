import { AsyncPipe, DecimalPipe, NgIf } from '@angular/common';
import { Component, inject } from '@angular/core';
import { ActivatedRoute, Router } from '@angular/router';
import { BehaviorSubject, tap } from 'rxjs';
import { EventQuery, EVENT_QUERY } from '../../core/query/events.query';
import { EventsService } from '../../core/services/events.service';
import { isEmptyPage } from '../../core/utils/load-state';
import { listViewModel } from '../../core/utils/list-view-model';
import { EventsTableComponent } from '../../shared/components/events-table.component';
import { PageHeaderComponent } from '../../shared/components/page-header.component';
import { PaginationComponent } from '../../shared/components/pagination.component';
import { SortChange } from '../../shared/components/sort-header.component';
import { StateMessageComponent } from '../../shared/components/state-message.component';
import { EventFiltersComponent } from './event-filters.component';

/** Page « Événements » : filtres + tableau trié + pagination. Les filtres vivent dans l'URL. */
@Component({
  selector: 'app-events-list',
  imports: [AsyncPipe, NgIf, DecimalPipe, PageHeaderComponent, EventFiltersComponent, EventsTableComponent, PaginationComponent, StateMessageComponent],
  templateUrl: './events-list.component.html',
})
export class EventsListComponent {
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly events = inject(EventsService);

  private query: EventQuery = EVENT_QUERY.defaults;
  private readonly refresh$ = new BehaviorSubject<void>(undefined);

  readonly isEmptyPage = isEmptyPage;
  readonly vm$ = listViewModel(this.route, (params) => EVENT_QUERY.parse(params), this.refresh$, (query) => this.events.list(query)).pipe(
    tap((vm) => (this.query = vm.query)),
  );

  /** Un changement de filtre ramène toujours à la page 1. */
  onFilters(filters: Partial<EventQuery>): void {
    this.go({ ...filters, page: 1 });
  }

  onPage(page: number): void {
    this.go({ page });
  }

  onPageSize(pageSize: number): void {
    this.go({ page_size: pageSize, page: 1 });
  }

  onSort(change: SortChange): void {
    this.go({ sort_by: change.sortBy as EventQuery['sort_by'], order: change.order, page: 1 });
  }

  retry(): void {
    this.refresh$.next();
  }

  private go(changes: Partial<EventQuery>): void {
    void this.router.navigate([], { relativeTo: this.route, queryParams: EVENT_QUERY.serialize({ ...this.query, ...changes }) });
  }
}
