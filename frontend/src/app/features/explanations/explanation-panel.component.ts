import { NgIf } from '@angular/common';
import { ChangeDetectorRef, Component, Input, OnChanges, OnDestroy, inject } from '@angular/core';
import { Subscription } from 'rxjs';
import { ApiError, errorMessage, toApiError } from '../../core/http/api-error';
import { ExplanationOut } from '../../core/models/api.models';
import { ExplanationsService } from '../../core/services/explanations.service';
import { LoadState, toLoadState } from '../../core/utils/load-state';
import { StateMessageComponent } from '../../shared/components/state-message.component';
import { ExplanationViewComponent } from './explanation-view.component';

/**
 * Panneau « Explication IA » d'un événement. Composant « intelligent » : il charge l'explication enregistrée (GET),
 * et permet d'en générer une (POST, jusqu'à une minute). Cycle de vie :
 * - ngOnChanges : l'@Input eventId change -> on recharge ;
 * - ngOnDestroy : on se désabonne des appels en cours.
 */
@Component({
  selector: 'app-explanation-panel',
  imports: [NgIf, StateMessageComponent, ExplanationViewComponent],
  template: `
    <div class="card-head">
      <div>
        <h2>Explication par IA</h2>
        <p class="muted small">Explique l'événement à partir de sa preuve ; ne modifie ni le score ni la priorité.</p>
      </div>
      <div class="row" *ngIf="state.status === 'loaded'">
        <button type="button" class="btn btn-primary" *ngIf="!hasExplanation" [disabled]="generating" (click)="generate(false)">
          {{ failed ? 'Réessayer' : "Générer l'explication" }}
        </button>
        <button type="button" class="btn btn-small" *ngIf="hasExplanation" [disabled]="generating" (click)="generate(true)" title="Génère une nouvelle explication qui remplace la précédente">
          Régénérer
        </button>
      </div>
    </div>

    <app-state-message [state]="state" loadingText="Chargement de l'explication…" (retry)="load()"></app-state-message>

    <div *ngIf="generating" class="notice notice-info" role="status">
      Génération en cours… cela peut durer jusqu'à une minute. Vous pouvez continuer à consulter l'événement.
    </div>

    <div *ngIf="generateError" class="notice notice-error" role="alert">
      <strong>{{ message(generateError) }}</strong>
      <div class="small" *ngIf="generateError.code === 'llm_not_configured'">
        Les explications déjà générées restent consultables ; seule la génération est indisponible.
      </div>
    </div>

    <app-explanation-view *ngIf="state.status === 'loaded'" [explanation]="state.data"></app-explanation-view>
  `,
})
export class ExplanationPanelComponent implements OnChanges, OnDestroy {
  @Input({ required: true }) eventId!: number;

  state: LoadState<ExplanationOut> = { status: 'loading' };
  generating = false;
  generateError: ApiError | null = null;

  private loadSubscription?: Subscription;
  private generateSubscription?: Subscription;

  private readonly explanations = inject(ExplanationsService);
  /**
   * Angular 22 vérifie les composants en OnPush par défaut : un champ modifié dans un callback (subscribe) n'est affiché que
   * si on le demande. markForCheck() marque ce composant ET ses parents « à vérifier » au prochain cycle.
   */
  private readonly changeDetector = inject(ChangeDetectorRef);

  ngOnChanges(): void {
    this.generateError = null;
    this.load();
  }

  ngOnDestroy(): void {
    this.loadSubscription?.unsubscribe();
    this.generateSubscription?.unsubscribe();
  }

  message(error: ApiError): string {
    return errorMessage(error);
  }

  get hasExplanation(): boolean {
    return this.state.status === 'loaded' && (this.state.data.status === 'ok' || this.state.data.status === 'ok_with_issues');
  }

  get failed(): boolean {
    return this.state.status === 'loaded' && (this.state.data.status === 'provider_error' || this.state.data.status === 'validation_error');
  }

  load(): void {
    this.loadSubscription?.unsubscribe();
    this.loadSubscription = toLoadState(this.explanations.forEvent(this.eventId)).subscribe((state) => {
      this.state = state;
      this.changeDetector.markForCheck();
    });
  }

  generate(force: boolean): void {
    this.generating = true;
    this.generateError = null;
    this.generateSubscription?.unsubscribe();
    this.generateSubscription = this.explanations.generate(this.eventId, 'fr', force).subscribe({
      // 200 : le corps contient le statut (ok, provider_error...) : on l'affiche tel quel.
      next: (explanation) => {
        this.state = { status: 'loaded', data: explanation };
        this.generating = false;
        this.changeDetector.markForCheck();
      },
      // 503 llm_not_configured, 404, réseau... : message sous le bouton, l'explication déjà affichée reste visible.
      error: (error: unknown) => {
        this.generateError = toApiError(error);
        this.generating = false;
        this.changeDetector.markForCheck();
      },
    });
  }
}
