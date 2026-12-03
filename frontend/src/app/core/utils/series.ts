import { ReadingPoint } from '../models/api.models';
import { timeAxis } from './local-date';

/**
 * Aligne les points reçus de l'API sur un axe de temps continu.
 *
 * L'API ne renvoie que les heures MESURÉES. Une heure sans mesure est une donnée manquante, pas une consommation
 * nulle : sur l'axe elle reçoit `null`, et le graphique laisse un trou (jamais un 0).
 */
export function alignSeries(
  points: ReadingPoint[],
  start: string | null,
  end: string | null,
  step: 'hourly' | 'daily',
  pick: (point: ReadingPoint) => number | null,
): { labels: string[]; values: (number | null)[] } {
  if (!start || !end) {
    return { labels: [], values: [] };
  }
  const labels = timeAxis(start, end, step);
  const byTimestamp = new Map<string, number | null>(points.map((p) => [p.ts, pick(p)]));
  return { labels, values: labels.map((label) => byTimestamp.get(label) ?? null) };
}
