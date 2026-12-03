import { Component } from '@angular/core';
import { RouterLink } from '@angular/router';

@Component({
  selector: 'app-not-found',
  imports: [RouterLink],
  template: `
    <div class="page">
      <h1>Page introuvable</h1>
      <p class="muted">Cette adresse n'existe pas. <a routerLink="/dashboard">Retour au tableau de bord</a></p>
    </div>
  `,
})
export class NotFoundComponent {}
