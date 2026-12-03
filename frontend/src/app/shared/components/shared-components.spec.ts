import { Component, Type } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { ApiError } from '../../core/http/api-error';
import { EventSummary } from '../../core/models/api.models';
import { EventsTableComponent } from './events-table.component';
import { PaginationComponent } from './pagination.component';
import { PriorityBadgeComponent } from './priority-badge.component';
import { ScoreBarComponent } from './score-bar.component';
import { SortChange, SortHeaderComponent } from './sort-header.component';
import { StateMessageComponent } from './state-message.component';
import { StatusBadgeComponent } from './status-badge.component';

function render<T>(type: Type<T>, inputs: Record<string, unknown> = {}) {
  const fixture = TestBed.createComponent(type);
  for (const [name, value] of Object.entries(inputs)) {
    fixture.componentRef.setInput(name, value);
  }
  fixture.detectChanges();
  return fixture;
}
const text = (element: HTMLElement) => (element.textContent ?? '').replace(/\s+/g, ' ').trim();

describe('PriorityBadgeComponent (@Input + [ngClass] + *ngIf)', () => {
  it.each(['haute', 'moyenne', 'faible'] as const)('affiche %s avec la classe correspondante', (level) => {
    const fixture = render(PriorityBadgeComponent, { level });
    const badge = fixture.nativeElement.querySelector('.badge') as HTMLElement;
    expect(badge.classList).toContain(`badge-${level}`);
    expect(text(badge)).toBe(level);
  });

  it("n'affiche rien sans valeur", () => {
    expect(render(PriorityBadgeComponent, { level: null }).nativeElement.querySelector('.badge')).toBeNull();
  });
});

describe('StatusBadgeComponent', () => {
  it.each([
    ['ok', 'badge-ok', 'Générée'],
    ['ok_with_issues', 'badge-warn', 'alertes'],
    ['provider_error', 'badge-error', 'Échec'],
    ['validation_error', 'badge-error', 'invalide'],
    ['not_generated', 'badge-neutral', 'Non générée'],
  ] as const)('%s', (status, css, label) => {
    const badge = render(StatusBadgeComponent, { status }).nativeElement.querySelector('.badge') as HTMLElement;
    expect(badge.classList).toContain(css);
    expect(text(badge)).toContain(label);
  });
});

describe('ScoreBarComponent ([ngStyle])', () => {
  it('règle la largeur de la barre et borne les valeurs hors de 0..1', () => {
    const width = (value: number) => (render(ScoreBarComponent, { value }).nativeElement.querySelector('.fill') as HTMLElement).style.width;
    expect(width(0.5)).toBe('50%');
    expect(width(1.7)).toBe('100%');
    expect(width(-1)).toBe('0%');
  });
});

describe('PaginationComponent (@Input / @Output)', () => {
  it('affiche la plage et émet la page demandée', () => {
    const fixture = render(PaginationComponent, { page: 2, pageSize: 25, total: 60 });
    const pager = fixture.nativeElement as HTMLElement;
    expect(text(pager)).toContain('26–50 sur 60');
    expect(text(pager)).toContain('Page 2 / 3');
    const emitted: number[] = [];
    fixture.componentInstance.pageChange.subscribe((page: number) => emitted.push(page));
    const [previous, next] = Array.from(pager.querySelectorAll('button')) as HTMLButtonElement[];
    next.click();
    previous.click();
    expect(emitted).toEqual([3, 1]);
  });

  it('désactive Précédent sur la première page et Suivant sur la dernière', () => {
    const first = render(PaginationComponent, { page: 1, pageSize: 25, total: 60 }).nativeElement as HTMLElement;
    const [previous] = Array.from(first.querySelectorAll('button')) as HTMLButtonElement[];
    expect(previous.disabled).toBe(true);
    const last = render(PaginationComponent, { page: 3, pageSize: 25, total: 60 }).nativeElement as HTMLElement;
    const buttons = Array.from(last.querySelectorAll('button')) as HTMLButtonElement[];
    expect(buttons[buttons.length - 1].disabled).toBe(true);
  });

  it('émet la nouvelle taille de page et se cache quand il n\'y a aucun résultat', () => {
    const fixture = render(PaginationComponent, { page: 1, pageSize: 25, total: 60 });
    let size = 0;
    fixture.componentInstance.pageSizeChange.subscribe((s: number) => (size = s));
    const select = fixture.nativeElement.querySelector('select') as HTMLSelectElement;
    select.value = '50';
    select.dispatchEvent(new Event('change'));
    expect(size).toBe(50);
    expect(render(PaginationComponent, { total: 0 }).nativeElement.querySelector('nav')).toBeNull();
  });
});

@Component({
  imports: [SortHeaderComponent],
  template: `<table><thead><tr>
    <th app-sort-header label="Score" field="max_score" [sortBy]="sortBy" [order]="order" (sortChange)="changes.push($event)"></th>
    <th app-sort-header label="Début" field="start" [enabled]="false"></th>
  </tr></thead></table>`,
})
class SortHost {
  sortBy: string | null = 'max_score';
  order: 'asc' | 'desc' = 'desc';
  changes: SortChange[] = [];
}

