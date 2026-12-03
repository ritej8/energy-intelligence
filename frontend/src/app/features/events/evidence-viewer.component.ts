import { JsonPipe, NgFor, NgIf } from '@angular/common';
import { Component, Input, OnChanges } from '@angular/core';

interface EvidenceRow {
  label: string;
  value: string;
  missing: boolean;
}
interface EvidenceSection {
  title: string;
  rows: EvidenceRow[];
}

const SECTION_TITLES: Record<string, string> = {
  building: 'Bâtiment', period: 'Période', detection: 'Détection', observation: 'Observation', category: 'Catégorie',
  priority: 'Priorité (Phase 3)', site_context: 'Contexte du site', incident: 'Incident',
};

const LABELS: Record<string, string> = {
  building_id: 'Bâtiment n°', site_id: 'Site n°', primary_use: 'Usage', start: 'Début', end: 'Fin',
  duration_hours: 'Durée (h)', scored_hours: 'Heures mesurées', missing_hours: 'Heures manquantes', peak_time: 'Heure du pic',
  model: 'Modèle', threshold: 'Seuil de détection', continue_threshold: 'Seuil de maintien', max_gap_hours: 'Trou maximal (h)',
  max_score: 'Score maximal', mean_score: 'Score moyen', flagged_hours: 'Heures signalées', seed_hours: 'Heures au-dessus du seuil',
  reading_at_peak_hour: "Relevé à l'heure du pic", expected_at_peak_hour: "Attendu à l'heure du pic",
  usual_level_28_days: 'Niveau habituel (28 jours)', ratio_min: 'Ratio minimal', ratio_mean: 'Ratio moyen', ratio_max: 'Ratio maximal',
  reading_range_during_event: 'Amplitude des relevés', shape: 'Forme', duration: 'Durée', scope: 'Portée', moment: 'Moment',
  constant_reading: 'Valeur constante', label: 'Libellé', level: 'Niveau', points: 'Points', reasons: 'Détail des points',
  buildings_affected_at_same_time: 'Bâtiments touchés en même temps', share_of_site_affected: 'Part du site touchée',
  incident_id: 'Incident n°', n_buildings: 'Bâtiments', n_events: 'Événements',
};

/** Ordre d'affichage des champs : PostgreSQL (JSONB) ne conserve pas l'ordre d'origine des clés. */
const KEY_ORDER = [
  'building_id', 'site_id', 'primary_use', 'start', 'end', 'peak_time', 'duration_hours', 'scored_hours', 'missing_hours',
  'model', 'threshold', 'continue_threshold', 'max_gap_hours', 'max_score', 'mean_score', 'flagged_hours', 'seed_hours',
  'reading_at_peak_hour', 'expected_at_peak_hour', 'usual_level_28_days', 'ratio_min', 'ratio_mean', 'ratio_max', 'reading_range_during_event',
  'shape', 'duration', 'scope', 'moment', 'constant_reading', 'label', 'level', 'points', 'reasons',
  'buildings_affected_at_same_time', 'share_of_site_affected', 'incident_id', 'n_events', 'n_buildings',
];
const rank = (key: string): number => (KEY_ORDER.includes(key) ? KEY_ORDER.indexOf(key) : KEY_ORDER.length);

/**
 * Visualisation de l'Evidence Record : le dossier de preuves exact que reçoit le LLM, affiché sans modification.
 * Une valeur absente (null) est affichée « non disponible » : jamais remplacée par 0.
 */
@Component({
  selector: 'app-evidence-viewer',
  imports: [NgIf, NgFor, JsonPipe],
  template: `
    <div *ngIf="evidence; else none">
      <p class="small muted">
        Version du schéma : {{ evidence['schema_version'] }} · événement {{ evidence['event_id'] }} · incident {{ evidence['incident_id'] }}
      </p>
      <div class="sections">
        <section *ngFor="let section of sections" class="section">
          <h3>{{ section.title }}</h3>
          <dl class="facts">
            <ng-container *ngFor="let row of section.rows">
              <dt>{{ row.label }}</dt>
              <dd [class.na]="row.missing">{{ row.value }}</dd>
            </ng-container>
          </dl>
        </section>
      </div>

      <section *ngIf="limits.length > 0" class="notice notice-info limits">
        <strong>Limites connues des données</strong>
        <ul><li *ngFor="let limit of limits" class="small">{{ limit }}</li></ul>
      </section>

      <button type="button" class="btn btn-small" (click)="showRaw = !showRaw">{{ showRaw ? 'Masquer' : 'Afficher' }} le JSON brut</button>
      <pre *ngIf="showRaw" class="raw mono">{{ evidence | json }}</pre>
    </div>
    <ng-template #none><p class="muted">Aucune preuve enregistrée pour cet événement.</p></ng-template>
  `,
  styles: [`
    .sections { display: grid; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); gap: 14px; margin-bottom: 14px; }
    .section { border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px; }
    .section h3 { margin-bottom: 6px; }
    .na { color: var(--muted); font-style: italic; }
    .limits { margin: 0 0 12px; }
    .limits ul { margin: 6px 0 0; padding-left: 18px; }
    .raw { background: #f6f7fb; padding: 10px; border-radius: 8px; max-height: 360px; overflow: auto; margin-top: 10px; }
  `],
})
export class EvidenceViewerComponent implements OnChanges {
  @Input() evidence: Record<string, unknown> | null = null;

  sections: EvidenceSection[] = [];
  limits: string[] = [];
  showRaw = false;

  ngOnChanges(): void {
    const evidence = this.evidence ?? {};
    this.sections = Object.keys(SECTION_TITLES)
      .filter((key) => typeof evidence[key] === 'object' && evidence[key] !== null)
      .map((key) => ({
        title: SECTION_TITLES[key],
        rows: Object.entries(evidence[key] as Record<string, unknown>)
          .sort(([a], [b]) => rank(a) - rank(b))
          .map(([name, value]) => this.toRow(name, value)),
      }));
    this.limits = Array.isArray(evidence['limits']) ? (evidence['limits'] as string[]) : [];
  }

  private toRow(name: string, value: unknown): EvidenceRow {
    const label = LABELS[name] ?? name;
    if (value === null || value === undefined) {
      return { label, value: 'non disponible', missing: true };
    }
    if (typeof value === 'boolean') {
      return { label, value: value ? 'oui' : 'non', missing: false };
    }
    if (typeof value === 'number') {
      return { label, value: value.toLocaleString('fr-FR', { maximumFractionDigits: 3 }), missing: false };
    }
    return { label, value: String(value), missing: false };
  }
}
