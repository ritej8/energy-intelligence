import { AsyncPipe, DatePipe, NgFor, NgIf } from '@angular/common';
import { Component, inject } from '@angular/core';
import { FormBuilder, ReactiveFormsModule } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { BehaviorSubject, tap } from 'rxjs';
import { ExplanationSummary } from '../../core/models/api.models';
import { Language, PRIORITIES, Priority, STATUS_LABELS } from '../../core/models/labels';
import { ExplanationQuery, EXPLANATION_QUERY, StoredStatus } from '../../core/query/explanations.query';
import { ExplanationsService } from '../../core/services/explanations.service';
import { isEmptyPage } from '../../core/utils/load-state';
import { listViewModel } from '../../core/utils/list-view-model';
import { PageHeaderComponent } from '../../shared/components/page-header.component';
import { PaginationComponent } from '../../shared/components/pagination.component';
import { PriorityBadgeComponent } from '../../shared/components/priority-badge.component';
import { SortChange, SortHeaderComponent } from '../../shared/components/sort-header.component';
import { StateMessageComponent } from '../../shared/components/state-message.component';
import { StatusBadgeComponent } from '../../shared/components/status-badge.component';

/** Liste des explications ENREGISTRÉES. Elle ne déclenche jamais le LLM : elle fonctionne même si Gemini ou le RAG sont indisponibles. */
@Component({
  selector: 'app-explanations-list',
  imports: [AsyncPipe, NgIf, NgFor, DatePipe, RouterLink, ReactiveFormsModule, PageHeaderComponent, PaginationComponent, PriorityBadgeComponent, SortHeaderComponent, StateMessageComponent, StatusBadgeComponent],
  templateUrl: './explanations-list.component.html',
})
export class ExplanationsListComponent {
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly explanations = inject(ExplanationsService);
  private readonly fb = inject(FormBuilder);

  private query: ExplanationQuery = EXPLANATION_QUERY.defaults;
  private readonly refresh$ = new BehaviorSubject<void>(undefined);

  readonly priorities = PRIORITIES;
  readonly statuses = (Object.keys(STATUS_LABELS) as (keyof typeof STATUS_LABELS)[]).filter((s): s is StoredStatus => s !== 'not_generated');
  readonly statusLabels = STATUS_LABELS;
  readonly isEmptyPage = isEmptyPage;

  readonly form = this.fb.nonNullable.group({ status: '', priority: '', language: '', event_id: '' });

  readonly vm$ = listViewModel(this.route, (params) => EXPLANATION_QUERY.parse(params), this.refresh$, (query) => this.explanations.list(query)).pipe(
    tap((vm) => {
      this.query = vm.query;
      this.form.reset({
        status: vm.query.status[0] ?? '',
        priority: vm.query.priority[0] ?? '',
        language: vm.query.language ?? '',
        event_id: vm.query.event_id?.toString() ?? '',
      });
    }),
  );

  apply(): void {
    const v = this.form.getRawValue();
    this.go({
      status: v.status ? [v.status as StoredStatus] : [],
      priority: v.priority ? [v.priority as Priority] : [],
      language: (v.language || null) as Language | null,
      event_id: v.event_id ? Number(v.event_id) : null,
      page: 1,
    });
  }

  reset(): void {
    this.go({ status: [], priority: [], language: null, event_id: null, page: 1 });
  }

  onPage(page: number): void {
    this.go({ page });
  }

  onPageSize(pageSize: number): void {
    this.go({ page_size: pageSize, page: 1 });
  }

  onSort(change: SortChange): void {
    this.go({ sort_by: change.sortBy as ExplanationQuery['sort_by'], order: change.order, page: 1 });
  }

  retry(): void {
    this.refresh$.next();
  }

  trackById(_index: number, item: ExplanationSummary): number | null {
    return item.explanation_id;
  }

  private go(changes: Partial<ExplanationQuery>): void {
    void this.router.navigate([], { relativeTo: this.route, queryParams: EXPLANATION_QUERY.serialize({ ...this.query, ...changes }) });
  }
}
