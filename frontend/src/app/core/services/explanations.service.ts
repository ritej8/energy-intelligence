import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { API_BASE_URL } from '../config/api-base-url.token';
import { ExplanationOut, ExplanationSummary, Page } from '../models/api.models';
import { Language } from '../models/labels';
import { ExplanationQuery } from '../query/explanations.query';
import { buildParams } from '../utils/http-params';

@Injectable({ providedIn: 'root' })
export class ExplanationsService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = inject(API_BASE_URL);

  /** GET /explanations : explications stockées (ne déclenche jamais le LLM). */
  list(query: Partial<ExplanationQuery>): Observable<Page<ExplanationSummary>> {
    return this.http.get<Page<ExplanationSummary>>(`${this.baseUrl}/explanations`, { params: buildParams({ ...query }) });
  }

  /** GET /explanations/{id} : contenu, alertes du validateur et sources citées. */
  get(id: number): Observable<ExplanationOut> {
    return this.http.get<ExplanationOut>(`${this.baseUrl}/explanations/${id}`);
  }

  /** GET /events/{id}/explanation : l'explication enregistrée, ou le statut « not_generated ». Ne déclenche jamais le LLM. */
  forEvent(eventId: number, language: Language = 'fr'): Observable<ExplanationOut> {
    return this.http.get<ExplanationOut>(`${this.baseUrl}/events/${eventId}/explanation`, { params: buildParams({ language }) });
  }

  /** POST /events/{id}/explanation : génère l'explication (peut durer jusqu'à une minute) puis la renvoie. */
  generate(eventId: number, language: Language = 'fr', force = false): Observable<ExplanationOut> {
    return this.http.post<ExplanationOut>(`${this.baseUrl}/events/${eventId}/explanation`, null, {
      params: buildParams({ language, force }),
    });
  }
}
