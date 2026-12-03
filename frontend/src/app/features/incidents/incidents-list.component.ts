import { AsyncPipe, DecimalPipe, NgIf } from '@angular/common';
import { Component, inject } from '@angular/core';
import { ActivatedRoute, Router } from '@angular/router';
import { BehaviorSubject, tap } from 'rxjs';
import { IncidentQuery, INCIDENT_QUERY } from '../../core/query/incidents.query';
import { IncidentsService } from '../../core/services/incidents.service';
import { isEmptyPage } from '../../core/utils/load-state';
import { listViewModel } from '../../core/utils/list-view-model';
import { IncidentsTableComponent } from '../../shared/components/incidents-table.component';
import { PageHeaderComponent } from '../../shared/components/page-header.component';
import { PaginationComponent } from '../../shared/components/pagination.component';
import { SortChange } from '../../shared/components/sort-header.component';
import { StateMessageComponent } from '../../shared/components/state-message.component';
import { IncidentFiltersComponent } from './incident-filters.component';

/** Page « Incidents » : un incident regroupe les événements simultanés d'un même site (une alerte, pas dix). */
@Component({
  selector: 'app-incidents-list',
  imports: [AsyncPipe, NgIf, DecimalPipe, PageHeaderComponent, IncidentFiltersComponent, IncidentsTableComponent, PaginationComponent, StateMessageComponent],
  template: `
    <div class="page stack">
      <app-page-header title="Incidents" subtitle="Événements simultanés d'un même site, regroupés en une seule alerte."></app-page-header>

      <ng-container *ngIf="vm$ | async as vm">
        <app-incident-filters [query]="vm.query" (filtersChange)="onFilters($event)"></app-incident-filters>

        <section class="card">
          <div class="card-head" *ngIf="vm.load.status === 'loaded'">
            <h2>{{ vm.load.data.total | number }} incident(s)</h2>
          </div>
          <app-state-message [state]="vm.load" [empty]="isEmptyPage(vm.load)" emptyText="Aucun incident ne correspond à ces filtres." (retry)="retry()"></app-state-message>

          <ng-container *ngIf="vm.load.status === 'loaded' && vm.load.data.items.length > 0">
            <app-incidents-table [incidents]="vm.load.data.items" [sortable]="true" [sortBy]="vm.query.sort_by" [order]="vm.query.order" (sortChange)="onSort($event)"></app-incidents-table>
            <app-pagination [page]="vm.query.page" [pageSize]="vm.query.page_size" [total]="vm.load.data.total" (pageChange)="onPage($event)" (pageSizeChange)="onPageSize($event)"></app-pagination>
          </ng-container>
        </section>
      </ng-container>
    </div>
  `,
})
export class IncidentsListComponent {
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly incidents = inject(IncidentsService);

  private query: IncidentQuery = INCIDENT_QUERY.defaults;
  private readonly refresh$ = new BehaviorSubject<void>(undefined);

  readonly isEmptyPage = isEmptyPage;
  readonly vm$ = listViewModel(this.route, (params) => INCIDENT_QUERY.parse(params), this.refresh$, (query) => this.incidents.list(query)).pipe(
    tap((vm) => (this.query = vm.query)),
  );

  onFilters(filters: Partial<IncidentQuery>): void {
    this.go({ ...filters, page: 1 });
  }

  onPage(page: number): void {
    this.go({ page });
  }

  onPageSize(pageSize: number): void {
    this.go({ page_size: pageSize, page: 1 });
  }

  onSort(change: SortChange): void {
    this.go({ sort_by: change.sortBy as IncidentQuery['sort_by'], order: change.order, page: 1 });
  }

  retry(): void {
    this.refresh$.next();
  }

  private go(changes: Partial<IncidentQuery>): void {
    void this.router.navigate([], { relativeTo: this.route, queryParams: INCIDENT_QUERY.serialize({ ...this.query, ...changes }) });
  }
}
