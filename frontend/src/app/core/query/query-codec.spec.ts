import { convertToParamMap } from '@angular/router';
import { EVENT_QUERY } from './events.query';
import { BUILDING_QUERY } from './buildings.query';

describe('createQueryCodec (filtres <-> URL)', () => {
  it('une URL vide donne les valeurs par défaut', () => {
    const query = EVENT_QUERY.parse(convertToParamMap({}));
    expect(query).toEqual(EVENT_QUERY.defaults);
    expect(query.page).toBe(1);
    expect(query.priority).toEqual([]);
  });

  it('lit les nombres, listes, booléens et textes', () => {
    const query = EVENT_QUERY.parse(
      convertToParamMap({ page: '3', priority: ['haute', 'moyenne'], building_id: '1009', flat_reading: 'true', min_score: '0.9', cat_forme: 'pic' }),
    );
    expect(query.page).toBe(3);
    expect(query.priority).toEqual(['haute', 'moyenne']);
    expect(query.building_id).toBe(1009);
    expect(query.flat_reading).toBe(true);
    expect(query.min_score).toBe(0.9);
    expect(query.cat_forme).toBe('pic');
  });

  it('ignore les valeurs invalides au lieu de les inventer', () => {
    const query = EVENT_QUERY.parse(convertToParamMap({ page: 'abc', building_id: '', flat_reading: 'peut-être', min_score: 'x' }));
    expect(query.page).toBe(1);
    expect(query.building_id).toBeNull();
    expect(query.flat_reading).toBeNull();
    expect(query.min_score).toBeNull();
  });

  it('ne met dans l\'URL que ce qui diffère des valeurs par défaut', () => {
    const params = EVENT_QUERY.serialize({ ...EVENT_QUERY.defaults, priority: ['haute'], page: 2, building_id: 7 });
    expect(params).toEqual({ priority: ['haute'], page: 2, building_id: 7 });
    expect(EVENT_QUERY.serialize(EVENT_QUERY.defaults)).toEqual({});
  });

  it('serialize puis parse redonne le même objet', () => {
    const original = { ...BUILDING_QUERY.defaults, q: '101', site_id: 2, has_events: false, page: 4 };
    const params = BUILDING_QUERY.serialize(original);
    const stringified = Object.fromEntries(Object.entries(params).map(([k, v]) => [k, String(v)]));
    expect(BUILDING_QUERY.parse(convertToParamMap(stringified))).toEqual(original);
  });
});
