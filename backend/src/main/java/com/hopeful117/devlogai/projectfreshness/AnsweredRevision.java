package com.hopeful117.devlogai.projectfreshness;

import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.repositorycontext.RepositoryRevisionScope;

import java.util.Set;
import java.util.TreeSet;

/** The revision an answer describes, kept apart from the state of the project (ADR-062 D15). */
public final class AnsweredRevision {

    private AnsweredRevision() {
    }

    /** The one revision this context describes, or null when it has none or mixes several. */
    public static String of(RepositoryContext context) {
        if (context.revisionScope() != null) return context.revisionScope().resolvedRevision();
        Set<String> revisions = new TreeSet<>(String.CASE_INSENSITIVE_ORDER);
        for (RepositoryEvidence item : context.evidence()) {
            add(revisions, item.extractionMetadata() == null
                    ? null : item.extractionMetadata().get("resolvedRevision"));
            add(revisions, item.content() == null ? null : item.content().revision());
            add(revisions, item.symbols() == null ? null : item.symbols().revision());
        }
        return revisions.size() == 1 ? revisions.iterator().next() : null;
    }

    /**
     * The project state to serve with this context. It does not depend on the revision that was asked
     * for. Only a request that follows the repository head can reveal that the recorded head is late.
     */
    public static ProjectFreshnessSummary state(ProjectFreshnessSummary summary, RepositoryContext context) {
        boolean followsHead = context.revisionScope() == null
                || RepositoryRevisionScope.SOURCE_CURRENT_REVISION.equals(context.revisionScope().revisionSource());
        return followsHead ? summary.forHeadRead(of(context)) : summary;
    }

    private static void add(Set<String> revisions, String revision) {
        if (revision != null && !revision.isBlank()) revisions.add(revision);
    }
}
