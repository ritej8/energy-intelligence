import { NgClass, NgFor, NgIf, AsyncPipe, DatePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { NavigationEnd, Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { filter } from 'rxjs';
import { HealthService } from './core/services/health.service';
import { OverviewService } from './core/services/overview.service';
import { toLoadState } from './core/utils/load-state';

interface NavItem {
  path: string;
  label: string;
}

/** Racine de l'application : barre latérale + en-tête (export actif, état des services) + zone où s'affiche la page. */
@Component({
  // Angular 22 vérifie les composants en OnPush par défaut : un champ modifié dans un callback (subscribe) ne serait pas
  // affiché. `Eager` = le comportement classique du cours (le composant est vérifié à chaque cycle de détection).
  changeDetection: ChangeDetectionStrategy.Eager,
  selector: 'app-root',
  imports: [NgClass, NgFor, NgIf, AsyncPipe, DatePipe, RouterOutlet, RouterLink, RouterLinkActive],
  templateUrl: './app.component.html',
  styleUrl: './app.component.scss',
})
export class AppComponent {
  private readonly health = inject(HealthService);
  private readonly overview = inject(OverviewService);
  private readonly router = inject(Router);

  readonly navItems: NavItem[] = [
    { path: '/dashboard', label: 'Tableau de bord' },
    { path: '/simulations', label: 'Replay historique' },
    { path: '/events', label: 'Événements' },
    { path: '/incidents', label: 'Incidents' },
    { path: '/buildings', label: 'Bâtiments' },
    { path: '/explanations', label: 'Explications IA' },
  ];

  menuOpen = false;

  // Deux petits appels pour l'en-tête. Si l'un échoue, le reste de l'application continue de fonctionner.
  readonly health$ = toLoadState(this.health.getHealth());
  readonly overview$ = toLoadState(this.overview.getOverview());

  constructor() {
    // Sur mobile, le menu se referme quand on change de page.
    this.router.events.pipe(filter((event) => event instanceof NavigationEnd)).subscribe(() => (this.menuOpen = false));
  }

  toggleMenu(): void {
    this.menuOpen = !this.menuOpen;
  }

  statusClass(status: string): string {
    return status === 'ok' ? 'badge-ok' : status === 'error' ? 'badge-error' : 'badge-neutral';
  }

  statusText(status: string): string {
    return status === 'ok' ? 'actif' : status === 'error' ? 'erreur' : 'non configuré';
  }
}