describe('SortHeaderComponent (attribut sur <th>)', () => {
  it('inverse l\'ordre sur la colonne déjà triée, et trie en décroissant sur une autre', () => {
    const fixture = TestBed.createComponent(SortHost);
    fixture.detectChanges();
    const button = fixture.nativeElement.querySelector('th button') as HTMLButtonElement;
    expect(text(button)).toContain('▼');
    button.click();
    fixture.componentInstance.sortBy = 'start';
    fixture.detectChanges();
    button.click();
    expect(fixture.componentInstance.changes).toEqual([
      { sortBy: 'max_score', order: 'asc' },
      { sortBy: 'max_score', order: 'desc' },
    ]);
  });

  it('affiche un simple titre quand le tri est désactivé', () => {
    const fixture = TestBed.createComponent(SortHost);
    fixture.detectChanges();
    const headers = fixture.nativeElement.querySelectorAll('th');
    expect(headers[1].querySelector('button')).toBeNull();
    expect(text(headers[1])).toBe('Début');
  });
});

describe('StateMessageComponent (chargement, erreur, vide)', () => {
  it('affiche le chargement', () => {
    expect(text(render(StateMessageComponent, { state: { status: 'loading' } }).nativeElement)).toContain('Chargement');
  });

  it("affiche l'erreur en français avec un conseil, et le bouton Réessayer émet", () => {
    const error = new ApiError(503, 'no_active_run', 'English message');
    const fixture = render(StateMessageComponent, { state: { status: 'error', error } });
    const content = text(fixture.nativeElement);
    expect(content).toContain("Aucun export de la Phase 3 n'est chargé.");
    expect(content).not.toContain('English message');
    expect(content).toContain('Importez');
    let retried = 0;
    fixture.componentInstance.retry.subscribe(() => retried++);
    (fixture.nativeElement.querySelector('button') as HTMLButtonElement).click();
    expect(retried).toBe(1);
  });

  it('affiche « vide » seulement quand rien ne charge et qu\'il n\'y a pas d\'erreur', () => {
    expect(text(render(StateMessageComponent, { empty: true, emptyText: 'Rien ici.' }).nativeElement)).toContain('Rien ici.');
    expect(text(render(StateMessageComponent, { empty: true, loading: true }).nativeElement)).not.toContain('Aucun résultat');
  });
});

describe('EventsTableComponent (*ngFor, [ngClass], @Input)', () => {
  const event = (id: number, priority: EventSummary['priority']): EventSummary => ({
    id, export_event_id: id, incident_id: 1, building_id: 1000 + id, site_id: 1, primary_use: 'Office', start: '2016-02-24T02:00:00',
    end: '2016-02-24T05:00:00', duration_hours: 4, max_score: 0.97, priority, priority_points: 7, category: 'x', cat_forme: 'pic',
    cat_duree: 'courte', cat_portee: 'propre au bâtiment', cat_moment: 'nuit', has_explanation: id === 1,
  } as EventSummary);

  beforeEach(() => TestBed.configureTestingModule({ providers: [provideRouter([])] }));

  it('affiche une ligne par événement avec la priorité fournie par l\'API (jamais recalculée)', () => {
    const fixture = render(EventsTableComponent, { events: [event(1, 'haute'), event(2, 'faible')] });
    const rows = Array.from(fixture.nativeElement.querySelectorAll('tbody tr')) as HTMLElement[];
    expect(rows.length).toBe(2);
    expect(rows[0].classList).toContain('row-haute');
    expect(rows[1].classList).toContain('row-faible');
    expect(text(rows[0])).toContain('haute');
    expect(text(rows[0])).toContain('7 pts');
  });

  it('lie chaque ligne à la page de l\'événement et du bâtiment', () => {
    const fixture = render(EventsTableComponent, { events: [event(1, 'haute')] });
    const links = Array.from(fixture.nativeElement.querySelectorAll('tbody a')) as HTMLAnchorElement[];
    expect(links.map((a) => a.getAttribute('href'))).toEqual(['/events/1', '/buildings/1001']);
  });

  it('le mode compact et hideBuilding retirent des colonnes', () => {
    const full = render(EventsTableComponent, { events: [event(1, 'haute')] });
    const compact = render(EventsTableComponent, { events: [event(1, 'haute')], compact: true, hideBuilding: true });
    const headers = (f: typeof full) => Array.from(f.nativeElement.querySelectorAll('th')).map((th) => text(th as HTMLElement));
    expect(headers(full)).toContain('Bâtiment');
    expect(headers(full)).toContain('Site');
    expect(headers(compact)).not.toContain('Bâtiment');
    expect(headers(compact)).not.toContain('Site');
  });

  it('émet le tri demandé quand le tableau est triable', () => {
    const fixture = render(EventsTableComponent, { events: [event(1, 'haute')], sortable: true, sortBy: 'priority', order: 'desc' });
    const changes: SortChange[] = [];
    fixture.componentInstance.sortChange.subscribe((c: SortChange) => changes.push(c));
    const button = Array.from(fixture.nativeElement.querySelectorAll('th button')).find((b) => text(b as HTMLElement).includes('Score max')) as HTMLButtonElement;
    button.click();
    expect(changes).toEqual([{ sortBy: 'max_score', order: 'desc' }]);
  });
});
