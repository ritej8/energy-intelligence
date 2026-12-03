import { Priority, SortOrder } from '../models/labels';
import { createQueryCodec } from './query-codec';

export type EventSort = 'priority' | 'start' | 'max_score' | 'duration_hours';

/** Filtres de la liste des événements. Les noms des champs sont ceux des paramètres de l'API (GET /events). */
export interface EventQuery {
  page: number;
  page_size: number;
  priority: Priority[];
  building_id: number | null;
  site_id: number | null;
  incident_id: number | null;
  primary_use: string | null;
  cat_forme: string | null;
  cat_duree: string | null;
  cat_portee: string | null;
  cat_moment: string | null;
  flat_reading: boolean | null;
  has_explanation: boolean | null;
  min_score: number | null;
  start_from: string | null;
  start_to: string | null;
  sort_by: EventSort;
  order: SortOrder;
}

export const EVENT_QUERY = createQueryCodec<EventQuery>(
  {
    page: 1, page_size: 25, priority: [], building_id: null, site_id: null, incident_id: null, primary_use: null,
    cat_forme: null, cat_duree: null, cat_portee: null, cat_moment: null, flat_reading: null, has_explanation: null,
    min_score: null, start_from: null, start_to: null, sort_by: 'priority', order: 'desc',
  },
  {
    page: 'int', page_size: 'int', priority: 'list', building_id: 'int', site_id: 'int', incident_id: 'int',
    primary_use: 'string', cat_forme: 'string', cat_duree: 'string', cat_portee: 'string', cat_moment: 'string',
    flat_reading: 'bool', has_explanation: 'bool', min_score: 'float', start_from: 'string', start_to: 'string',
    sort_by: 'string', order: 'string',
  },
);
