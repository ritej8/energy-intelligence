import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { API_BASE_URL } from '../config/api-base-url.token';
import { BuildingDetail, BuildingSummary, EventSummary, Page, ReadingsResponse } from '../models/api.models';
import { BuildingQuery } from '../query/buildings.query';
import { buildParams } from '../utils/http-params';

export interface ReadingsQuery {
  start?: string | null;
  end?: string | null;
  resolution: 'hourly' | 'daily';
}

@Injectable({ providedIn: 'root' })
export class BuildingsService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = inject(API_BASE_URL);

  list(query: Partial<BuildingQuery>): Observable<Page<BuildingSummary>> {
    return this.http.get<Page<BuildingSummary>>(`${this.baseUrl}/buildings`, { params: buildParams({ ...query }) });
  }

  get(id: number): Observable<BuildingDetail> {
    return this.http.get<BuildingDetail>(`${this.baseUrl}/buildings/${id}`);
  }

  /** GET /buildings/{id}/readings : heures mesurées uniquement, plus les trous et la couverture. */
  readings(id: number, query: ReadingsQuery): Observable<ReadingsResponse> {
    return this.http.get<ReadingsResponse>(`${this.baseUrl}/buildings/${id}/readings`, {
      params: buildParams({ start: query.start, end: query.end, resolution: query.resolution }),
    });
  }

  events(id: number, page: number, pageSize: number): Observable<Page<EventSummary>> {
    return this.http.get<Page<EventSummary>>(`${this.baseUrl}/buildings/${id}/events`, {
      params: buildParams({ page, page_size: pageSize, sort_by: 'start', order: 'desc' }),
    });
  }
}
