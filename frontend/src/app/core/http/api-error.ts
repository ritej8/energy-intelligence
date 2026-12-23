import { HttpErrorResponse } from '@angular/common/http';
import { ErrorDetail, ErrorResponse } from '../models/api.models';

/** Erreur de l'API sous une forme unique : le même objet, quel que soit le code HTTP. */
export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string,
    message: string,
    public readonly details: ErrorDetail[] = [],
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

function isApiErrorBody(body: unknown): body is ErrorResponse {
  return typeof body === 'object' && body !== null && 'code' in body && 'message' in body;
}

/** Convertit n'importe quelle erreur en ApiError. Le corps d'erreur de l'API a toujours la forme {code, message, details}. */
export function toApiError(error: unknown): ApiError {
  if (error instanceof ApiError) {
    return error;
  }
  if (error instanceof HttpErrorResponse) {
    if (error.status === 0) {
      return new ApiError(0, 'network_error', "Impossible de joindre l'API. Est-elle démarrée ?");
    }
    if (isApiErrorBody(error.error)) {
      return new ApiError(error.status, error.error.code, error.error.message, error.error.details ?? []);
    }
    return new ApiError(error.status, 'http_error', `Erreur HTTP ${error.status}.`);
  }
  return new ApiError(-1, 'unexpected_error', 'Une erreur inattendue est survenue.');
}

/** Texte d'aide affiché sous le message, selon le code d'erreur. */
export function errorHint(error: ApiError): string | null {
  switch (error.code) {
    case 'network_error':
      return 'Démarrez le backend (uvicorn backend.app.main:app --reload) puis réessayez.';
    case 'no_active_run':
      return "Importez d'abord un export de la Phase 3 dans la base.";
    case 'database_unavailable':
      return 'Vérifiez que PostgreSQL est démarré (docker compose up -d db).';
    case 'llm_not_configured':
      return 'Les explications déjà générées restent consultables ; seule la génération est indisponible.';
    default:
      return null;
  }
}

/**
 * Message affiché à l'utilisateur, en français, selon le CODE d'erreur renvoyé par l'API (les messages de l'API sont en anglais
 * et destinés aux développeurs). Un code inconnu retombe sur le message de l'API.
 */
export function errorMessage(error: ApiError): string {
  switch (error.code) {
    case 'network_error':
      return error.message;
    case 'not_found':
      return "Cet élément est introuvable dans l'export actif.";
    case 'validation_error':
      return 'Les paramètres de la demande sont invalides.';
    case 'no_active_run':
      return "Aucun export de la Phase 3 n'est chargé.";
    case 'database_unavailable':
      return 'La base de données est momentanément indisponible.';
    case 'llm_not_configured':
      return "Le service d'explication n'est pas configuré.";
    case 'replay_engine_unavailable':
      return 'Le worker de replay est actuellement indisponible.';
    case 'simulation_state_conflict':
      return "Cette action n'est pas autorisée dans l'état actuel de la simulation.";
    case 'internal_error':
      return 'Le serveur a rencontré une erreur inattendue.';
    default:
      return error.message;
  }
}
