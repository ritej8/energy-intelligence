import { NgClass, NgIf } from '@angular/common';
import { Component, Input } from '@angular/core';
import { Priority } from '../../core/models/labels';

/**
 * Badge de priorité réutilisable.
 * - @Input() : le parent PASSE la valeur (renvoyée par l'API : Angular n'invente jamais une priorité).
 * - [ngClass] : applique la classe CSS correspondant à la valeur (badge-haute, badge-moyenne, badge-faible).
 * - *ngIf : n'affiche rien si la valeur est absente.
 */
@Component({
  selector: 'app-priority-badge',
  imports: [NgClass, NgIf],
  template: `<span *ngIf="level" class="badge" [ngClass]="'badge-' + level">{{ level }}</span>`,
})
export class PriorityBadgeComponent {
  @Input() level: Priority | null = null;
}
