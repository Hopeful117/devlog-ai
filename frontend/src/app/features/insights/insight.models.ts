import { JsonValue } from '../analyses/analysis.models';

export type ProposalStatus = 'PROPOSED' | 'ACCEPTED' | 'REJECTED';
export type ProposalType =
  'INSIGHT' | 'ENGINEERING_DECISION' | 'ENGINEERING_EVENT' | 'CHALLENGE' | 'DOCUMENTATION';
export type InsightType =
  | 'ARCHITECTURAL'
  | 'DOCUMENTATION'
  | 'TECHNOLOGY'
  | 'EVOLUTION'
  | 'TECHNICAL_DEBT'
  | 'SECURITY'
  | 'RISK'
  | 'RECOMMENDATION';
export type InsightSeverity = 'INFO' | 'WARNING' | 'CRITICAL';
export type ConfidenceValue = number | null;
export interface InsightProposalContent {
  readonly insightType: string | null;
  readonly title: string | null;
  readonly summary: string | null;
  readonly rationale: string | null;
}
interface ProposalFields {
  readonly id: string;
  readonly projectId: string;
  readonly analysisId: string;
  readonly type: ProposalType;
  readonly status: ProposalStatus;
  readonly payload: Readonly<Record<string, JsonValue>>;
  readonly insight: InsightProposalContent | null;
  readonly confidence: ConfidenceValue;
  readonly supportingFactIds: readonly string[];
  readonly supportingObservationIds: readonly string[];
  readonly evidenceReferences: readonly string[];
  readonly createdAt: string;
  readonly decidedAt: string | null;
}
export interface InsightProposalSummary extends ProposalFields {}
export interface InsightProposalDetail extends ProposalFields {}
export type ValidationDecision = 'ACCEPTED' | 'REJECTED';
export interface ProposalDecisionRequest {
  readonly proposalId: string;
  readonly decision: ValidationDecision;
  readonly comment: string | null;
  readonly insightSeverity: InsightSeverity | null;
}
export interface AcceptProposalRequest {
  readonly comment: string | null;
  readonly insightSeverity: InsightSeverity | null;
}
export interface RejectProposalRequest {
  readonly comment: string | null;
}
export interface ProposalDecisionResult {
  readonly id: string;
  readonly proposalId: string;
  readonly decision: ValidationDecision;
  readonly validatedAt: string;
  /** Unverified identifier, present on legacy decisions only. */
  readonly validatedBy: string | null;
  readonly comment: string | null;
  readonly channel: DecisionChannel;
  readonly decidedBy: string | null;
}
export type DecisionChannel = 'WEB' | 'CLIENT_CONFIRMED' | 'LEGACY';

export function decisionOrigin(decision: { readonly channel: DecisionChannel }): string {
  switch (decision.channel) {
    case 'WEB':
      return 'Decided in DevLog by the signed-in project owner';
    case 'CLIENT_CONFIRMED':
      return 'Confirmed in the MCP client, submitted by the agent: reviewer identity not verified';
    default:
      return 'Older decision: reviewer identity not verified';
  }
}
export interface ProposalReviewEvidence {
  readonly id: string;
  readonly status: 'AVAILABLE' | 'MISSING';
  readonly type: string | null;
  readonly content: string | null;
  readonly provenance: string | null;
}
export interface ProposalReviewItem extends Omit<
  ProposalFields,
  'insight' | 'supportingFactIds' | 'supportingObservationIds'
> {
  readonly sourceIndex: number | null;
  readonly facts: readonly ProposalReviewEvidence[];
  readonly observations: readonly ProposalReviewEvidence[];
  readonly decision: ProposalDecisionResult | null;
  readonly insight: {
    readonly id: string;
    readonly type: string;
    readonly severity: InsightSeverity;
    readonly title: string;
  } | null;
  readonly engineeringEvent?: {
    readonly id: string;
    readonly category: string;
    readonly title: string;
    readonly baseCommit: string;
    readonly targetCommit: string;
  } | null;
}
export interface ProposalReviewResponse {
  readonly version: string;
  readonly analysisId: string;
  readonly projectId: string;
  readonly counts: {
    readonly total: number;
    readonly pending: number;
    readonly accepted: number;
    readonly rejected: number;
  };
  readonly page: {
    readonly number: number;
    readonly size: number;
    readonly totalPages: number;
    readonly hasPrevious: boolean;
    readonly hasNext: boolean;
  };
  readonly items: readonly ProposalReviewItem[];
}
interface InsightFields {
  readonly id: string;
  readonly projectId: string;
  readonly analysisId: string;
  readonly proposalId: string;
  readonly validationId: string;
  readonly type: InsightType;
  readonly severity: InsightSeverity;
  readonly title: string;
  readonly content: string;
  readonly rationale: string | null;
  readonly confidence: ConfidenceValue;
  readonly evidenceReferences: readonly string[];
  readonly sourceType: string | null;
  readonly createdAt: string;
  readonly updatedAt: string;
}
export interface InsightSummary extends InsightFields {}
export interface InsightDetail extends InsightFields {}
