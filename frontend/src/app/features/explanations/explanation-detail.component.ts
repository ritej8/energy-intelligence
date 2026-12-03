import { AsyncPipe, NgIf } from '@angular/common';
import { Component, inject } from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { BehaviorSubject, combineLatest, map, switchMap } from 'rxjs';
import { ExplanationsService } from '../../core/services/explanations.service';
import { toLoadState } from '../../core/utils/load-state';
import { PageHeaderComponent } from '../../shared/components/page-header.component';
import { StateMessageComponent } from '../../shared/components/state-message.component';
import { ExplanationViewComponent } from './explanation-view.component';

/** Page /explanations/:id : une explication enregistrée, avec ses sources. */
@Component({
  selector: 'app-explanation-detail',
  imports: [AsyncPipe, NgIf, RouterLink, PageHeaderComponent, StateMessageComponent, ExplanationViewComponent],
  template: `
    <div class="page stack">
      <ng-container *ngIf="state$ | async as state">
        <app-page-header [title]="'Explication n° ' + id" subtitle="Texte généré, alertes de vérification et sources documentaires.">
          <a *ngIf="state.status === 'loaded'" class="btn" [routerLink]="['/events', state.data.event_id]">Voir l'événement #{{ state.data.event_id }}</a>
          <a class="btn" routerLink="/explanations">← Liste</a>
        </app-page-header>
        <section class="card">
          <app-state-message [state]="state" (retry)="refresh$.next()"></app-state-message>
          <app-explanation-view *ngIf="state.status === 'loaded'" [explanation]="state.data"></app-explanation-view>
        </section>
      </ng-container>
    </div>
  `,
})
export class ExplanationDetailComponent {
  private readonly route = inject(ActivatedRoute);
  private readonly explanations = inject(ExplanationsService);

  id = 0;
  readonly refresh$ = new BehaviorSubject<void>(undefined);

  /** L'identifiant vient de l'URL (/explanations/:id) ; si on navigue vers une autre explication, le flux se relance seul. */
  readonly state$ = combineLatest([this.route.paramMap, this.refresh$]).pipe(
    map(([params]) => Number(params.get('id'))),
    switchMap((id) => {
      this.id = id;
      return toLoadState(this.explanations.get(id));
    }),
  );
}
