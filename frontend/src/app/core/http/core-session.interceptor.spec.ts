import { HttpClient, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import Keycloak from 'keycloak-js';

import {
  coreSessionInterceptor,
  NOT_SIGNED_IN_MESSAGE,
  SESSION_NOT_RENEWED_MESSAGE,
} from './core-session.interceptor';
import { RequestError, toRequestError } from './request-error';

interface Session {
  authenticated: boolean;
  token?: string;
  updateToken: () => Promise<boolean>;
  isTokenExpired: () => boolean;
}

describe('coreSessionInterceptor', () => {
  function setup(session: Partial<Session>) {
    const keycloak: Session = {
      authenticated: true,
      token: 'current',
      updateToken: () => Promise.resolve(false),
      isTokenExpired: () => false,
      ...session,
    };
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(withInterceptors([coreSessionInterceptor])),
        provideHttpClientTesting(),
        { provide: Keycloak, useValue: keycloak },
      ],
    });
    return {
      keycloak,
      http: TestBed.inject(HttpClient),
      backend: TestBed.inject(HttpTestingController),
    };
  }

  const settle = () => new Promise((resolve) => setTimeout(resolve));

  afterEach(() => TestBed.inject(HttpTestingController).verify());

  it('sends the renewed token', async () => {
    const { keycloak, http, backend } = setup({});
    keycloak.updateToken = () => {
      keycloak.token = 'renewed';
      return Promise.resolve(true);
    };
    http.get('/api/v1/projects').subscribe();
    await settle();
    const { request } = backend.expectOne('/api/v1/projects');
    expect(request.headers.get('Authorization')).toBe('Bearer renewed');
  });

  it('keeps using a token that is still valid when its renewal fails', async () => {
    const { http, backend } = setup({ updateToken: () => Promise.reject(new Error('offline')) });
    http.get('/api/v1/projects').subscribe();
    await settle();
    const { request } = backend.expectOne('/api/v1/projects');
    expect(request.headers.get('Authorization')).toBe('Bearer current');
  });

  it('does not call Core once the session has ended', async () => {
    const { keycloak, http, backend } = setup({});
    keycloak.updateToken = () => {
      keycloak.authenticated = false;
      keycloak.token = undefined;
      return Promise.reject(new Error('invalid_grant'));
    };
    let failure: RequestError | undefined;
    http.get('/api/v1/projects').subscribe({ error: (e) => (failure = toRequestError(e)) });
    await settle();
    backend.expectNone('/api/v1/projects');
    expect(failure).toEqual({
      kind: 'unauthenticated',
      message: NOT_SIGNED_IN_MESSAGE,
      status: 401,
    });
  });

  it('does not call Core when sign-in never completed', async () => {
    const { http, backend } = setup({
      authenticated: false,
      token: undefined,
      updateToken: () => Promise.reject(new Error('no refresh token available')),
    });
    let failure: RequestError | undefined;
    http.get('/api/v1/projects').subscribe({ error: (e) => (failure = toRequestError(e)) });
    await settle();
    backend.expectNone('/api/v1/projects');
    expect(failure?.message).toBe(NOT_SIGNED_IN_MESSAGE);
  });

  it('does not send an expired token when the sign-in service does not answer', async () => {
    const { http, backend } = setup({
      updateToken: () => Promise.reject(new Error('503')),
      isTokenExpired: () => true,
    });
    let failure: RequestError | undefined;
    http.get('/api/v1/projects').subscribe({ error: (e) => (failure = toRequestError(e)) });
    await settle();
    backend.expectNone('/api/v1/projects');
    expect(failure?.message).toBe(SESSION_NOT_RENEWED_MESSAGE);
  });

  it('never sends the token outside the Core API', () => {
    const { http, backend } = setup({});
    http.get('/assets/logo.svg').subscribe();
    const { request } = backend.expectOne('/assets/logo.svg');
    expect(request.headers.has('Authorization')).toBe(false);
  });
});
