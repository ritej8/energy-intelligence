import { NgIf } from '@angular/common';
import { Component, Input } from '@angular/core';

/** En-tête de page : titre, sous-titre, et un emplacement (<ng-content>) pour des boutons ou des liens. */
@Component({
  selector: 'app-page-header',
  imports: [NgIf],
  template: `
    <header class="head">
      <div>
        <h1>{{ title }}</h1>
        <p class="muted" *ngIf="subtitle">{{ subtitle }}</p>
      </div>
      <div class="actions"><ng-content></ng-content></div>
    </header>
  `,
  styles: [`
    .head { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; margin-bottom: 18px; flex-wrap: wrap; }
    p { margin: 4px 0 0; }
    .actions { display: flex; gap: 8px; align-items: center; }
  `],
})
export class PageHeaderComponent {
  @Input() title = '';
  @Input() subtitle: string | null = null;
}
