import { NgIf } from '@angular/common';
import { Component, EventEmitter, Input, Output } from '@angular/core';
import { SortOrder } from '../../core/models/labels';

export interface SortChange {
  sortBy: string;
  order: SortOrder;
}

/**
 * En-tête de colonne triable. S'utilise comme attribut sur un <th> : <th app-sort-header field="start" ...>.
 * Un clic sur la colonne déjà triée inverse l'ordre ; sur une autre colonne, tri décroissant d'abord.
 */
@Component({
  selector: 'th[app-sort-header]',
  imports: [NgIf],
  template: `
    <button *ngIf="enabled; else plain" type="button" class="head" (click)="toggle()" [attr.aria-label]="'Trier par ' + label">
      {{ label }}<span class="arrow" *ngIf="active">{{ order === 'asc' ? '▲' : '▼' }}</span>
    </button>
    <ng-template #plain>{{ label }}</ng-template>
  `,
  styles: [`
    .head { font: inherit; text-transform: inherit; letter-spacing: inherit; color: inherit; background: none; border: 0; padding: 0; cursor: pointer; }
    .head:hover { color: var(--text); }
    .arrow { margin-left: 4px; font-size: 10px; }
  `],
})
export class SortHeaderComponent {
  @Input() label = '';
  @Input() field = '';
  @Input() sortBy: string | null = null;
  @Input() order: SortOrder = 'desc';
  /** false : simple titre de colonne (tableau non triable, par exemple sous un autre tableau). */
  @Input() enabled = true;
  @Output() sortChange = new EventEmitter<SortChange>();

  get active(): boolean {
    return this.sortBy === this.field;
  }

  toggle(): void {
    const order: SortOrder = this.active ? (this.order === 'asc' ? 'desc' : 'asc') : 'desc';
    this.sortChange.emit({ sortBy: this.field, order });
  }
}
