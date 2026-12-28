import { bootstrapApplication } from '@angular/platform-browser';
import { appConfig, e2eMode } from './app/app.config';
import { App } from './app/app';
import { canonicalAddress } from './app/core/config/canonical-address';
import { environment } from './environments/environment';

const address = e2eMode ? null : canonicalAddress(location.href, environment.canonicalHostname);

if (address) {
  location.replace(address);
} else {
  bootstrapApplication(App, appConfig).catch((err) => console.error(err));
}
