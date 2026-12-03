import { NgFor } from '@angular/common';
import { Component, EventEmitter, Input, OnChanges, Output, inject } from '@angular/core';
import { FormBuilder, ReactiveFormsModule } from '@angular/forms';
import { DUREES, FORMES, MOMENTS, PORTEES, PRIORITIES, Priority } from '../../core/models/labels';
import { EventQuery } from '../../core/query/events.query';
import { dateOnly, endOfDay, startOfDay } from '../../core/utils/local-date';

type TriState = '' | 'true' | 'false';

/**
 * Formulaire de filtres des événements (composant ENFANT).
 * - @Input() query : les filtres actuellement appliqués (lus dans l'URL par la page parente).
 * - @Output() filtersChange : l'enfant n'appelle pas l'API ; il ÉMET les filtres choisis et le parent décide quoi en faire.
 * Formulaire réactif (FormBuilder) : l'état du formulaire est un objet TypeScript, pas seulement du HTML.
 */
@Component({
  selector: 'app-event-filters',
  imports: [NgFor, ReactiveFormsModule],
  templateUrl: './event-filters.component.html',
  styleUrl: './filters.scss',
})
export class EventFiltersComponent implements OnChanges {
  private readonly fb = inject(FormBuilder);

  @Input() query!: EventQuery;
  @Output() filtersChange = new EventEmitter<Partial<EventQuery>>();

  readonly priorities = PRIORITIES;
  readonly formes = FORMES;
  readonly durees = DUREES;
  readonly portees = PORTEES;
  readonly moments = MOMENTS;

  readonly form = this.fb.nonNullable.group({
    haute: false,
    moyenne: false,
    faible: false,
    cat_forme: '',
    cat_duree: '',
    cat_portee: '',
    cat_moment: '',
    building_id: '',
    site_id: '',
    primary_use: '',
    has_explanation: '' as TriState,
    flat_reading: '' as TriState,
    min_score: '',
    start_from: '',
    start_to: '',
  });

  /** Quand les filtres de l'URL changent (lien partagé, bouton Précédent), le formulaire se remet à jour. */
  ngOnChanges(): void {
    if (!this.query) {
      return;
    }
    const q = this.query;
    this.form.reset({
      haute: q.priority.includes('haute'),
      moyenne: q.priority.includes('moyenne'),
      faible: q.priority.includes('faible'),
      cat_forme: q.cat_forme ?? '',
      cat_duree: q.cat_duree ?? '',
      cat_portee: q.cat_portee ?? '',
      cat_moment: q.cat_moment ?? '',
      building_id: q.building_id?.toString() ?? '',
      site_id: q.site_id?.toString() ?? '',
      primary_use: q.primary_use ?? '',
      has_explanation: q.has_explanation === null ? '' : (String(q.has_explanation) as TriState),
      flat_reading: q.flat_reading === null ? '' : (String(q.flat_reading) as TriState),
      min_score: q.min_score?.toString() ?? '',
      start_from: dateOnly(q.start_from),
      start_to: dateOnly(q.start_to),
    });
  }

  apply(): void {
    const v = this.form.getRawValue();
    this.filtersChange.emit({
      priority: this.priorities.filter((p: Priority) => v[p]),
      cat_forme: v.cat_forme || null,
      cat_duree: v.cat_duree || null,
      cat_portee: v.cat_portee || null,
      cat_moment: v.cat_moment || null,
      building_id: toNumber(v.building_id),
      site_id: toNumber(v.site_id),
      primary_use: v.primary_use.trim() || null,
      has_explanation: toBool(v.has_explanation),
      flat_reading: toBool(v.flat_reading),
      min_score: toNumber(v.min_score),
      start_from: v.start_from ? startOfDay(v.start_from) : null,
      start_to: v.start_to ? endOfDay(v.start_to) : null,
    });
  }

  reset(): void {
    this.filtersChange.emit({
      priority: [], cat_forme: null, cat_duree: null, cat_portee: null, cat_moment: null, building_id: null, site_id: null,
      primary_use: null, has_explanation: null, flat_reading: null, min_score: null, start_from: null, start_to: null,
    });
  }
}

function toNumber(value: string): number | null {
  const parsed = value.trim() === '' ? NaN : Number(value);
  return Number.isNaN(parsed) ? null : parsed;
}

function toBool(value: TriState): boolean | null {
  return value === '' ? null : value === 'true';
}
