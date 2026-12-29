export type ProjectFreshnessStatus =
  'NO_BASELINE' | 'CURRENT' | 'PARTIALLY_FRESH' | 'STALE' | 'UNKNOWN';
/** What is late compared with the repository. Computed by Core, never here. */
export type FreshnessDelay = 'OBSERVATION' | 'IMPORT' | 'ANALYSIS' | 'ADR_INDEX';
export type ProjectRefreshGuidance =
  'ESTABLISH_BASELINE' | 'REFRESH_NOT_NEEDED' | 'REFRESH_RECOMMENDED' | 'VERIFY_BASELINE';

export interface ProjectFreshnessResponse {
  readonly version: string;
  readonly id: string;
  readonly projectId: string;
  readonly checkedAt: string;
  readonly status: ProjectFreshnessStatus;
  readonly guidance: ProjectRefreshGuidance;
  readonly behind: readonly FreshnessDelay[];
  readonly source: {
    readonly id: string;
    readonly name: string;
    readonly defaultBranch: string | null;
    readonly requestedRevision: string;
    readonly currentRevision: string;
    readonly ingestedRevision: string | null;
    readonly indexedRevision: string | null;
  };
  readonly baseline: {
    readonly analysisId: string;
    readonly completedAt: string;
    readonly analyzedRevision: string | null;
  } | null;
  readonly review: {
    readonly total: number;
    readonly pending: number;
    readonly accepted: number;
    readonly rejected: number;
  };
}

export type FollowUpStepName = 'OBSERVE' | 'IMPORT' | 'ADR_INDEX';
export type FollowUpState = 'OK' | 'RUNNING' | 'WAITING' | 'RETRYING' | 'ATTENTION' | 'DISABLED';
export type FollowUpAction =
  | 'NONE'
  | 'IMPORT_AGAIN'
  | 'START_INDEX'
  | 'CHECK_ACCESS'
  | 'CHECK_CONFIGURATION'
  | 'REVIEW_HISTORY'
  | 'REVIEW_CONTENT';

/** How Core follows one repository. `code` belongs to a closed list and never holds raw error text. */
export interface FollowUpStep {
  readonly step: FollowUpStepName;
  readonly state: FollowUpState;
  readonly code: string | null;
  readonly since: string | null;
  readonly attempts: number | null;
  readonly nextAttemptAt: string | null;
  readonly action: FollowUpAction;
}

export interface SourceFollowUp {
  readonly sourceId: string;
  readonly sourceName: string;
  readonly steps: readonly FollowUpStep[];
}

export interface ProjectFreshnessOverview {
  readonly followUp: readonly SourceFollowUp[];
}
