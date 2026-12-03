import { addHours, dateOnly, endOfDay, startOfDay, timeAxis } from './local-date';

describe('local-date (heure locale du site, sans fuseau)', () => {
  it('construit les bornes de journée sans fuseau (ni Z ni décalage)', () => {
    expect(startOfDay('2016-02-24')).toBe('2016-02-24T00:00:00');
    expect(endOfDay('2016-02-24')).toBe('2016-02-24T23:59:59');
    expect(startOfDay('2016-02-24')).not.toMatch(/Z|\+/);
  });

  it('garde la partie date et gère une valeur absente', () => {
    expect(dateOnly('2016-02-24T02:00:00')).toBe('2016-02-24');
    expect(dateOnly(null)).toBe('');
    expect(dateOnly(undefined)).toBe('');
  });

  it("ajoute des heures en passant minuit, la fin de mois et l'année bissextile", () => {
    expect(addHours('2016-02-28T23:00:00', 1)).toBe('2016-02-29T00:00:00');
    expect(addHours('2016-02-29T23:00:00', 1)).toBe('2016-03-01T00:00:00');
    expect(addHours('2016-12-31T23:00:00', 1)).toBe('2017-01-01T00:00:00');
    expect(addHours('2016-02-24T02:00:00', -3)).toBe('2016-02-23T23:00:00');
  });

  it("ne subit pas l'heure d'été : 24 heures = un jour, toujours", () => {
    expect(addHours('2016-03-26T12:00:00', 24)).toBe('2016-03-27T12:00:00'); // changement d'heure en Europe
    expect(addHours('2016-03-12T12:00:00', 24)).toBe('2016-03-13T12:00:00'); // changement d'heure aux États-Unis
  });

  it('construit un axe horaire continu, bornes incluses', () => {
    const axis = timeAxis('2016-02-24T22:00:00', '2016-02-25T01:00:00', 'hourly');
    expect(axis).toEqual(['2016-02-24T22:00:00', '2016-02-24T23:00:00', '2016-02-25T00:00:00', '2016-02-25T01:00:00']);
  });

  it('construit un axe journalier', () => {
    const axis = timeAxis('2016-02-28T00:00:00', '2016-03-01T00:00:00', 'daily');
    expect(axis).toEqual(['2016-02-28T00:00:00', '2016-02-29T00:00:00', '2016-03-01T00:00:00']);
  });
});
