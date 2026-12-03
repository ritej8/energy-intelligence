# EnergyGuard — interface Angular

Tableau de bord Angular 22 branché sur l'API FastAPI du projet (aucune donnée simulée). Il affiche l'export actif de la Phase 3 :
indicateurs, événements, incidents, bâtiments (séries de consommation) et explications IA avec leurs sources.

## Lancer

```powershell
# 1) le backend (à la racine du projet)
docker compose up -d db
alembic upgrade head            # une fois ; puis l'import des données Phase 3
uvicorn backend.app.main:app --reload       # http://localhost:8000

# 2) le frontend (dossier frontend)
cd frontend
npm install                     # une fois
npm start                       # http://localhost:4200  (/api est redirigé vers localhost:8000, voir proxy.conf.json)
```
Autres commandes : `npm run build` (production, dossier `dist/`), `npm test` (tests unitaires, sans navigateur).

Test de contrat contre la vraie API (compare chaque réponse JSON aux interfaces TypeScript) :
`$env:API_URL = "http://localhost:8000/api/v1"; npm test` (PowerShell). Sans `API_URL`, ces 7 tests sont ignorés.

## Pages et endpoints utilisés

| Page | Route | Endpoints |
|---|---|---|
| Tableau de bord | `/dashboard` | `GET /overview`, `/overview/timeline?bucket=`, `/overview/by-use`, `/events`, `/incidents` |
| Événements | `/events`, `/events/:id` | `GET /events` (filtres, tri, pagination), `/events/{id}`, `/events/{id}/window` |
| Incidents | `/incidents`, `/incidents/:id` | `GET /incidents`, `/incidents/{id}`, `/incidents/{id}/explanations` |
| Bâtiments | `/buildings`, `/buildings/:id` | `GET /buildings` (recherche `q`), `/buildings/{id}`, `/buildings/{id}/readings`, `/buildings/{id}/events` |
| Explications IA | `/explanations`, `/explanations/:id` | `GET /explanations`, `/explanations/{id}`, `GET` et `POST /events/{id}/explanation` |
| En-tête | toutes | `GET /health`, `GET /overview` (nom de l'export actif, état de la base, du LLM et du RAG) |

## Structure

```
src/app/
  core/       models (interfaces générées), services HTTP, intercepteur d'erreurs, filtres <-> URL, utilitaires
  shared/     composants réutilisables : badges, tableaux, pagination, tri, graphiques, messages d'état
  features/   un dossier par page : dashboard, events, incidents, buildings, explanations
  app.component.*   barre latérale + en-tête ;  app.routes.ts  routes à chargement différé
```

## Règles d'intégrité respectées

- **La priorité et le score viennent toujours de l'API** : l'interface ne les calcule jamais, elle affiche `priority`, `priority_points`, `max_score`.
- **Une mesure manquante n'est jamais un zéro** : `alignSeries()` met `null` sur les heures sans mesure, et le graphique laisse un trou.
  Une valeur absente s'affiche « non disponible ».
- **Heures locales sans fuseau** : les dates envoyées à l'API sont des chaînes `AAAA-MM-JJTHH:MM:SS` (jamais `toISOString()`, qui ajouterait un « Z »).
- **Pas de mélange d'exports** : l'API ne sert que l'export actif ; l'en-tête affiche son nom.
- **Séries légères** : la fiche d'un bâtiment charge des valeurs journalières ; l'horaire demande une période (14 jours proposés).
- **Services indisponibles** : si Gemini ou le RAG sont absents, tout reste consultable ; la génération affiche un message clair.

## Choix d'architecture (pour la soutenance)

- **Composants autonomes (`standalone`)** et routes à chargement différé (`loadComponent`) : le premier chargement fait ~98 ko.
- **Un service par ressource** (`EventsService`...) : les composants n'écrivent jamais d'URL. L'adresse de l'API est un `InjectionToken` (`API_BASE_URL`).
- **Intercepteur HTTP** : toute erreur devient une `ApiError {status, code, message, details}` ; les messages affichés sont en français selon le `code`.
- **États de chargement** : `toLoadState()` transforme un appel en flux `loading -> loaded | error`. Chaque bloc du tableau de bord a son
  propre état : un bloc en erreur n'empêche pas les autres.
- **Les filtres vivent dans l'URL** (`?priority=haute&page=2`) : liens partageables, bouton Précédent, rechargement sans perte.
  `switchMap` annule la requête précédente quand les filtres changent.
- **Formulaires réactifs** pour les filtres ; la recherche de bâtiments utilise `debounceTime(300)`.
- **Modèles TypeScript générés** depuis `/openapi.json` (`python scripts/generate_ts_models.py`) : aucune interface écrite à la main.
- **Chart.js** est la seule dépendance ajoutée (courbes avec trous, barres empilées).

### Particularités d'Angular 22 à connaître (et pourquoi le code est écrit ainsi)

- **`OnPush` est la stratégie par défaut** (`Default` s'appelle désormais `Eager`). Un champ modifié dans un callback `subscribe` n'est pas affiché
  tout seul : on utilise le pipe `async`, ou `ChangeDetectorRef.markForCheck()` (voir `ExplanationPanelComponent`).
- **zone.js est activé** (`provideZoneChangeDetection`) comme dans le cours ; les projets Angular 22 sont sans zone.js par défaut.
- **Backend HTTP XHR** (par défaut) : `withFetch()` exécute ses callbacks hors de la zone et la vue ne se rafraîchissait pas.
- Les directives du cours (`*ngIf`, `*ngFor`, `[ngClass]`, `[ngStyle]`) sont conservées ; la syntaxe `@if` / `@for` n'est pas utilisée.

## Notions du cours : où les retrouver

| Notion | Exemples |
|---|---|
| `*ngIf` / `*ngFor` (+ `trackBy`) | `events-table.component.ts`, `pagination.component.ts`, tous les `*.html` des pages |
| `[ngClass]` | `priority-badge.component.ts`, `status-badge.component.ts`, `events-table.component.ts` (couleur de la ligne) |
| `[ngStyle]` | `score-bar.component.ts` (largeur de la barre), `line-chart.component.ts` (hauteur) |
| `@Input()` | `priority-badge`, `events-table`, `pagination`, `stat-card`, `explanation-view` |
| `@Output()` + `EventEmitter` | `pagination` (`pageChange`), `sort-header` (`sortChange`), `event-filters` (`filtersChange`), `state-message` (`retry`) |
| Projection `<ng-content>` | `page-header.component.ts` |
| Cycle de vie | `ngOnChanges` : `event-filters`, graphiques ; `ngAfterViewInit` + `ngOnDestroy` : `line-chart` ; `ngOnDestroy` : `explanation-panel` |
| Routeur, `routerLink`, `ActivatedRoute` | `app.routes.ts`, `app.component.html`, `event-detail.component.ts` (paramètre `:id`) |
| Services et injection | `core/services/*.ts`, `inject()`, `InjectionToken` |
| `HttpClient`, intercepteur | `core/services/*.ts`, `core/http/error.interceptor.ts` |
| Formulaires réactifs | `event-filters.component.ts`, `buildings-list.component.ts` |
| RxJS | `switchMap`, `combineLatest`, `debounceTime` dans `core/utils/list-view-model.ts` et `buildings-list.component.ts` |
| Pipes | `date`, `number`, `percent`, `async`, `json` dans les templates |

## Tests

`npm test` : tests unitaires (Vitest, jsdom) des utilitaires, services HTTP (`HttpTestingController`), composants partagés, filtres,
visualisation de la preuve, explications. Le test de contrat (`src/app/contract/`) compare la vraie API aux interfaces générées.

## Limites connues

- L'unité des compteurs n'est pas confirmée : les relevés sont affichés « unité d'origine du compteur ».
- Les dates saisies dans les champs `date` suivent la langue du navigateur.
- La génération d'une explication peut durer jusqu'à une minute (message d'attente affiché).
