import { NgClass, NgIf } from '@angular/common';
import { Component, Input } from '@angular/core';

/** Carte d'indicateur (KPI). La légende rappelle le numérateur et le dénominateur : jamais un pourcentage sans base. */
@Component({
  selector: 'app-stat-card',
  imports: [NgClass, NgIf],
  template: `
    <div class="card stat" [ngClass]="'tone-' + tone" [attr.title]="hint">
      <div class="label">{{ label }}</div>
      <div class="value">{{ value }}</div>
      <div class="caption muted small" *ngIf="caption">{{ caption }}</div>
    </div>
  `,
  styles: [`
    .stat { height: 100%; border-top: 3px solid var(--border); }
    .tone-primary { border-top-color: var(--primary); }
    .tone-danger { border-top-color: var(--haute); }
    .tone-warn { border-top-color: var(--moyenne); }
    .tone-ok { border-top-color: var(--faible); }
    .label { color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: 0.03em; }
    .value { font-size: 26px; font-weight: 700; margin: 4px 0 2px; font-variant-numeric: tabular-nums; }
  `],
})
export class StatCardComponent {
  @Input() label = '';
  @Input() value = '—';
  @Input() caption: string | null = null;
  @Input() hint: string | null = null;
  @Input() tone: 'default' | 'primary' | 'danger' | 'warn' | 'ok' = 'default';
}
