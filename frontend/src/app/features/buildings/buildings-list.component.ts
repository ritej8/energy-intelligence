import { AsyncPipe, DecimalPipe, NgFor, NgIf } from '@angular/common';
import { Component, DestroyRef, inject } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormBuilder, ReactiveFormsModule } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { BehaviorSubject, catchError, debounceTime, distinctUntilChanged, map, of, tap } from 'rxjs';
import { BuildingSummary } from '../../core/models/api.models';
import { BuildingQuery, BUILDING_QUERY } from '../../core/query/buildings.query';
import { BuildingsService } from '../../core/services/buildings.service';
import { OverviewService } from '../../core/services/overview.service';
import { listViewModel } from '../../core/utils/list-view-model';
import { isEmptyPage } from '../../core/utils/load-state';
import { PageHeaderComponent } from '../../shared/components/page-header.component';
import { PaginationComponent } from '../../shared/components/pagination.component';
import { PriorityBadgeComponent } from '../../shared/components/priority-badge.component';
import { SortChange, SortHeaderComponent } from '../../shared/components/sort-header.component';
import { StateMessageComponent } from '../../shared/components/state-message.component';

/** Liste des bâtiments avec recherche (numéro commençant par...), filtres et tri. */
@Component({
  selector: 'app-buildings-list',
  imports: [AsyncPipe, NgIf, NgFor, DecimalPipe, RouterLink, ReactiveFormsModule, PageHeaderComponent, PaginationComponent, PriorityBadgeComponent, SortHeaderComponent, StateMessageComponent],
  templateUrl: './buildings-list.component.html',
})
export class BuildingsListComponent {
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly buildings = inject(BuildingsService);
  private readonly overview = inject(OverviewService);
  private readonly fb = inject(FormBuilder);
  private readonly destroyRef = inject(DestroyRef);

  private query: BuildingQuery = BUILDING_QUERY.defaults;
  private readonly refresh$ = new BehaviorSubject<void>(undefined);

  readonly isEmptyPage = isEmptyPage;
  readonly form = this.fb.nonNullable.group({ q: '', site_id: '', primary_use: '', has_events: '' });

  /** Suggestions d'usages (liste déroulante de saisie). Si l'appel échoue, la saisie libre reste possible. */
  readonly uses$ = this.overview.getByUse().pipe(
    map((byUse) => byUse.items.map((item) => item.primary_use).filter((use): use is string => use !== null)),
    catchError(() => of([] as string[])),
  );

  readonly vm$ = listViewModel(this.route, (params) => BUILDING_QUERY.parse(params), this.refresh$, (query) => this.buildings.list(query)).pipe(
    tap((vm) => {
      this.query = vm.query;
      this.form.reset({
        q: vm.query.q ?? '',
        site_id: vm.query.site_id?.toString() ?? '',
        primary_use: vm.query.primary_use ?? '',
        has_events: vm.query.has_events === null ? '' : String(vm.query.has_events),
      }, { emitEvent: false });
    }),
  );

  constructor() {
    // La recherche se lance toute seule 300 ms après la dernière frappe (debounceTime) : pas un appel par lettre.
    this.form.controls.q.valueChanges
      .pipe(debounceTime(300), distinctUntilChanged(), takeUntilDestroyed(this.destroyRef))
      .subscribe((q) => {
        if ((q.trim() || null) !== this.query.q) {
          this.go({ q: q.trim() || null, page: 1 });
        }
      });
  }

  apply(): void {
    const v = this.form.getRawValue();
    this.go({
      q: v.q.trim() || null,
      site_id: v.site_id ? Number(v.site_id) : null,
      primary_use: v.primary_use.trim() || null,
      has_events: v.has_events === '' ? null : v.has_events === 'true',
      page: 1,
    });
  }

  reset(): void {
    this.go({ q: null, site_id: null, primary_use: null, has_events: null, page: 1 });
  }

  onPage(page: number): void {
    this.go({ page });
  }

  onPageSize(pageSize: number): void {
    this.go({ page_size: pageSize, page: 1 });
  }

  onSort(change: SortChange): void {
    this.go({ sort_by: change.sortBy as BuildingQuery['sort_by'], order: change.order, page: 1 });
  }

  retry(): void {
    this.refresh$.next();
  }

  trackById(_index: number, item: BuildingSummary): number {
    return item.building_id;
  }

  private go(changes: Partial<BuildingQuery>): void {
    void this.router.navigate([], { relativeTo: this.route, queryParams: BUILDING_QUERY.serialize({ ...this.query, ...changes }) });
  }
}
