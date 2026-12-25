import { AsyncPipe, JsonPipe } from '@angular/common';
import { Component, ElementRef, inject, ViewChild } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';
import {
  catchError,
  distinctUntilChanged,
  exhaustMap,
  filter,
  map,
  of,
  Observable,
  shareReplay,
  startWith,
  Subject,
  switchMap,
  tap,
} from 'rxjs';
import { toRequestError } from '../../core/http/request-error';
import { ReadOnlyNotice } from '../../shared/components/read-only-notice';
import { StatusBadge } from '../../shared/components/status-badge';
import { ProjectService } from '../projects/project.service';
import { InsightProposalService } from './insight-proposal.service';
import { decisionOrigin, InsightSeverity, ProposalReviewItem } from './insight.models';

type Decision = 'ACCEPTED' | 'REJECTED';
@Component({
  selector: 'app-proposal-review-page',
  imports: [AsyncPipe, JsonPipe, ReactiveFormsModule, ReadOnlyNotice, RouterLink, StatusBadge],
  templateUrl: './proposal-review-page.html',
  styleUrl: './proposal-review-page.scss',
})
export class ProposalReviewPage {
  private readonly pageSize = 10;
  private readonly route = inject(ActivatedRoute);
  private readonly proposals = inject(InsightProposalService);
  private readonly projects = inject(ProjectService);
  private readonly refresh = new Subject<void>();
  private readonly decisions = new Subject<{ item: ProposalReviewItem; decision: Decision }>();
  private page = 0;
  currentId: string | null = null;
  confirmation: Decision | null = null;
  readonly severities: readonly InsightSeverity[] = ['INFO', 'WARNING', 'CRITICAL'];
  @ViewChild('proposalTitle') proposalTitle?: ElementRef<HTMLElement>;
  readonly form = new FormGroup({
    comment: new FormControl('', { nonNullable: true, validators: Validators.maxLength(2000) }),
    severity: new FormControl<InsightSeverity>('INFO', { nonNullable: true }),
  });
  readonly analysisId = this.route.snapshot.paramMap.get('id') ?? '';
  readonly view$ = this.refresh.pipe(
    startWith(undefined),
    switchMap(() =>
      this.loadSequentialReviewPage(this.page).pipe(
        tap((data) => {
          this.currentId = this.resolveCurrentId(data.items);
        }),
        map((data) => ({ state: 'loaded' as const, data })),
        catchError((error: unknown) =>
          of({ state: 'error' as const, error: toRequestError(error, 'proposal') }),
        ),
        startWith({ state: 'loading' as const }),
      ),
    ),
    shareReplay({ bufferSize: 1, refCount: true }),
  );
  readonly access$ = this.view$.pipe(
    filter((view) => view.state === 'loaded'),
    map((view) => view.data.projectId),
    distinctUntilChanged(),
    switchMap((projectId) => this.projects.getAccess(projectId)),
    shareReplay({ bufferSize: 1, refCount: true }),
  );
  readonly action$ = this.decisions.pipe(
    exhaustMap(({ item, decision }) => {
      const comment = this.form.controls.comment.value.trim() || null;
      const request =
        decision === 'ACCEPTED'
          ? this.proposals.acceptProposal(item.id, {
              comment,
              insightSeverity: item.type === 'INSIGHT' ? this.form.controls.severity.value : null,
            })
          : this.proposals.rejectProposal(item.id, { comment });
      return request.pipe(
        tap(() => {
          this.currentId = null;
          this.confirmation = null;
          this.form.controls.comment.reset('');
          this.form.controls.severity.reset('INFO');
          this.refresh.next();
        }),
        map(() => ({ state: 'success' as const, decision })),
        catchError((error: unknown) => {
          const mapped = toRequestError(error, 'proposal');
          if (mapped.kind === 'conflict') this.refresh.next();
          return of({ state: 'error' as const, error: mapped, decision });
        }),
        startWith({ state: 'pending' as const, decision }),
      );
    }),
    startWith({ state: 'idle' as const }),
    shareReplay({ bufferSize: 1, refCount: true }),
  );
  select(item: ProposalReviewItem): void {
    this.currentId = item.id;
    this.confirmation = null;
  }
  current(items: readonly ProposalReviewItem[]): ProposalReviewItem | undefined {
    return items.find((item) => item.id === this.currentId) ?? items[0];
  }
  decide(item: ProposalReviewItem): void {
    if (this.confirmation && this.form.valid)
      this.decisions.next({ item, decision: this.confirmation });
    else this.form.markAllAsTouched();
  }
  hasSecondaryQueue(items: readonly ProposalReviewItem[]): boolean {
    return items.length > 1;
  }
  reviewedCount(counts: { readonly accepted: number; readonly rejected: number }): number {
    return counts.accepted + counts.rejected;
  }
  progressPercent(counts: {
    readonly total: number;
    readonly accepted: number;
    readonly rejected: number;
  }): number {
    return counts.total === 0 ? 0 : Math.round((this.reviewedCount(counts) / counts.total) * 100);
  }
  readonly decisionOrigin = decisionOrigin;

  private loadSequentialReviewPage(page: number): Observable<ProposalReviewItemPage> {
    return this.proposals.getProposalReview(this.analysisId, page, this.pageSize).pipe(
      switchMap((data) => {
        this.page = data.page.number;
        if (this.findFirstPending(data.items) || data.counts.pending === 0 || !data.page.hasNext) {
          return of(data);
        }
        return this.loadSequentialReviewPage(page + 1);
      }),
    );
  }

  private resolveCurrentId(items: readonly ProposalReviewItem[]): string | null {
    const currentPending = items.find(
      (item) => item.id === this.currentId && item.status === 'PROPOSED',
    );
    return currentPending?.id ?? this.findFirstPending(items)?.id ?? items[0]?.id ?? null;
  }

  private findFirstPending(items: readonly ProposalReviewItem[]): ProposalReviewItem | undefined {
    return items.find((item) => item.status === 'PROPOSED');
  }
}

type ProposalReviewItemPage =
  ReturnType<InsightProposalService['getProposalReview']> extends Observable<infer T> ? T : never;
