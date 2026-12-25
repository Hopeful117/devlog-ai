import { AsyncPipe } from '@angular/common';
import { Component, inject, Input, OnChanges } from '@angular/core';
import { Router } from '@angular/router';
import {
  catchError,
  distinctUntilChanged,
  exhaustMap,
  map,
  of,
  ReplaySubject,
  shareReplay,
  startWith,
  Subject,
  switchMap,
  tap,
} from 'rxjs';
import { toRequestError } from '../../core/http/request-error';
import { LoadingIndicator } from '../../shared/components/loading-indicator';
import { ReadOnlyNotice } from '../../shared/components/read-only-notice';
import { ProjectService } from '../projects/project.service';
import { CreateDeliverableRequest } from './deliverable.models';
import { DeliverableForm } from './deliverable-form';
import { DeliverableService } from './deliverable.service';

@Component({
  selector: 'app-analysis-deliverable-panel',
  imports: [AsyncPipe, DeliverableForm, LoadingIndicator, ReadOnlyNotice],
  templateUrl: './analysis-deliverable-panel.html',
  styleUrl: './analysis-deliverable-panel.scss',
})
export class AnalysisDeliverablePanel implements OnChanges {
  @Input({ required: true }) projectId = '';
  @Input({ required: true }) analysisId = '';
  private readonly service = inject(DeliverableService);
  private readonly router = inject(Router);
  private readonly requests = new Subject<CreateDeliverableRequest>();
  private readonly projects = inject(ProjectService);
  private readonly projectIds = new ReplaySubject<string>(1);
  showForm = false;
  readonly access$ = this.projectIds.pipe(
    distinctUntilChanged(),
    switchMap((projectId) => this.projects.getAccess(projectId)),
    shareReplay({ bufferSize: 1, refCount: true }),
  );
  readonly generation$ = this.requests.pipe(
    exhaustMap((request) =>
      this.service.generate(request).pipe(
        tap((created) => void this.router.navigate(['/deliverables', created.id])),
        map(() => ({ state: 'success' as const })),
        catchError((error: unknown) =>
          of({ state: 'error' as const, error: toRequestError(error, 'deliverable') }),
        ),
        startWith({ state: 'pending' as const }),
      ),
    ),
    startWith({ state: 'idle' as const }),
    shareReplay({ bufferSize: 1, refCount: true }),
  );
  ngOnChanges(): void {
    this.projectIds.next(this.projectId);
  }
  generate(request: CreateDeliverableRequest): void {
    this.requests.next(request);
  }
}
