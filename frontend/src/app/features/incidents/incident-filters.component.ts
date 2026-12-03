import { NgFor } from '@angular/common';
import { Component, EventEmitter, Input, OnChanges, Output, inject } from '@angular/core';
import { FormBuilder, ReactiveFormsModule } from '@angular/forms';
import { PRIORITIES, Priority } from '../../core/models/labels';
import { IncidentQuery } from '../../core/query/incidents.query';
import { dateOnly, endOfDay, startOfDay } from '../../core/utils/local-date';

/** Filtres des incidents : même principe que EventFiltersComponent (@Input des filtres courants, @Output des filtres choisis). */
@Component({
  selector: 'app-incident-filters',
  imports: [NgFor, ReactiveFormsModule],
  template: `
    <form class="card filters" [formGroup]="form" (ngSubmit)="apply()">
      <div class="row">
        <fieldset class="field-group">
          <legend>Priorité</legend>
          <div class="checks">
            <label *ngFor="let level of priorities"><input type="checkbox" [formControlName]="level" /> {{ level }}</label>
          </div>
        </fieldset>
        <label class="field">Site n°<input type="number" min="1" formControlName="site_id" /></label>
        <label class="field">Bâtiments touchés (min.)<input type="number" min="1" formControlName="min_buildings" /></label>
        <label class="field">Début après le<input type="date" formControlName="start_from" /></label>
        <label class="field">Début avant le<input type="date" formControlName="start_to" /></label>
        <button type="submit" class="btn btn-primary">Appliquer</button>
        <button type="button" class="btn" (click)="reset()">Réinitialiser</button>
      </div>
    </form>
  `,
  styleUrl: '../events/filters.scss',
})
export class IncidentFiltersComponent implements OnChanges {
  private readonly fb = inject(FormBuilder);

  @Input() query!: IncidentQuery;
  @Output() filtersChange = new EventEmitter<Partial<IncidentQuery>>();

  readonly priorities = PRIORITIES;
  readonly form = this.fb.nonNullable.group({
    haute: false, moyenne: false, faible: false, site_id: '', min_buildings: '', start_from: '', start_to: '',
  });

  ngOnChanges(): void {
    if (!this.query) {
      return;
    }
    const q = this.query;
    this.form.reset({
      haute: q.priority.includes('haute'), moyenne: q.priority.includes('moyenne'), faible: q.priority.includes('faible'),
      site_id: q.site_id?.toString() ?? '', min_buildings: q.min_buildings?.toString() ?? '',
      start_from: dateOnly(q.start_from), start_to: dateOnly(q.start_to),
    });
  }

  apply(): void {
    const v = this.form.getRawValue();
    this.filtersChange.emit({
      priority: this.priorities.filter((p: Priority) => v[p]),
      site_id: v.site_id ? Number(v.site_id) : null,
      min_buildings: v.min_buildings ? Number(v.min_buildings) : null,
      start_from: v.start_from ? startOfDay(v.start_from) : null,
      start_to: v.start_to ? endOfDay(v.start_to) : null,
    });
  }

  reset(): void {
    this.filtersChange.emit({ priority: [], site_id: null, min_buildings: null, start_from: null, start_to: null });
  }
}
