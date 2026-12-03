import { NgClass } from '@angular/common';
import { Component, Input } from '@angular/core';
import { ExplanationStatus, STATUS_LABELS } from '../../core/models/labels';

/** Badge du statut d'une explication (générée, en échec, non générée...). */
@Component({
  selector: 'app-status-badge',
  imports: [NgClass],
  template: `<span class="badge" [ngClass]="cssClass">{{ label }}</span>`,
})
export class StatusBadgeComponent {
  @Input() status: ExplanationStatus = 'not_generated';

  get label(): string {
    return STATUS_LABELS[this.status];
  }

  get cssClass(): string {
    switch (this.status) {
      case 'ok': return 'badge-ok';
      case 'ok_with_issues': return 'badge-warn';
      case 'provider_error':
      case 'validation_error': return 'badge-error';
      default: return 'badge-neutral';
    }
  }
}
