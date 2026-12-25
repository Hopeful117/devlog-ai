import { AsyncPipe, DatePipe } from '@angular/common';
import { Component, inject, Input, OnChanges } from '@angular/core';
import { FormsModule } from '@angular/forms';
import {
  catchError,
  map,
  Observable,
  of,
  ReplaySubject,
  shareReplay,
  startWith,
  switchMap,
} from 'rxjs';

import { RequestError, toRequestError } from '../../core/http/request-error';
import { DashboardCard } from '../../shared/components/dashboard-card';
import {
  MaintenanceFindingActionRequest,
  MaintenanceContextSurface,
  MaintenanceFinding,
  MaintenanceFindingSeverity,
  MaintenanceFindingStatus,
  MaintenanceSuggestedActionCategory,
  MaintenanceAssessmentConfidenceLevel,
  MaintenanceAssessmentSemanticClassification,
  MaintenanceAssessmentRecommendedAction,
} from './maintenance-finding.models';
import { MaintenanceFindingService } from './maintenance-finding.service';

type MaintenanceViewState =
  | { readonly state: 'loading' }
  | { readonly state: 'loaded'; readonly findings: readonly MaintenanceFinding[] }
  | { readonly state: 'error'; readonly error: RequestError };

@Component({
  selector: 'app-project-maintenance-section',
  imports: [AsyncPipe, DatePipe, DashboardCard, FormsModule],
  templateUrl: './project-maintenance-section.html',
  styleUrl: './project-maintenance-section.scss',
})
export class ProjectMaintenanceSection implements OnChanges {
  @Input({ required: true }) projectId = '';
  /** Only the project owner may write; hidden unless the page knows the caller is the owner. */
  @Input() canWrite = false;

  private readonly service = inject(MaintenanceFindingService);
  private readonly projectIds = new ReplaySubject<string>(1);
  private readonly reviewerId = '00000000-0000-0000-0000-000000000001';
  readonly comments: Record<string, string> = {};
  readonly pendingActions: Record<string, boolean> = {};
  readonly actionErrors: Record<string, string> = {};
  evaluating = false;
  evaluationError = '';
  lastEvaluationTime: string | null = null;

  readonly view$: Observable<MaintenanceViewState> = this.projectIds.pipe(
    switchMap((projectId) =>
      this.service.getByProject(projectId).pipe(
        map((findings) => ({
          state: 'loaded' as const,
          findings: findings.filter((f) => f.status === 'OPEN' || f.status === 'ACKNOWLEDGED'),
        })),
        catchError((error: unknown) =>
          of({ state: 'error' as const, error: toRequestError(error, 'project') }),
        ),
        startWith({ state: 'loading' as const }),
      ),
    ),
    shareReplay({ bufferSize: 1, refCount: true }),
  );

  ngOnChanges(): void {
    if (this.projectId) this.projectIds.next(this.projectId);
  }

  humanize(value: string): string {
    return value.replaceAll('_', ' ').toLowerCase();
  }

  surfaceLabel(surface: MaintenanceContextSurface): string {
    if (surface === 'PROJECT_PROJECTION') return 'Projection';
    if (surface === 'INTERNAL_HUMAN_CONTEXT') return 'Human context';
    return 'Understanding';
  }

  actionLabel(action: MaintenanceSuggestedActionCategory): string {
    return this.humanize(action);
  }

  statusLabel(status: MaintenanceFindingStatus): string {
    return this.humanize(status);
  }

  severityTone(severity: MaintenanceFindingSeverity): 'high' | 'medium' | 'low' {
    if (severity === 'HIGH') return 'high';
    if (severity === 'MEDIUM') return 'medium';
    return 'low';
  }

  requiresReview(finding: MaintenanceFinding): boolean {
    return (
      finding.humanReviewRequired &&
      (finding.status === 'OPEN' || finding.status === 'ACKNOWLEDGED')
    );
  }

  supportsWorkflow(finding: MaintenanceFinding): boolean {
    return (
      finding.issueType === 'STALE_PROJECT_UNDERSTANDING' ||
      finding.issueType === 'MISSING_PROJECTION_REFRESH' ||
      finding.issueType === 'PROJECTION_REFRESH_GAP' ||
      finding.issueType === 'TRUSTED_KNOWLEDGE_EXACT_DUPLICATE' ||
      finding.issueType === 'TRUSTED_KNOWLEDGE_SEMANTIC_DUPLICATE' ||
      finding.issueType === 'TRUSTED_KNOWLEDGE_OVERLAP_REVIEW' ||
      finding.issueType === 'STALE_HUMAN_CONTEXT_INPUT'
    );
  }

