import { TestBed } from '@angular/core/testing';
import { EvidenceViewerComponent } from './evidence-viewer.component';

const text = (el: Element) => (el.textContent ?? '').replace(/\s+/g, ' ').trim();

describe('EvidenceViewerComponent (Evidence Record)', () => {
  const evidence = {
    schema_version: '1.0', event_id: 1, incident_id: 4,
    building: { building_id: 108, site_id: 1, primary_use: 'Education' },
    // PostgreSQL (JSONB) peut renvoyer les clés dans un autre ordre : « end » avant « start » ici.
    period: { end: '2016-02-25T00:00:00', start: '2016-02-24T02:00:00', duration_hours: 23 },
    observation: { reading_at_peak_hour: 1, expected_at_peak_hour: null, ratio_min: 0.003 },
    category: { constant_reading: false, shape: 'arrêt complet' },
    limits: ['The cause of this deviation is unknown.', 'Timestamps are local site time.'],
  };

  function render(value: Record<string, unknown> | null) {
    const fixture = TestBed.createComponent(EvidenceViewerComponent);
    fixture.componentRef.setInput('evidence', value);
    fixture.detectChanges();
    return fixture.nativeElement as HTMLElement;
  }

  it('affiche les sections dans un ordre lisible (début avant fin)', () => {
    const period = Array.from(render(evidence).querySelectorAll('section.section')).find((s) => text(s).startsWith('Période')) as HTMLElement;
    const labels = Array.from(period.querySelectorAll('dt')).map(text);
    expect(labels.indexOf('Début')).toBeLessThan(labels.indexOf('Fin'));
  });

  it('affiche une valeur absente comme « non disponible », jamais comme 0', () => {
    const root = render(evidence);
    const observation = Array.from(root.querySelectorAll('section.section')).find((s) => text(s).startsWith('Observation')) as HTMLElement;
    const row = Array.from(observation.querySelectorAll('dt')).find((dt) => text(dt).startsWith('Attendu'))!;
    expect(text(row.nextElementSibling!)).toBe('non disponible');
    expect(row.nextElementSibling!.classList).toContain('na');
  });

  it('affiche les booléens en français et les limites connues', () => {
    const root = render(evidence);
    const row = Array.from(root.querySelectorAll('dt')).find((dt) => text(dt) === 'Valeur constante')!;
    expect(text(row.nextElementSibling!)).toBe('non');
    expect(text(root)).toContain('Limites connues des données');
    expect(text(root)).toContain('Timestamps are local site time.');
  });

  it('propose le JSON brut, identique à la preuve reçue', () => {
    const fixture = TestBed.createComponent(EvidenceViewerComponent);
    fixture.componentRef.setInput('evidence', evidence);
    fixture.detectChanges();
    const root = fixture.nativeElement as HTMLElement;
    expect(root.querySelector('pre')).toBeNull();
    (root.querySelector('button') as HTMLButtonElement).click();
    fixture.detectChanges();
    expect(JSON.parse(root.querySelector('pre')!.textContent ?? '')).toEqual(evidence);
  });

  it("gère l'absence de preuve", () => {
    expect(text(render(null))).toContain('Aucune preuve enregistrée');
  });
});
