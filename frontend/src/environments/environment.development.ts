import { AppEnvironment } from '../app/core/config/app-environment';

export const environment: AppEnvironment = {
  backendBaseUrl: '',
  canonicalHostname: null,
  analysisPollingIntervalMs: 2000,
  organizerBaseUrl: 'http://127.0.0.1:14200',
  oidc: {
    url: 'http://devlog.localhost:18084',
    realm: 'devlog',
    clientId: 'devlog-core',
  },
};
