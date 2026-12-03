import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { API_BASE_URL } from '../config/api-base-url.token';
import { IncidentDetail, IncidentExplanations, IncidentSummary, Page } from '../models/api.models';
import { Language } from '../models/labels';
import { IncidentQuery } from '../query/incidents.query';
import { buildParams } from '../utils/http-params';

@Injectable({ providedIn: 'root' })
export class IncidentsService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = inject(API_BASE_URL);

  list(query: Partial<IncidentQuery>): Observable<Page<IncidentSummary>> {
    return this.http.get<Page<IncidentSummary>>(`${this.baseUrl}/incidents`, { params: buildParams({ ...query }) });
  }

  /** GET /incidents/{id} : le détail contient la liste des événements associés. */
  get(id: number): Observable<IncidentDetail> {
    return this.http.get<IncidentDetail>(`${this.baseUrl}/incidents/${id}`);
  }

  /** GET /incidents/{id}/explanations : une ligne par événement, « not_generated » si aucune explication n'existe. */
  explanations(id: number, language: Language = 'fr'): Observable<IncidentExplanations> {
    return this.http.get<IncidentExplanations>(`${this.baseUrl}/incidents/${id}/explanations`, { params: buildParams({ language }) });
  }
}
