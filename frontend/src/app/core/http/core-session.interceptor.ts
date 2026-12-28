import { HttpErrorResponse, HttpInterceptorFn, HttpRequest } from '@angular/common/http';
import { inject } from '@angular/core';
import Keycloak from 'keycloak-js';
import { from, switchMap, throwError } from 'rxjs';

export const NOT_SIGNED_IN_MESSAGE =
  'You are not signed in to DevLog. Reload the page if the sign-in page does not open.';
export const SESSION_NOT_RENEWED_MESSAGE =
  'Your session could not be renewed because the sign-in service did not answer. Please try again.';

const CORE_API = /\/api\//;

/**
 * Sends the bearer token to Core, and only while it is usable. A request without a valid token can
 * only be refused, so it fails here with the reason instead of reaching Core.
 */
export const coreSessionInterceptor: HttpInterceptorFn = (request, next) => {
  if (!CORE_API.test(request.url)) return next(request);

  const keycloak = inject(Keycloak);
  // A failed renewal does not matter while the current token is still valid.
  return from(keycloak.updateToken().catch(() => false)).pipe(
    switchMap(() => {
      // Either sign-in never completed, or Keycloak refused the renewal: keycloak-js then drops the
      // token and opens the sign-in page.
      if (!keycloak.authenticated || !keycloak.token) {
        return throwError(() => unauthenticated(request, NOT_SIGNED_IN_MESSAGE));
      }
      if (keycloak.isTokenExpired(0)) {
        return throwError(() => unauthenticated(request, SESSION_NOT_RENEWED_MESSAGE));
      }
      return next(request.clone({ setHeaders: { Authorization: `Bearer ${keycloak.token}` } }));
    }),
  );
};

function unauthenticated(request: HttpRequest<unknown>, message: string): HttpErrorResponse {
  return new HttpErrorResponse({ status: 401, url: request.url, error: { message } });
}
