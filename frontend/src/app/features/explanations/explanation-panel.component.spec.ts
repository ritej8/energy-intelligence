import { TestBed } from '@angular/core/testing';
import { Subject } from 'rxjs';
import { ApiError } from '../../core/http/api-error';
import { ExplanationOut } from '../../core/models/api.models';
import { ExplanationsService } from '../../core/services/explanations.service';
import { ExplanationPanelComponent } from './explanation-panel.component';
import { explanation } from '../../testing/explanation.fixture';

const text = (el: Element) => (el.textContent ?? '').replace(/\s+/g, ' ').trim();
const notGenerated = () => explanation({ status: 'not_generated', content: null, sources: [], id: null, model: null, prompt_version: null, created_at: null, latency_seconds: null, total_tokens: null });

describe('ExplanationPanelComponent (cycle de vie, appels, états)', () => {
  let load$: Subject<ExplanationOut>;
  let generate$: Subject<ExplanationOut>;
  let calls: { generate: unknown[][] };

  function setup() {
    load$ = new Subject<ExplanationOut>();
    generate$ = new Subject<ExplanationOut>();
    calls = { generate: [] };
    TestBed.configureTestingModule({
      providers: [{ provide: ExplanationsService, useValue: {
        forEvent: () => load$.asObservable(),
        generate: (...args: unknown[]) => { calls.generate.push(args); return generate$.asObservable(); },
      } }],
    });
    const fixture = TestBed.createComponent(ExplanationPanelComponent);
    fixture.componentRef.setInput('eventId', 27);
    fixture.detectChanges();
    return fixture;
  }
  const button = (root: HTMLElement, label: string) =>
    Array.from(root.querySelectorAll('button')).find((b) => text(b).includes(label)) as HTMLButtonElement | undefined;

  it("affiche le chargement, puis l'explication enregistrée", () => {
    const fixture = setup();
    expect(text(fixture.nativeElement)).toContain("Chargement de l'explication");
    load$.next(explanation());
    fixture.detectChanges();
    expect(text(fixture.nativeElement)).toContain('Arrêt complet pendant 26 heures.');
    expect(button(fixture.nativeElement, 'Régénérer')).toBeDefined();
    expect(button(fixture.nativeElement, "Générer l'explication")).toBeUndefined();
  });

  it('sans explication : propose de la générer, appelle le POST et affiche le résultat', () => {
    const fixture = setup();
    load$.next(notGenerated());
    fixture.detectChanges();
    button(fixture.nativeElement, "Générer l'explication")!.click();
    fixture.detectChanges();
    expect(calls.generate).toEqual([[27, 'fr', false]]);
    expect(text(fixture.nativeElement)).toContain("jusqu'à une minute");
    expect(button(fixture.nativeElement, "Générer l'explication")!.disabled).toBe(true);
    generate$.next(explanation());
    fixture.detectChanges();
    expect(text(fixture.nativeElement)).toContain('Arrêt complet pendant 26 heures.');
    expect(text(fixture.nativeElement)).not.toContain("jusqu'à une minute");
  });

  it('Régénérer demande force=true', () => {
    const fixture = setup();
    load$.next(explanation());
    fixture.detectChanges();
    button(fixture.nativeElement, 'Régénérer')!.click();
    expect(calls.generate).toEqual([[27, 'fr', true]]);
  });

  it('LLM non configuré (503) : message français, la page reste utilisable', () => {
    const fixture = setup();
    load$.next(notGenerated());
    fixture.detectChanges();
    button(fixture.nativeElement, "Générer l'explication")!.click();
    generate$.error(new ApiError(503, 'llm_not_configured', 'The explanation service is not configured.'));
    fixture.detectChanges();
    const content = text(fixture.nativeElement);
    expect(content).toContain("Le service d'explication n'est pas configuré.");
    expect(content).not.toContain('The explanation service');
    expect(content).toContain("Aucune explication n'a encore été générée"); // l'état précédent reste affiché
    expect(button(fixture.nativeElement, "Générer l'explication")!.disabled).toBe(false); // on peut réessayer
  });

  it('un échec du fournisseur affiche « Réessayer »', () => {
    const fixture = setup();
    load$.next(explanation({ status: 'provider_error', content: null, sources: [], error_message: 'The LLM provider is unavailable (HTTP 503). Try again later.' }));
    fixture.detectChanges();
    expect(button(fixture.nativeElement, 'Réessayer')).toBeDefined();
  });

  it('erreur de chargement : message et bouton Réessayer qui relance l’appel', () => {
    const fixture = setup();
    load$.error(new ApiError(0, 'network_error', "Impossible de joindre l'API. Est-elle démarrée ?"));
    fixture.detectChanges();
    expect(text(fixture.nativeElement)).toContain("Impossible de joindre l'API");
    expect(button(fixture.nativeElement, 'Réessayer')).toBeDefined();
  });

  it('se désabonne à la destruction (ngOnDestroy)', () => {
    const fixture = setup();
    expect(load$.observed).toBe(true);
    fixture.destroy();
    expect(load$.observed).toBe(false);
  });
});
