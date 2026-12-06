package com.hopeful117.devlogai.repositorycontext;

import com.hopeful117.devlogai.analysis.context.AnalysisContext;
import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import com.hopeful117.devlogai.insight.entity.Insight;
import com.hopeful117.devlogai.intent.model.IntentDefinition;
import com.hopeful117.devlogai.intent.model.UserGuidance;

import java.util.List;

public interface RepositoryContextService {
    default RepositoryContext buildDocumentary(
            AnalysisContext context, IntentDefinition intent, UserGuidance guidance, List<Insight> validatedInsights,
            RepositoryRevisionScope scope, String question, SynchronizedWorkspace checkout
    ) {
        throw new UnsupportedOperationException("Documentary context is unavailable");
    }

    /**
     * Shared retrieval primitive (ADR-063): returns the complete unfiltered
     * pre-composition candidate set from all registered collectors, before
     * ranking and before the evidence budget is applied.
     */
    List<RepositoryEvidence> retrieveCandidates(
            AnalysisContext context,
            IntentDefinition intent,
            UserGuidance guidance,
            List<Insight> validatedInsights
    );

    RepositoryContext build(
            AnalysisContext context,
            IntentDefinition intent,
            UserGuidance guidance,
            List<Insight> validatedInsights
    );

    /**
     * Builds a RepositoryContext, merging additional promoted candidates into
     * the collector output before ranking and selection.  Promoted candidates
     * are subject to the same budget, ranking, and diversity rules as
     * collector output.
     */
    RepositoryContext build(
            AnalysisContext context,
            IntentDefinition intent,
            UserGuidance guidance,
            List<Insight> validatedInsights,
            List<RepositoryEvidence> additionalCandidates
    );

    /**
     * Builds a RepositoryContext with an explicit revision scope for SCA
     * document retrieval (Story 0118, ADR-063 §42.2).
     */
    RepositoryContext build(
            AnalysisContext context,
            IntentDefinition intent,
            UserGuidance guidance,
            List<Insight> validatedInsights,
            List<RepositoryEvidence> additionalCandidates,
            RepositoryRevisionScope revisionScope
    );

    /**
     * Story 0260: builds context with a distinct information-need signal.
     * Existing consumers remain compatible and use the legacy no-question path.
     */
    default RepositoryContext build(
            AnalysisContext context,
            IntentDefinition intent,
            UserGuidance guidance,
            List<Insight> validatedInsights,
            List<RepositoryEvidence> additionalCandidates,
            RepositoryRevisionScope revisionScope,
            String question
    ) {
        return build(context, intent, guidance, validatedInsights, additionalCandidates, revisionScope);
    }

    RepositoryContext buildQueryUnderstanding(
            AnalysisContext originalContext,
            IntentDefinition originalIntent,
            UserGuidance originalGuidance,
            AnalysisContext enrichedContext,
            IntentDefinition enrichedIntent,
            UserGuidance enrichedGuidance,
            List<Insight> validatedInsights,
            RepositoryRevisionScope revisionScope
    );
}
