import { NgFor, NgIf } from '@angular/common';
import { Component, EventEmitter, Input, Output } from '@angular/core';

/** Pagination réutilisable. Le parent fournit page, taille et total (@Input) et reçoit les changements (@Output). */
@Component({
  selector: 'app-pagination',
  imports: [NgFor, NgIf],
  template: `
    <nav class="pager" *ngIf="total > 0" aria-label="Pagination">
      <span class="muted small">{{ firstItem }}–{{ lastItem }} sur {{ total }}</span>
      <span class="spacer"></span>
      <label class="small muted">Lignes
        <select class="control" (change)="onPageSize($event)">
          <option *ngFor="let size of pageSizes" [value]="size" [selected]="size === pageSize">{{ size }}</option>
        </select>
      </label>
      <button type="button" class="btn btn-small" [disabled]="page <= 1" (click)="pageChange.emit(page - 1)">‹ Précédent</button>
      <span class="small">Page {{ page }} / {{ totalPages }}</span>
      <button type="button" class="btn btn-small" [disabled]="page >= totalPages" (click)="pageChange.emit(page + 1)">Suivant ›</button>
    </nav>
  `,
  styles: [`
    .pager { display: flex; align-items: center; gap: 10px; padding-top: 12px; flex-wrap: wrap; }
    .spacer { flex: 1; }
  `],
})
export class PaginationComponent {
  @Input() page = 1;
  @Input() pageSize = 25;
  @Input() total = 0;
  @Input() pageSizes: number[] = [25, 50, 100];
  @Output() pageChange = new EventEmitter<number>();
  @Output() pageSizeChange = new EventEmitter<number>();

  get totalPages(): number {
    return Math.max(1, Math.ceil(this.total / this.pageSize));
  }

  get firstItem(): number {
    return this.total === 0 ? 0 : (this.page - 1) * this.pageSize + 1;
  }

  get lastItem(): number {
    return Math.min(this.total, this.page * this.pageSize);
  }

  onPageSize(event: Event): void {
    this.pageSizeChange.emit(Number((event.target as HTMLSelectElement).value));
  }
}
