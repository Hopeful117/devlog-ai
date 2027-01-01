import { HttpClient } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { Observable } from 'rxjs';

import { APP_ENVIRONMENT } from '../../core/config/app-environment';

export interface OutputAllowance {
  value: number | null;
  source: 'STORED' | 'CONFIGURED';
  operator: boolean;
  minimum: number;
  maximum: number;
}

export interface OutputAllowanceChange {
  oldValue: number | null;
  newValue: number;
  actorPrincipalId: string;
  actorClientId: string | null;
  actorKind: 'OPERATOR' | 'CLIENT_CONFIRMED';
  changedAt: string;
}

@Injectable({ providedIn: 'root' })
export class OutputAllowanceService {
  private readonly http = inject(HttpClient);
  private readonly url = `${inject(APP_ENVIRONMENT).backendBaseUrl}/api/v1/installation-settings/story-context-output-allowance`;

  get(): Observable<OutputAllowance> {
    return this.http.get<OutputAllowance>(this.url);
  }

  history(): Observable<OutputAllowanceChange[]> {
    return this.http.get<OutputAllowanceChange[]>(`${this.url}/history`);
  }

  change(value: number, expectedValue: number | null): Observable<OutputAllowance> {
    return this.http.post<OutputAllowance>(`${this.url}/changes`, { value, expectedValue });
  }
}
