import { HttpErrorResponse } from '@angular/common/http';
import { ApiError, errorHint, errorMessage, toApiError } from './api-error';

describe('toApiError', () => {
  it("convertit le corps d'erreur de l'API {code, message, details}", () => {
    const error = toApiError(new HttpErrorResponse({
      status: 422, error: { code: 'validation_error', message: 'Invalid', details: [{ field: 'page', message: 'trop petit', type: 'x' }] },
    }));
    expect(error).toBeInstanceOf(ApiError);
    expect(error.status).toBe(422);
    expect(error.code).toBe('validation_error');
    expect(error.details[0].field).toBe('page');
  });

  it('reconnaît une API injoignable (status 0)', () => {
    const error = toApiError(new HttpErrorResponse({ status: 0, error: new ProgressEvent('error') }));
    expect(error.code).toBe('network_error');
    expect(errorHint(error)).toContain('backend');
  });

  it("gère une réponse d'erreur qui n'a pas la forme de l'API (proxy, HTML...)", () => {
    const error = toApiError(new HttpErrorResponse({ status: 502, error: '<html>Bad gateway</html>' }));
    expect(error.code).toBe('http_error');
    expect(error.status).toBe(502);
  });

  it('laisse passer une ApiError et enveloppe une erreur inconnue', () => {
    const original = new ApiError(404, 'not_found', 'x');
    expect(toApiError(original)).toBe(original);
    expect(toApiError(new Error('boom')).code).toBe('unexpected_error');
  });
});

describe('errorMessage : texte français par code (les messages de l\'API sont en anglais)', () => {
  const make = (code: string, message = 'English message') => new ApiError(500, code, message);

  it.each([
    ['not_found', 'introuvable'],
    ['no_active_run', 'Aucun export'],
    ['llm_not_configured', "n'est pas configuré"],
    ['database_unavailable', 'base de données'],
    ['validation_error', 'invalides'],
    ['internal_error', 'inattendue'],
  ])('%s -> français', (code, fragment) => {
    const message = errorMessage(make(code));
    expect(message).toContain(fragment);
    expect(message).not.toContain('English message');
  });

  it('retombe sur le message de l\'API pour un code inconnu', () => {
    expect(errorMessage(make('autre', 'Quelque chose'))).toBe('Quelque chose');
  });

  it('donne un conseil pour un export absent', () => {
    expect(errorHint(make('no_active_run'))).toContain('Phase 3');
    expect(errorHint(make('inconnu'))).toBeNull();
  });
});
