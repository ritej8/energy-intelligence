import { firstValueFrom, of, throwError, toArray } from 'rxjs';
import { ApiError } from '../http/api-error';
import { isEmptyPage, toLoadState } from './load-state';

describe('toLoadState', () => {
  it('émet loading puis loaded', async () => {
    const states = await firstValueFrom(toLoadState(of(42)).pipe(toArray()));
    expect(states).toEqual([{ status: 'loading' }, { status: 'loaded', data: 42 }]);
  });

  it("transforme une erreur en état 'error' sans casser le flux", async () => {
    const states = await firstValueFrom(toLoadState(throwError(() => new ApiError(404, 'not_found', 'x'))).pipe(toArray()));
    expect(states.length).toBe(2);
    expect(states[0]).toEqual({ status: 'loading' });
    expect(states[1].status).toBe('error');
    expect((states[1] as { error: ApiError }).error.code).toBe('not_found');
  });

  it('isEmptyPage : vrai seulement pour une page chargée sans ligne', () => {
    expect(isEmptyPage({ status: 'loaded', data: { items: [] } })).toBe(true);
    expect(isEmptyPage({ status: 'loaded', data: { items: [1] } })).toBe(false);
    expect(isEmptyPage({ status: 'loading' })).toBe(false);
  });
});
