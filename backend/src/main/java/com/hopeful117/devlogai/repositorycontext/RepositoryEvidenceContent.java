package com.hopeful117.devlogai.repositorycontext;

public record RepositoryEvidenceContent(
        Status status,
        String text,
        String reason,
        String policyId,
        String policyVersion,
        String revision,
        String allocationPolicyId,
        String allocationPolicyVersion,
        Integer allocationRank,
        java.util.List<String> allocationReasons,
        PassageRange passage
) {
    public RepositoryEvidenceContent {
        allocationReasons = allocationReasons == null
                ? java.util.List.of() : java.util.List.copyOf(allocationReasons);
    }

    public RepositoryEvidenceContent(
            Status status, String text, String reason, String policyId,
            String policyVersion, String revision, String allocationPolicyId,
            String allocationPolicyVersion, Integer allocationRank,
            java.util.List<String> allocationReasons
    ) {
        this(status, text, reason, policyId, policyVersion, revision,
                allocationPolicyId, allocationPolicyVersion, allocationRank,
                allocationReasons, null);
    }

    public RepositoryEvidenceContent(
            Status status,
            String text,
            String reason,
            String policyId,
            String policyVersion,
            String revision
    ) {
        this(status, text, reason, policyId, policyVersion, revision,
                null, null, null, java.util.List.of());
    }

    public enum Status {
        COMPLETE,
        TRUNCATED,
        SKIPPED,
        UNAVAILABLE
    }

    public record PassageRange(
            int startLine,
            int endLine,
            String revision,
            String state,
            String reason,
            java.util.List<String> stages,
            java.util.List<PassageSegment> segments
    ) {
        public PassageRange {
            if (startLine < 1 || endLine < startLine || revision == null
                    || revision.isBlank() || state == null || state.isBlank()) {
                throw new IllegalArgumentException("Passage range identity is invalid");
            }
            stages = stages == null ? java.util.List.of(state) : java.util.List.copyOf(stages);
            segments = segments == null ? java.util.List.of() : java.util.List.copyOf(segments);
        }

        public PassageRange(int startLine, int endLine, String revision,
                String state, String reason, java.util.List<String> stages) {
            this(startLine, endLine, revision, state, reason, stages, java.util.List.of());
        }

        public PassageRange(int startLine, int endLine, String revision,
                String state, String reason) {
            this(startLine, endLine, revision, state, reason, java.util.List.of(state),
                    java.util.List.of());
        }

        public PassageRange withState(String nextState, String nextReason) {
            java.util.List<String> nextStages = new java.util.ArrayList<>(stages);
            if (!nextStages.contains(nextState)) nextStages.add(nextState);
            return new PassageRange(startLine, endLine, revision, nextState,
                    nextReason, nextStages, segments);
        }
    }

    /** A source-line interval mapped to its exact Unicode code-point span in content.text. */
    public record PassageSegment(
            int startLine,
            int endLine,
            int textStartOffset,
            int textEndOffset
    ) {
        public PassageSegment {
            if (startLine < 1 || endLine < startLine || textStartOffset < 0
                    || textEndOffset <= textStartOffset) {
                throw new IllegalArgumentException("Passage segment bounds are invalid");
            }
        }
    }
}
