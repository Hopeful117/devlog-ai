import { InjectionToken } from '@angular/core';

export interface AppEnvironment {
  readonly backendBaseUrl: string;
  /** The host name sign-in accepts; null keeps the address the application was opened with. */
  readonly canonicalHostname: string | null;
  readonly analysisPollingIntervalMs: number;
  readonly organizerBaseUrl: string;
  readonly oidc: {
    readonly url: string;
    readonly realm: string;
    readonly clientId: string;
  };
}

export const APP_ENVIRONMENT = new InjectionToken<AppEnvironment>('APP_ENVIRONMENT');
