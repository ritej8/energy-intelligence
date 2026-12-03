import { DecimalPipe, NgStyle } from '@angular/common';
import { Component, Input } from '@angular/core';

/** Petite barre horizontale pour un score entre 0 et 1 (valeur de l'API, jamais recalculée). [ngStyle] règle la largeur. */
@Component({
  selector: 'app-score-bar',
  imports: [NgStyle, DecimalPipe],
  template: `
    <span class="bar" title="Score du détecteur (0 à 1)">
      <span class="fill" [ngStyle]="{ width: width + '%' }"></span>
    </span>
    <span class="value">{{ value | number: '1.2-2' }}</span>
  `,
  styles: [`
    :host { display: inline-flex; align-items: center; gap: 8px; }
    .bar { width: 56px; height: 7px; background: #e6eaf2; border-radius: 4px; overflow: hidden; display: inline-block; }
    .fill { display: block; height: 100%; background: var(--primary); }
    .value { font-variant-numeric: tabular-nums; }
  `],
})
export class ScoreBarComponent {
  @Input() value = 0;

  get width(): number {
    return Math.max(0, Math.min(100, this.value * 100));
  }
}
