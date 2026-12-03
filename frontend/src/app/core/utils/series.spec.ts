import { ReadingPoint } from '../models/api.models';
import { alignSeries } from './series';

const point = (ts: string, reading: number | null): ReadingPoint => ({
  ts, meter_reading: reading, mediane_ref: null, expected_reading: null, score: null, n_hours: 1, expected_hours: 1, partial: false,
});

describe('alignSeries : une mesure manquante est un trou, jamais un zéro', () => {
  const points = [point('2016-02-24T00:00:00', 10), point('2016-02-24T01:00:00', 0), point('2016-02-24T03:00:00', 30)];

  it("met null (et non 0) sur les heures sans mesure", () => {
    const { labels, values } = alignSeries(points, '2016-02-24T00:00:00', '2016-02-24T04:00:00', 'hourly', (p) => p.meter_reading);
    expect(labels.length).toBe(5);
    expect(values).toEqual([10, 0, null, 30, null]);
  });

  it('distingue un vrai zéro mesuré (0) d\'une mesure absente (null)', () => {
    const { values } = alignSeries(points, '2016-02-24T00:00:00', '2016-02-24T03:00:00', 'hourly', (p) => p.meter_reading);
    expect(values[1]).toBe(0);
    expect(values[2]).toBeNull();
  });

  it('renvoie des listes vides quand il n\'y a pas de période', () => {
    expect(alignSeries([], null, null, 'hourly', (p) => p.meter_reading)).toEqual({ labels: [], values: [] });
  });

  it('garde null quand la valeur demandée est absente du point', () => {
    const { values } = alignSeries(points, '2016-02-24T00:00:00', '2016-02-24T00:00:00', 'hourly', (p) => p.expected_reading);
    expect(values).toEqual([null]);
  });
});
