import { Priority, SortOrder } from '../models/labels';
import { createQueryCodec } from './query-codec';

export type IncidentSort = 'priority' | 'start' | 'n_buildings' | 'duration_hours';

export interface IncidentQuery {
  page: number;
  page_size: number;
  priority: Priority[];
  site_id: number | null;
  min_buildings: number | null;
  start_from: string | null;
  start_to: string | null;
  sort_by: IncidentSort;
  order: SortOrder;
}

export const INCIDENT_QUERY = createQueryCodec<IncidentQuery>(
  { page: 1, page_size: 25, priority: [], site_id: null, min_buildings: null, start_from: null, start_to: null, sort_by: 'priority', order: 'desc' },
  { page: 'int', page_size: 'int', priority: 'list', site_id: 'int', min_buildings: 'int', start_from: 'string', start_to: 'string', sort_by: 'string', order: 'string' },
);
