import { NgIf } from '@angular/common';
import { Component, EventEmitter, Input, Output } from '@angular/core';
import { ApiError, errorHint, errorMessage } from '../../core/http/api-error';
import { LoadState } from '../../core/utils/load-state';

/**
 * Les trois états « pas de données » d'une page : chargement, erreur (avec bouton Réessayer) et liste vide.
 * - @Input() : l'état décidé par le parent.
 * - @Output() + EventEmitter : le bouton « Réessayer » prévient le parent, qui relance l'appel.
 */
@Component({
  selector: 'app-state-message',
  imports: [NgIf],
  template: `
    <div *ngIf="isLoading" class="state muted" role="status"><span class="spinner"></span> {{ loadingText }}</div>

    <div *ngIf="currentError as error" class="notice notice-error" role="alert">
      <strong>{{ message(error) }}</strong>
      <div class="small" *ngIf="hint">{{ hint }}</div>
      <button type="button" class="btn btn-small retry" (click)="retry.emit()">Réessayer</button>
    </div>

    <div *ngIf="empty && !isLoading && !currentError" class="state muted">{{ emptyText }}</div>
  `,
  styles: [`
    .state { padding: 24px 8px; text-align: center; }
    .retry { margin-top: 8px; }
    .spinner { display: inline-block; width: 14px; height: 14px; border: 2px solid var(--border); border-top-color: var(--primary); border-radius: 50%; vertical-align: -2px; animation: spin 0.8s linear infinite; }
    @keyframes spin { to { transform: rotate(360deg); } }
  `],
})
export class StateMessageComponent {
  /** Soit un LoadState complet (le plus pratique)... */
  @Input() state: LoadState<unknown> | null = null;
  /** ... soit les valeurs séparées. */
  @Input() loading = false;
  @Input() error: ApiError | null = null;
  @Input() empty = false;
  @Input() loadingText = 'Chargement…';
  @Input() emptyText = 'Aucun résultat.';
  @Output() retry = new EventEmitter<void>();

  message(error: ApiError): string {
    return errorMessage(error);
  }

  get isLoading(): boolean {
    return this.loading || this.state?.status === 'loading';
  }

  get currentError(): ApiError | null {
    return this.error ?? (this.state?.status === 'error' ? this.state.error : null);
  }

  get hint(): string | null {
    const error = this.currentError;
    return error ? errorHint(error) : null;
  }
}