  canAcknowledge(finding: MaintenanceFinding): boolean {
    return this.supportsWorkflow(finding) && finding.status === 'OPEN';
  }

  canDismissOrResolve(finding: MaintenanceFinding): boolean {
    return (
      this.supportsWorkflow(finding) &&
      (finding.status === 'OPEN' || finding.status === 'ACKNOWLEDGED')
    );
  }

  hasRemediation(finding: MaintenanceFinding): boolean {
    if (!this.canDismissOrResolve(finding)) return false;
    const t = finding.issueType;
    return (
      t === 'PROJECTION_REFRESH_GAP' ||
      t === 'STALE_HUMAN_CONTEXT_INPUT' ||
      t === 'MISSING_PROJECTION_REFRESH' ||
      t === 'STALE_PROJECT_UNDERSTANDING' ||
      t === 'TRUSTED_KNOWLEDGE_EXACT_DUPLICATE' ||
      t === 'TRUSTED_KNOWLEDGE_SEMANTIC_DUPLICATE' ||
      t === 'TRUSTED_KNOWLEDGE_OVERLAP_REVIEW'
    );
  }

  remediationLabel(finding: MaintenanceFinding): string {
    const labels: Record<string, string> = {
      PROJECTION_REFRESH_GAP: 'Refresh projection',
      STALE_HUMAN_CONTEXT_INPUT: 'Archive stale input',
      MISSING_PROJECTION_REFRESH: 'Refresh missing projection',
      STALE_PROJECT_UNDERSTANDING: 'Refresh understanding',
      TRUSTED_KNOWLEDGE_EXACT_DUPLICATE: 'Merge duplicates',
      TRUSTED_KNOWLEDGE_SEMANTIC_DUPLICATE: 'Resolve duplicate',
      TRUSTED_KNOWLEDGE_OVERLAP_REVIEW: 'Resolve overlap',
    };
    return labels[finding.issueType] ?? 'Fix this';
  }

  remediationProgressLabel(finding: MaintenanceFinding): string {
    const labels: Record<string, string> = {
      PROJECTION_REFRESH_GAP: 'Running freshness checks across all sources…',
      STALE_HUMAN_CONTEXT_INPUT: 'Archiving stale human context input…',
      MISSING_PROJECTION_REFRESH: 'Generating missing freshness projection…',
      STALE_PROJECT_UNDERSTANDING: 'Refreshing project understanding (this may take a moment)…',
      TRUSTED_KNOWLEDGE_EXACT_DUPLICATE: 'Merging duplicate knowledge entries…',
      TRUSTED_KNOWLEDGE_SEMANTIC_DUPLICATE: 'Resolving semantic duplicate…',
      TRUSTED_KNOWLEDGE_OVERLAP_REVIEW: 'Resolving knowledge overlap…',
    };
    return labels[finding.issueType] ?? 'Processing…';
  }

  remediate(finding: MaintenanceFinding): void {
    this.pendingActions[finding.id] = true;
    this.actionErrors[finding.id] = '';

    const request: MaintenanceFindingActionRequest = {
      actedBy: this.reviewerId,
      comment: 'Automated remediation triggered from dashboard.',
    };

    const callMap: Record<string, () => Observable<MaintenanceFinding>> = {
      PROJECTION_REFRESH_GAP: () =>
        this.service.refreshProjection(this.projectId, finding.id, request),
      STALE_HUMAN_CONTEXT_INPUT: () =>
        this.service.archiveStaleHumanContext(this.projectId, finding.id, request),
      MISSING_PROJECTION_REFRESH: () =>
        this.service.refreshMissingProjection(this.projectId, finding.id, request),
      STALE_PROJECT_UNDERSTANDING: () =>
        this.service.refreshProjectUnderstanding(this.projectId, finding.id, request),
      TRUSTED_KNOWLEDGE_EXACT_DUPLICATE: () =>
        this.service.mergeDuplicate(this.projectId, finding.id, request),
      TRUSTED_KNOWLEDGE_SEMANTIC_DUPLICATE: () =>
        this.service.resolveSemanticDuplicate(this.projectId, finding.id, request),
      TRUSTED_KNOWLEDGE_OVERLAP_REVIEW: () =>
        this.service.resolveOverlapReview(this.projectId, finding.id, request),
    };

    const call = callMap[finding.issueType];
    if (!call) {
      this.pendingActions[finding.id] = false;
      this.actionErrors[finding.id] = 'No remediation action available for this finding type.';
      return;
    }

    call().subscribe({
      next: () => {
        this.pendingActions[finding.id] = false;
        this.projectIds.next(this.projectId);
      },
      error: (error: unknown) => {
        this.pendingActions[finding.id] = false;
        this.actionErrors[finding.id] = toRequestError(error, 'project').message;
      },
    });
  }

