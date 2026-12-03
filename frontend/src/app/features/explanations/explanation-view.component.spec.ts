import { TestBed } from '@angular/core/testing';
import { ExplanationOut } from '../../core/models/api.models';
import { explanation } from '../../testing/explanation.fixture';
import { ExplanationViewComponent } from './explanation-view.component';

const text = (el: Element) => (el.textContent ?? '').replace(/\s+/g, ' ').trim();

function render(value: ExplanationOut): HTMLElement {
  const fixture = TestBed.createComponent(ExplanationViewComponent);
  fixture.componentRef.setInput('explanation', value);
  fixture.detectChanges();
  return fixture.nativeElement as HTMLElement;
}

describe('ExplanationViewComponent', () => {
  it('affiche le texte, les vérifications et les valeurs de la Phase 3 non modifiées', () => {
    const root = render(explanation());
    expect(text(root)).toContain('Arrêt complet pendant 26 heures.');
    expect(text(root)).toContain('Ce qui ne peut pas être conclu');
    expect(root.querySelectorAll('ol li').length).toBe(2);
    expect(text(root)).toContain('priorité haute (8 pts)');
  });

  it('affiche les sources avec la page PDF, la citation et le fait qu\'elles ne sont pas des probabilités', () => {
    const root = render(explanation());
    const sources = Array.from(root.querySelectorAll('li.source'));
    expect(sources.length).toBe(2);
    expect(text(sources[0])).toContain('[A]');
    expect(text(sources[0])).toContain('p. PDF 27');
    expect(text(sources[0])).toContain('citée');
    expect(sources[0].classList).toContain('cited');
    expect(text(sources[1])).toContain('non citée');
    expect(sources[1].classList).not.toContain('cited');
    expect(text(root)).toContain('similarité 0,81'); // locale française (voir test-setup.ts)
    const link = sources[0].querySelector('a') as HTMLAnchorElement;
    expect(link.getAttribute('rel')).toContain('noopener');
    expect(sources[1].querySelector('a')).toBeNull(); // pas d'URL : pas de lien inventé
  });

  it("explique l'absence de source (service RAG indisponible ou rien de pertinent)", () => {
    const root = render(explanation({ sources: [], retrieval_note: 'Reference documents are unavailable: this explanation has no sources.' }));
    expect(text(root)).toContain("Aucune source documentaire n'a été utilisée");
    expect(text(root)).toContain('Reference documents are unavailable');
    expect(root.querySelectorAll('li.source').length).toBe(0);
  });

  it('signale les alertes du validateur sans cacher le texte', () => {
    const root = render(explanation({ status: 'ok_with_issues', issues: [{ code: 'number_not_in_evidence', detail: 'The number 42 is not in the evidence.' }] }));
    expect(text(root)).toContain('Alertes de vérification automatique (1)');
    expect(text(root)).toContain('Nombre absent de la preuve');
    expect(text(root)).toContain('Arrêt complet pendant 26 heures.');
  });

  it("affiche un échec du fournisseur sans texte inventé", () => {
    const root = render(explanation({ status: 'provider_error', content: null, sources: [], error_message: 'The LLM provider is unavailable (HTTP 503). Try again later.' }));
    expect(text(root)).toContain('Le service de génération est indisponible');
    expect(text(root)).toContain('HTTP 503');
    expect(root.querySelector('.summary')).toBeNull();
    expect(text(root)).not.toContain('Faits observés');
  });

  it("affiche « non générée » comme un état normal, pas comme une erreur", () => {
    const root = render(explanation({ status: 'not_generated', content: null, sources: [], id: null, model: null, prompt_version: null, created_at: null, latency_seconds: null, total_tokens: null }));
    expect(text(root)).toContain("Aucune explication n'a encore été générée");
    expect(root.querySelector('.notice-error')).toBeNull();
  });
});
