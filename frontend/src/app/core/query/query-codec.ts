import { ParamMap, Params } from '@angular/router';

type Kind = 'int' | 'float' | 'string' | 'bool' | 'list';

/**
 * Convertit un objet de filtres en paramètres d'URL de la page et inversement.
 *
 * Les filtres vivent dans l'URL (?priority=haute&page=2) : on peut partager un lien, le bouton « Précédent » fonctionne et
 * un rechargement de la page conserve les filtres. L'URL est la source de vérité des filtres de la page.
 */
export function createQueryCodec<T extends object>(defaults: T, kinds: { [K in keyof T]: Kind }) {
  const keys = Object.keys(defaults) as (keyof T & string)[];

  return {
    defaults,

    /** URL -> objet de filtres (une valeur absente ou invalide retombe sur la valeur par défaut). */
    parse(params: ParamMap): T {
      const query = { ...defaults } as Record<string, unknown>;
      for (const key of keys) {
        const raw = params.get(key);
        switch (kinds[key]) {
          case 'list':
            query[key] = params.getAll(key);
            break;
          case 'int':
          case 'float': {
            const value = raw === null || raw === '' ? NaN : Number(raw);
            if (!Number.isNaN(value)) {
              query[key] = kinds[key] === 'int' ? Math.trunc(value) : value;
            }
            break;
          }
          case 'bool':
            if (raw === 'true' || raw === 'false') {
              query[key] = raw === 'true';
            }
            break;
          default:
            if (raw !== null && raw !== '') {
              query[key] = raw;
            }
        }
      }
      return query as T;
    },

    /** Objet de filtres -> paramètres d'URL : on omet les valeurs vides ou égales au défaut pour garder des URL courtes. */
    serialize(query: T): Params {
      const params: Params = {};
      for (const key of keys) {
        const value = query[key] as unknown;
        const fallback = defaults[key] as unknown;
        const empty = value === null || value === undefined || value === '' || (Array.isArray(value) && value.length === 0);
        if (!empty && JSON.stringify(value) !== JSON.stringify(fallback)) {
          params[key] = value;
        }
      }
      return params;
    },
  };
}
