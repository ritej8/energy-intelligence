/** Une série de données pour les graphiques. `null` = donnée manquante : le graphique laisse un trou, jamais un zéro. */
export interface ChartSeries {
  label: string;
  data: (number | null)[];
  color: string;
  /** Pour un graphique en barres à une seule série : une couleur par barre. */
  colors?: string[];
  dashed?: boolean;
  width?: number;
  points?: boolean;
  fill?: boolean;
  /** Courbes seulement : 'right' utilise l'axe de droite (par exemple le score entre 0 et 1). */
  axis?: 'left' | 'right';
}

export type LabelFormat = 'raw' | 'day' | 'hour';

/** Raccourcit un horodatage « 2016-02-24T02:00:00 » pour l'axe (sans Date : pas de conversion de fuseau). */
export function shortLabel(label: string, format: LabelFormat): string {
  if (format === 'raw' || !/^\d{4}-\d{2}-\d{2}/.test(label)) {
    return label;
  }
  const day = `${label.slice(8, 10)}/${label.slice(5, 7)}`;
  return format === 'hour' ? `${day} ${label.slice(11, 13)}h` : day;
}

/** Libellé complet pour l'infobulle : 24/02/2016 02:00. */
export function fullLabel(label: string): string {
  if (!/^\d{4}-\d{2}-\d{2}/.test(label)) {
    return label;
  }
  const day = `${label.slice(8, 10)}/${label.slice(5, 7)}/${label.slice(0, 4)}`;
  return label.length >= 16 ? `${day} ${label.slice(11, 16)}` : day;
}
