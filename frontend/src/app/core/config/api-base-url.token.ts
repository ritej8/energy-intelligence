import { InjectionToken } from '@angular/core';
import { environment } from '../../../environments/environment';

/**
 * Adresse de base de l'API. C'est un jeton d'injection (InjectionToken) : les services la demandent avec inject(),
 * et les tests peuvent la remplacer (par exemple pour viser l'API réelle) sans modifier le code des services.
 */
export const API_BASE_URL = new InjectionToken<string>('API_BASE_URL', {
  providedIn: 'root',
  factory: () => environment.apiUrl,
});
