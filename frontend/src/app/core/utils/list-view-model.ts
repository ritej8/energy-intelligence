import { ActivatedRoute, ParamMap } from '@angular/router';
import { combineLatest, map, Observable, switchMap } from 'rxjs';
import { LoadState, toLoadState } from './load-state';

/**
 * Flux de données d'une page de liste. À chaque changement de l'URL (filtre, page, tri) ou à chaque « Réessayer » :
 *   1. on relit les filtres dans l'URL (parse),
 *   2. on appelle l'API (fetch),
 *   3. on émet { filtres, état du chargement }.
 * switchMap annule la requête précédente si l'utilisateur change de filtre avant la réponse : on n'affiche jamais
 * une réponse périmée.
 */
export function listViewModel<Q, T>(
  route: ActivatedRoute,
  parse: (params: ParamMap) => Q,
  refresh$: Observable<void>,
  fetch: (query: Q) => Observable<T>,
): Observable<{ query: Q; load: LoadState<T> }> {
  return combineLatest([route.queryParamMap, refresh$]).pipe(
    map(([params]) => parse(params)),
    switchMap((query) => toLoadState(fetch(query)).pipe(map((load) => ({ query, load })))),
  );
}
