import { Routes } from '@angular/router';

/**
 * Routes de l'application. `loadComponent` charge chaque page à la demande (lazy loading) :
 * le premier chargement est plus léger. Le paramètre `:id` est lu dans la page avec ActivatedRoute.
 */
export const routes: Routes = [
  { path: '', pathMatch: 'full', redirectTo: 'dashboard' },
  {
    path: 'dashboard',
    title: 'Tableau de bord · EnergyGuard',
    loadComponent: () => import('./features/dashboard/dashboard.component').then((m) => m.DashboardComponent),
  },
  {
    path: 'simulations',
    title: 'Replay historique · EnergyGuard',
    loadComponent: () => import('./features/simulations/simulations.component').then((m) => m.SimulationsComponent),
  },
  {
    path: 'events',
    title: 'Événements · EnergyGuard',
    loadComponent: () => import('./features/events/events-list.component').then((m) => m.EventsListComponent),
  },
  {
    path: 'events/:id',
    title: "Détail d'un événement · EnergyGuard",
    loadComponent: () => import('./features/events/event-detail.component').then((m) => m.EventDetailComponent),
  },
  {
    path: 'incidents',
    title: 'Incidents · EnergyGuard',
    loadComponent: () => import('./features/incidents/incidents-list.component').then((m) => m.IncidentsListComponent),
  },
  {
    path: 'incidents/:id',
    title: "Détail d'un incident · EnergyGuard",
    loadComponent: () => import('./features/incidents/incident-detail.component').then((m) => m.IncidentDetailComponent),
  },
  {
    path: 'buildings',
    title: 'Bâtiments · EnergyGuard',
    loadComponent: () => import('./features/buildings/buildings-list.component').then((m) => m.BuildingsListComponent),
  },
  {
    path: 'buildings/:id',
    title: "Détail d'un bâtiment · EnergyGuard",
    loadComponent: () => import('./features/buildings/building-detail.component').then((m) => m.BuildingDetailComponent),
  },
  {
    path: 'explanations',
    title: 'Explications IA · EnergyGuard',
    loadComponent: () => import('./features/explanations/explanations-list.component').then((m) => m.ExplanationsListComponent),
  },
  {
    path: 'explanations/:id',
    title: "Détail d'une explication · EnergyGuard",
    loadComponent: () => import('./features/explanations/explanation-detail.component').then((m) => m.ExplanationDetailComponent),
  },
  {
    path: '**',
    title: 'Page introuvable · EnergyGuard',
    loadComponent: () => import('./features/not-found.component').then((m) => m.NotFoundComponent),
  },
];
