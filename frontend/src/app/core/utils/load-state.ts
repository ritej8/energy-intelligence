import { catchError, map, Observable, of, startWith } from 'rxjs';
import { toApiError, ApiError } from '../http/api-error';

/**
 * Les trois états d'un chargement. Chaque page affiche : un indicateur (loading), un message d'erreur avec
 * « Réessayer » (error) ou les données (loaded).
 */
export type LoadState<T> =
  | { status: 'loading' }
  | { status: 'error'; error: ApiError }
  | { status: 'loaded'; data: T };

/** Transforme un appel HTTP en flux d'états : loading, puis loaded ou error. Une erreur ne casse pas le flux. */
export function toLoadState<T>(source$: Observable<T>): Observable<LoadState<T>> {
  return source$.pipe(
    map((data): LoadState<T> => ({ status: 'loaded', data })),
    startWith<LoadState<T>>({ status: 'loading' }),
    catchError((error) => of<LoadState<T>>({ status: 'error', error: toApiError(error) })),
  );
}

/** Vrai quand une page chargée ne contient aucune ligne (pour afficher « Aucun résultat »). */
export function isEmptyPage(state: LoadState<{ items: unknown[] }>): boolean {
  return state.status === 'loaded' && state.data.items.length === 0;
}
