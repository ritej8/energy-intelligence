import { ExplanationStatus, Language, Priority, SortOrder } from '../models/labels';
import { createQueryCodec } from './query-codec';

export type ExplanationSort = 'created_at' | 'priority';
/** Seuls les statuts d'explications STOCKÉES sont filtrables (« non générée » n'a pas de ligne en base). */
export type StoredStatus = Exclude<ExplanationStatus, 'not_generated'>;

export interface ExplanationQuery {
  page: number;
  page_size: number;
  event_id: number | null;
  incident_id: number | null;
  building_id: number | null;
  priority: Priority[];
  status: StoredStatus[];
  language: Language | null;
  sort_by: ExplanationSort;
  order: SortOrder;
}

export const EXPLANATION_QUERY = createQueryCodec<ExplanationQuery>(
  { page: 1, page_size: 25, event_id: null, incident_id: null, building_id: null, priority: [], status: [], language: null, sort_by: 'created_at', order: 'desc' },
  { page: 'int', page_size: 'int', event_id: 'int', incident_id: 'int', building_id: 'int', priority: 'list', status: 'list', language: 'string', sort_by: 'string', order: 'string' },
);