  requiresComment(finding: MaintenanceFinding): boolean {
    return this.canDismissOrResolve(finding);
  }

  commentValue(findingId: string): string {
    return this.comments[findingId] ?? '';
  }

  setComment(findingId: string, value: string): void {
    this.comments[findingId] = value;
  }

  getPlaceholder(finding: MaintenanceFinding): string {
    if (this.requiresReview(finding)) {
      return 'Describe the corrective action you took to resolve this issue...';
    }
    return 'Add a note about this finding...';
  }

  latestActionSummary(finding: MaintenanceFinding): string | null {
    const latest = finding.actionHistory[0];
    if (!latest) return null;
    return `${this.humanize(latest.actionType)} by ${latest.actedBy}`;
  }

  latestActionComment(finding: MaintenanceFinding): string | null {
    return finding.actionHistory[0]?.comment ?? null;
  }

  classificationLabel(classification: MaintenanceAssessmentSemanticClassification): string {
    const labels: Record<MaintenanceAssessmentSemanticClassification, string> = {
      LIKELY_DUPLICATE: 'Likely Duplicate',
      LIKELY_ENRICHMENT: 'Likely Enrichment',
      UNCERTAIN: 'Uncertain',
      CORRELATED_STALENESS: 'Correlated Staleness',
      ISOLATED_SIGNAL: 'Isolated Signal',
      NOT_APPLICABLE: 'Not Applicable',
    };
    return labels[classification] ?? this.humanize(classification);
  }

  confidenceLabel(confidence: MaintenanceAssessmentConfidenceLevel): string {
    const labels: Record<MaintenanceAssessmentConfidenceLevel, string> = {
      HIGH: 'High Confidence',
      MEDIUM: 'Medium Confidence',
      LOW: 'Low Confidence',
      VERY_LOW: 'Very Low Confidence',
    };
    return labels[confidence] ?? this.humanize(confidence);
  }

  assessmentActionLabel(action: MaintenanceAssessmentRecommendedAction): string {
    return this.humanize(action);
  }

  evaluate(): void {
    if (this.evaluating) return;
    this.evaluating = true;
    this.evaluationError = '';
    this.service.evaluate(this.projectId).subscribe({
      next: () => {
        this.evaluating = false;
        this.lastEvaluationTime = new Date().toISOString();
        this.projectIds.next(this.projectId);
      },
      error: (error: unknown) => {
        this.evaluating = false;
        this.evaluationError = toRequestError(error, 'project').message;
      },
    });
  }

  acknowledge(finding: MaintenanceFinding): void {
    this.runAction(finding, (request) =>
      this.service.acknowledge(this.projectId, finding.id, request),
    );
  }

  dismiss(finding: MaintenanceFinding): void {
    this.runAction(finding, (request) => this.service.dismiss(this.projectId, finding.id, request));
  }

  resolve(finding: MaintenanceFinding): void {
    this.runAction(
      finding,
      (request) => this.service.resolve(this.projectId, finding.id, request),
      true,
    );
  }

  private runAction(
    finding: MaintenanceFinding,
    invoke: (request: MaintenanceFindingActionRequest) => Observable<MaintenanceFinding>,
    requireComment = false,
  ): void {
    const comment = this.commentValue(finding.id).trim();
    if (requireComment && comment.length === 0) {
      this.actionErrors[finding.id] = 'A rationale is required for this action.';
      return;
    }
    this.pendingActions[finding.id] = true;
    this.actionErrors[finding.id] = '';
    invoke({ actedBy: this.reviewerId, comment }).subscribe({
      next: () => {
        this.comments[finding.id] = '';
        this.pendingActions[finding.id] = false;
        this.projectIds.next(this.projectId);
      },
      error: (error: unknown) => {
        this.pendingActions[finding.id] = false;
        this.actionErrors[finding.id] = toRequestError(error, 'project').message;
      },
    });
  }
}
