package com.hopeful117.devlogai.engineeringcontext;

import com.hopeful117.devlogai.contracts.engineeringcontext.EngineeringContext;

import java.util.List;
import java.util.UUID;

public interface EngineeringContextFacade {
    default com.hopeful117.devlogai.contracts.engineeringcontext.DocumentaryEngineeringContext getDocumentaryContext(
            String projectSlug, String intent, List<String> files, UUID storyId, String question, String revision
    ) {
        throw new UnsupportedOperationException("Documentary context is unavailable");
    }

    EngineeringContext getEngineeringContext(
            String projectSlug,
            String intent,
            List<String> files,
            UUID storyId
    );

    default CanonicalEngineeringContext getCanonicalEngineeringContext(
            String projectSlug, String intent, List<String> files, UUID storyId) {
        EngineeringContext context = getEngineeringContext(projectSlug, intent, files, storyId);
        var refs = context.evidence() == null ? List.<String>of() : context.evidence().stream()
                .map(e -> e.reference()).filter(java.util.Objects::nonNull).toList();
        String digest = context.metadata() == null ? null : context.metadata().contextDigest();
        return new CanonicalEngineeringContext(context, digest, "engineering-context-v1", storyId, refs);
    }

    default CanonicalEngineeringContext getCanonicalEngineeringContext(
            String projectSlug, String intent, List<String> files, UUID storyId, String question) {
        throw new UnsupportedOperationException("question-aware engineering context is not supported");
    }

    /** Story 0242: revision-pinned canonical context; a null revision keeps the existing resolution. */
    default CanonicalEngineeringContext getCanonicalEngineeringContext(
            String projectSlug, String intent, List<String> files, UUID storyId, String question,
            String revision) {
        if (revision != null && !revision.isBlank()) {
            throw new UnsupportedOperationException("revision-pinned engineering context is not supported");
        }
        return question == null
                ? getCanonicalEngineeringContext(projectSlug, intent, files, storyId)
                : getCanonicalEngineeringContext(projectSlug, intent, files, storyId, question);
    }

    default CanonicalEngineeringContext getCanonicalEngineeringContext(
            String projectSlug, String intent, List<String> files, UUID storyId,
            String question, List<String> queryTerms) {
        return getCanonicalEngineeringContext(projectSlug, intent, files, storyId, question);
    }

    default CanonicalEngineeringContext getCanonicalEngineeringContext(
            String projectSlug, String intent, List<String> files, UUID storyId,
            String question, String revision, List<String> queryTerms) {
        return getCanonicalEngineeringContext(projectSlug, intent, files, storyId, question, revision);
    }
}
