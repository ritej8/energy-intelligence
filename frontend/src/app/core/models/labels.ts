import { EventSummary } from './api.models';

/** Valeur de priorité telle que la renvoie l'API (calculée en Phase 3 : Angular ne la recalcule jamais). */
export type Priority = EventSummary['priority'];
export type ExplanationStatus = 'not_generated' | 'ok' | 'ok_with_issues' | 'provider_error' | 'validation_error';
export type Language = 'fr' | 'en';
export type SortOrder = 'asc' | 'desc';

/** Ordre de gravité, uniquement pour AFFICHER dans le bon ordre (jamais pour décider d'une priorité). */
export const PRIORITIES: Priority[] = ['haute', 'moyenne', 'faible'];

/** Libellés des catégories de la Phase 3 (mêmes valeurs que dans l'API, utilisées comme options de filtre). */
export const FORMES = ['arrêt complet', 'chute profonde', 'baisse partielle', 'pic', 'écart modéré', 'indéterminée'];
export const DUREES = ['ponctuelle', 'courte', 'soutenue'];
export const PORTEES = ['majorité du site', 'plusieurs bâtiments', 'propre au bâtiment'];
export const MOMENTS = ['sur plusieurs jours', 'week-end', 'nuit', 'journée de semaine'];

export const STATUS_LABELS: Record<ExplanationStatus, string> = {
  not_generated: 'Non générée',
  ok: 'Générée',
  ok_with_issues: 'Générée, avec alertes',
  provider_error: 'Échec du fournisseur',
  validation_error: 'Réponse invalide',
};

/** Les trois couleurs de priorité, partagées par les badges et les graphiques. */
export const PRIORITY_COLORS: Record<Priority, string> = {
  haute: '#d64545',
  moyenne: '#e8912d',
  faible: '#3f9c6b',
};
