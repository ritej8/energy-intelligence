import { buildParams } from './http-params';

describe('buildParams', () => {
  it('ignore null, undefined et chaînes vides', () => {
    const params = buildParams({ a: 1, b: null, c: undefined, d: '' });
    expect(params.keys()).toEqual(['a']);
  });

  it('répète le paramètre pour une liste', () => {
    expect(buildParams({ priority: ['haute', 'moyenne'] }).toString()).toBe('priority=haute&priority=moyenne');
  });

  it('garde false et 0 (valeurs réelles, pas des valeurs vides)', () => {
    const params = buildParams({ has_events: false, min_buildings: 0 });
    expect(params.get('has_events')).toBe('false');
    expect(params.get('min_buildings')).toBe('0');
  });

  it("n'encode pas de fuseau dans une date locale", () => {
    expect(buildParams({ start: '2016-02-24T02:00:00' }).get('start')).toBe('2016-02-24T02:00:00');
  });
});
