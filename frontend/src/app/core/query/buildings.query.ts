import { SortOrder } from '../models/labels';
import { createQueryCodec } from './query-codec';

export type BuildingSort = 'building_id' | 'n_events' | 'n_high';

export interface BuildingQuery {
  page: number;
  page_size: number;
  q: string | null;
  site_id: number | null;
  primary_use: string | null;
  has_events: boolean | null;
  sort_by: BuildingSort;
  order: SortOrder;
}

export const BUILDING_QUERY = createQueryCodec<BuildingQuery>(
  { page: 1, page_size: 25, q: null, site_id: null, primary_use: null, has_events: null, sort_by: 'n_events', order: 'desc' },
  { page: 'int', page_size: 'int', q: 'string', site_id: 'int', primary_use: 'string', has_events: 'bool', sort_by: 'string', order: 'string' },
);
