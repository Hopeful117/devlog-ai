import { AsyncPipe, DatePipe } from '@angular/common';
import { Component, inject, Input, OnChanges } from '@angular/core';
import {
  BehaviorSubject,
  catchError,
  exhaustMap,
  map,
  merge,
  Observable,
  of,
  shareReplay,
  startWith,
  Subject,
  switchMap,
} from 'rxjs';
import { RequestError, toRequestError } from '../../core/http/request-error';
import { FollowUpAction, FollowUpStep, SourceFollowUp } from './project-freshness.models';
import { ProjectFreshnessService } from './project-freshness.service';

type FollowUpView =
  | { readonly state: 'loading' }
  | { readonly state: 'working' }
  | {
      readonly state: 'ready';
      readonly sources: readonly SourceFollowUp[];
      readonly error?: RequestError;
    }
  | { readonly state: 'error'; readonly error: RequestError };

interface Command {
  readonly kind: 'import' | 'index';
  readonly sourceId: string;
}

const STEP_LABELS: Record<FollowUpStep['step'], string> = {
  OBSERVE: 'Repository',
  IMPORT: 'Commit history',
  ADR_INDEX: 'ADR search index',
};

const CAUSES: Record<string, string> = {
  SOURCE_UNREACHABLE: 'The repository cannot be reached.',
  WORKSPACE_PERMISSION: 'DevLog may not read or write its local copy.',
  REVISION_MISSING: 'The commit is missing from the local copy.',
  HISTORY_DIVERGED: 'The Git history was rewritten.',
  GIT_TIMEOUT: 'Git took too long to answer.',
  EMBEDDING_FAILED: 'The embedding provider did not return a usable result.',
  INDEX_BUDGET_EXCEEDED: 'The documents exceed the indexing budget.',
  CONTENT_BLOCKED: 'A document holds content that must not be sent to a provider.',
  EMBEDDING_QUOTA_SUSPENDED: 'The embedding quota is suspended.',
  EMBEDDING_NOT_CONFIGURED: 'No embedding provider is configured.',
  IMPORT_NEEDED: 'The latest commits are not imported.',
  INDEX_NOT_STARTED: 'No index was started for this version.',
};

const ACTIONS: Record<FollowUpAction, string> = {
  NONE: '',
  IMPORT_AGAIN: 'Import the history again.',
  START_INDEX: 'Start the index.',
  CHECK_ACCESS: 'Check the repository address, its access and the local copy.',
  CHECK_CONFIGURATION: 'Check the embedding configuration, quota and budget.',
  REVIEW_HISTORY: 'DevLog keeps the previous history. Review the rewrite before going further.',
  REVIEW_CONTENT: 'Remove the sensitive content from the document.',
};

/** Story 0319: shows only the steps that need an explanation. Reading never starts any work. */
@Component({
  selector: 'app-project-follow-up-section',
  imports: [AsyncPipe, DatePipe],
  templateUrl: './project-follow-up-section.html',
  styleUrl: './project-follow-up-section.scss',
})
export class ProjectFollowUpSection implements OnChanges {
  @Input({ required: true }) projectId = '';
  /** Only the project owner may write; hidden unless the page knows the caller is the owner. */
  @Input() canWrite = false;

  private readonly service = inject(ProjectFreshnessService);
  private readonly loads = new BehaviorSubject('');
  private readonly commands = new Subject<Command>();

  readonly view$: Observable<FollowUpView> = merge(
    this.loads.pipe(
      switchMap((projectId) =>
        projectId
          ? this.load().pipe(startWith<FollowUpView>({ state: 'loading' }))
          : of<FollowUpView>({ state: 'loading' }),
      ),
    ),
    this.commands.pipe(
      exhaustMap((command) =>
        (command.kind === 'import'
          ? this.service.importHistory(command.sourceId)
          : this.service.startAdrIndex(this.projectId, command.sourceId)
        ).pipe(
          map(() => undefined),
          catchError((error: unknown) => of(toRequestError(error, 'source'))),
          switchMap((error) => this.load(error)),
          startWith<FollowUpView>({ state: 'working' }),
        ),
      ),
    ),
  ).pipe(shareReplay({ bufferSize: 1, refCount: true }));

  ngOnChanges(): void {
    if (this.projectId !== this.loads.value) this.loads.next(this.projectId);
  }

  notable(source: SourceFollowUp): readonly FollowUpStep[] {
    return source.steps.filter((step) => step.state !== 'OK');
  }

  label(step: FollowUpStep): string {
    return STEP_LABELS[step.step];
  }

  sentence(step: FollowUpStep): string {
    const cause = step.code ? (CAUSES[step.code] ?? 'An unexpected error occurred.') : '';
    switch (step.state) {
      case 'DISABLED':
        return 'Automatic follow-up is off.';
      case 'RUNNING':
        return 'In progress.';
      case 'WAITING':
        return cause || 'Waiting for the previous step.';
      case 'RETRYING':
        return `${cause} DevLog will try again.`;
      default:
        return cause;
    }
  }

  advice(step: FollowUpStep): string {
    return ACTIONS[step.action] ?? '';
  }

  /** A person who fixed the cause can start at once instead of waiting for the next attempt. */
  command(step: FollowUpStep): Command['kind'] | null {
    if (step.state !== 'ATTENTION' || step.action.startsWith('REVIEW')) return null;
    if (step.step === 'OBSERVE' || step.code === 'EMBEDDING_QUOTA_SUSPENDED') return null;
    return step.step === 'IMPORT' || step.action === 'IMPORT_AGAIN' ? 'import' : 'index';
  }

  run(kind: Command['kind'], sourceId: string): void {
    this.commands.next({ kind, sourceId });
  }

  private load(error?: RequestError): Observable<FollowUpView> {
    return this.service.getOverview(this.projectId).pipe(
      map((overview): FollowUpView => ({ state: 'ready', sources: overview.followUp, error })),
      catchError((failure: unknown) =>
        of<FollowUpView>({ state: 'error', error: toRequestError(failure, 'project') }),
      ),
    );
  }
}
