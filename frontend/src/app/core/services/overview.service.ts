import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { API_BASE_URL } from '../config/api-base-url.token';
import { ByUse, Overview, Timeline } from '../models/api.models';
import { buildParams } from '../utils/http-params';

export type Bucket = 'day' | 'week' | 'month';

/** Endpoints du tableau de bord : /overview, /overview/timeline, /overview/by-use. */
@Injectable({ providedIn: 'root' })
export class OverviewService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = inject(API_BASE_URL);

  getOverview(): Observable<Overview> {
    return this.http.get<Overview>(`${this.baseUrl}/overview`);
  }

  getTimeline(bucket: Bucket): Observable<Timeline> {
    return this.http.get<Timeline>(`${this.baseUrl}/overview/timeline`, { params: buildParams({ bucket }) });
  }

  getByUse(): Observable<ByUse> {
    return this.http.get<ByUse>(`${this.baseUrl}/overview/by-use`);
  }
}
