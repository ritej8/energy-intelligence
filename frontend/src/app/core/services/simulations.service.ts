import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { API_BASE_URL } from '../config/api-base-url.token';
import {
  Page, SimulationCreate, SimulationEventOut, SimulationIncidentOut, SimulationOut, SimulationResults,
  SimulationSpeedUpdate,
} from '../models/api.models';
import { buildParams } from '../utils/http-params';

export type SimulationSpeed = SimulationSpeedUpdate['speed'];

export interface SimulationEventFilters {
  priority?: SimulationEventOut['priority'][];
  building_id?: number;
  site_id?: number;
  incident_id?: number;
  category?: string;
  min_score?: number;
  is_partial?: boolean;
  start_from?: string;
  start_to?: string;
  sort_by?: 'priority' | 'start' | 'max_score' | 'duration_hours';
  order?: 'asc' | 'desc';
}

export interface SimulationIncidentFilters {
  priority?: SimulationIncidentOut['priority'][];
  site_id?: number;
  min_buildings?: number;
  min_score?: number;
  is_partial?: boolean;
  start_from?: string;
  start_to?: string;
  sort_by?: 'priority' | 'start' | 'n_buildings' | 'duration_hours';
  order?: 'asc' | 'desc';
}

/** Endpoints de configuration, contrôle et consultation du replay historique. */
@Injectable({ providedIn: 'root' })
export class SimulationsService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = inject(API_BASE_URL);
  private readonly url = `${this.baseUrl}/simulations`;

  list(page = 1, pageSize = 50): Observable<Page<SimulationOut>> {
    return this.http.get<Page<SimulationOut>>(this.url, { params: buildParams({ page, page_size: pageSize }) });
  }

  get(id: number): Observable<SimulationOut> {
    return this.http.get<SimulationOut>(`${this.url}/${id}`);
  }

  create(body: SimulationCreate): Observable<SimulationOut> {
    return this.http.post<SimulationOut>(this.url, body);
  }

  start(id: number): Observable<SimulationOut> {
    return this.http.post<SimulationOut>(`${this.url}/${id}/start`, {});
  }

  pause(id: number): Observable<SimulationOut> {
    return this.http.post<SimulationOut>(`${this.url}/${id}/pause`, {});
  }

  resume(id: number): Observable<SimulationOut> {
    return this.http.post<SimulationOut>(`${this.url}/${id}/resume`, {});
  }

  stop(id: number): Observable<SimulationOut> {
    return this.http.post<SimulationOut>(`${this.url}/${id}/stop`, {});
  }

  setSpeed(id: number, speed: SimulationSpeed): Observable<SimulationOut> {
    return this.http.post<SimulationOut>(`${this.url}/${id}/speed`, { speed });
  }

  results(id: number): Observable<SimulationResults> {
    return this.http.get<SimulationResults>(`${this.url}/${id}/results`);
  }

  events(
    id: number,
    page = 1,
    pageSize = 50,
    filters: SimulationEventFilters = {},
  ): Observable<Page<SimulationEventOut>> {
    return this.http.get<Page<SimulationEventOut>>(`${this.url}/${id}/events`, {
      params: buildParams({ page, page_size: pageSize, ...filters }),
    });
  }

  incidents(
    id: number,
    page = 1,
    pageSize = 50,
    filters: SimulationIncidentFilters = {},
  ): Observable<Page<SimulationIncidentOut>> {
    return this.http.get<Page<SimulationIncidentOut>>(`${this.url}/${id}/incidents`, {
      params: buildParams({ page, page_size: pageSize, ...filters }),
    });
  }
}
