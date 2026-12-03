import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { API_BASE_URL } from '../config/api-base-url.token';
import { EventDetail, EventSummary, EventWindow, Page } from '../models/api.models';
import { EventQuery } from '../query/events.query';
import { buildParams } from '../utils/http-params';

@Injectable({ providedIn: 'root' })
export class EventsService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = inject(API_BASE_URL);

  /** GET /events : les noms des champs de EventQuery sont ceux des paramètres de l'API. */
  list(query: Partial<EventQuery>): Observable<Page<EventSummary>> {
    return this.http.get<Page<EventSummary>>(`${this.baseUrl}/events`, { params: buildParams({ ...query }) });
  }

  /** GET /events/{id} : l'événement, son incident et sa preuve (Evidence Record) complète. */
  get(id: number): Observable<EventDetail> {
    return this.http.get<EventDetail>(`${this.baseUrl}/events/${id}`);
  }

  /** GET /events/{id}/window : mesures avant, pendant et après l'événement (heures mesurées seulement). */
  window(id: number, beforeHours: number, afterHours: number): Observable<EventWindow> {
    return this.http.get<EventWindow>(`${this.baseUrl}/events/${id}/window`, {
      params: buildParams({ before_hours: beforeHours, after_hours: afterHours, resolution: 'hourly' }),
    });
  }
}
