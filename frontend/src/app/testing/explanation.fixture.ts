import { ExplanationOut } from '../core/models/api.models';

/** Explication de test (jeu de données minimal mais complet). Partagé par les tests, jamais utilisé par l'application. */
export const explanation = (overrides: Partial<ExplanationOut> = {}): ExplanationOut => ({
  id: 3, event_id: 27, language: 'fr', status: 'ok', prompt_version: 'explain_v2_rag', model: 'gemini-3.8-flash',
  content: {
    summary: 'Arrêt complet pendant 26 heures.', observations: ['Le relevé au pic est de 1.', 'La durée est de 26 heures.'],
    cannot_conclude: 'La cause ne peut pas être déterminée.',
    checks: [{ action: 'Vérifier la communication [A]', reason: 'Une perte de communication pourrait expliquer cet écart.' }, { action: 'Comparer les voisins [B]', reason: 'Écart partagé.' }],
    reliability_note: null,
  },
  issues: [], sources: [
    { label: 'A', rank: 1, doc_id: 'doc03', title: 'Federal Metering Guidance', url: 'https://example.org/a.pdf', page: 27, score: 0.81, excerpt: 'Meter performance monitoring.', cited: true },
    { label: 'B', rank: 2, doc_id: 'doc01', title: 'Metering best practices', url: null, page: 65, score: 0.42, excerpt: null, cited: false },
  ],
  retrieval_query: 'q', retrieval_note: null, error_message: null, input_tokens: 10, output_tokens: 20, total_tokens: 30, latency_seconds: 6.4,
  created_at: '2026-11-29T08:30:00Z', facts: { priority: 'haute', priority_points: 8, max_score: 1 },
  ...overrides,
});
