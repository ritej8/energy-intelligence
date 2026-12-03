/**
 * Les horodatages de l'API sont en heure locale du site, SANS fuseau horaire. On ne passe donc JAMAIS par
 * Date.toISOString() pour les envoyer (il convertit en UTC et ajoute « Z ») : on manipule des chaînes
 * AAAA-MM-JJ[THH:MM:SS].
 */

/** Début de journée à envoyer à l'API à partir d'une valeur <input type="date"> (AAAA-MM-JJ). */
export function startOfDay(date: string): string {
  return `${date}T00:00:00`;
}

/** Fin de journée (23:59:59) pour une borne « jusqu'au ». */
export function endOfDay(date: string): string {
  return `${date}T23:59:59`;
}

/** Garde seulement la partie date d'un horodatage de l'API (utile pour remplir un <input type="date">). */
export function dateOnly(timestamp: string | null | undefined): string {
  return timestamp ? timestamp.slice(0, 10) : '';
}

const HOUR_MS = 3_600_000;
const DAY_MS = 86_400_000;

/** Lit « 2016-02-24T02:00:00 » comme un instant UTC fictif : l'arithmétique n'est ainsi pas faussée par l'heure d'été. */
function toUtcMs(timestamp: string): number {
  const [datePart, timePart = '00:00:00'] = timestamp.split('T');
  const [year, month, day] = datePart.split('-').map(Number);
  const [hour, minute = 0, second = 0] = timePart.split(':').map(Number);
  return Date.UTC(year, month - 1, day, hour, minute, second);
}

function fromUtcMs(ms: number): string {
  return new Date(ms).toISOString().slice(0, 19); // la chaîne reste « locale » : aucune conversion n'a eu lieu
}

/** Ajoute des heures à un horodatage local (sans fuseau). */
export function addHours(timestamp: string, hours: number): string {
  return fromUtcMs(toUtcMs(timestamp) + hours * HOUR_MS);
}

/** Axe de temps continu, de `start` à `end` inclus, avec un pas d'une heure ou d'un jour. */
export function timeAxis(start: string, end: string, step: 'hourly' | 'daily'): string[] {
  const stepMs = step === 'hourly' ? HOUR_MS : DAY_MS;
  const from = Math.floor(toUtcMs(start) / stepMs) * stepMs;
  const to = toUtcMs(end);
  const axis: string[] = [];
  for (let ms = from; ms <= to; ms += stepMs) {
    axis.push(fromUtcMs(ms));
  }
  return axis;
}
