import { TestBed } from '@angular/core/testing';
import { EVENT_QUERY, EventQuery } from '../../core/query/events.query';
import { EventFiltersComponent } from './event-filters.component';

describe('EventFiltersComponent (composant enfant : @Input / @Output)', () => {
  function setup(query: EventQuery = EVENT_QUERY.defaults) {
    const fixture = TestBed.createComponent(EventFiltersComponent);
    fixture.componentRef.setInput('query', query);
    fixture.detectChanges();
    const emitted: Partial<EventQuery>[] = [];
    fixture.componentInstance.filtersChange.subscribe((f: Partial<EventQuery>) => emitted.push(f));
    const submit = () => (fixture.nativeElement.querySelector('form') as HTMLFormElement).dispatchEvent(new Event('submit'));
    return { fixture, emitted, submit, form: fixture.componentInstance.form };
  }

  it("émet les filtres choisis, convertis (nombres, booléens, dates locales sans fuseau)", () => {
    const { emitted, submit, form } = setup();
    form.patchValue({
      haute: true, moyenne: true, cat_forme: 'pic', building_id: '1009', min_score: '0.9', primary_use: ' Office ',
      start_from: '2016-02-01', start_to: '2016-02-10', has_explanation: 'true', flat_reading: 'false',
    });
    submit();
    expect(emitted.length).toBe(1);
    expect(emitted[0]).toMatchObject({
      priority: ['haute', 'moyenne'], cat_forme: 'pic', building_id: 1009, min_score: 0.9, primary_use: 'Office',
      start_from: '2016-02-01T00:00:00', start_to: '2016-02-10T23:59:59', has_explanation: true, flat_reading: false,
      site_id: null, cat_duree: null,
    });
  });

  it('transforme les champs vides en null (aucun filtre inventé)', () => {
    const { emitted, submit } = setup();
    submit();
    expect(emitted[0]).toMatchObject({ priority: [], building_id: null, site_id: null, min_score: null, start_from: null, has_explanation: null, primary_use: null });
  });

  it("préremplit le formulaire depuis les filtres de l'URL (lien partagé, bouton Précédent)", () => {
    const { form } = setup({ ...EVENT_QUERY.defaults, priority: ['faible'], cat_forme: 'pic', building_id: 7, start_from: '2016-02-01T00:00:00', flat_reading: true });
    expect(form.getRawValue()).toMatchObject({ faible: true, haute: false, cat_forme: 'pic', building_id: '7', start_from: '2016-02-01', flat_reading: 'true' });
  });

  it('se remet à jour quand le @Input change', () => {
    const { fixture, form } = setup();
    fixture.componentRef.setInput('query', { ...EVENT_QUERY.defaults, site_id: 3 });
    fixture.detectChanges();
    expect(form.getRawValue().site_id).toBe('3');
  });

  it('Réinitialiser émet tous les filtres vides', () => {
    const { fixture, emitted } = setup({ ...EVENT_QUERY.defaults, priority: ['haute'] });
    const reset = Array.from(fixture.nativeElement.querySelectorAll('button')).find((b) => (b as HTMLElement).textContent?.includes('Réinitialiser')) as HTMLButtonElement;
    reset.click();
    expect(emitted[0]).toMatchObject({ priority: [], building_id: null, cat_forme: null, start_from: null, flat_reading: null });
  });
});
