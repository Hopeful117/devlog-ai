package com.hopeful117.devlogai.repositorycontext;

import com.fasterxml.jackson.annotation.JsonInclude;
import com.hopeful117.devlogai.repositorycontext.AdrDiscoveryTrace.CharRange;
import com.hopeful117.devlogai.repositorycontext.AdrDiscoveryTrace.SemanticHit;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Story 0311: text-free trace of question-driven Story discovery.
 *
 * @param lexical          paths sharing at least one question term, best first
 * @param eligible         paths kept after the term threshold and the exclusions, best first
 * @param admissions       outcome per eligible path
 * @param registryStatuses registry marker per admitted path
 * @param ranges           delivered character ranges per admitted path
 * @param semantic         Story 0313: accepted semantic results, best first; null when that channel is off
 * @param semanticFirst    Story 0313: whether the best semantic result took the first place from another
 * @param distanceGap      Story 0315: distance between the two best semantic results; null when the rule did not
 *                         apply or found no result
 * @param withheld         Story 0315: whether that gap was too small for any Story; null when the rule did not apply
 */
public record StoryDiscoveryTrace(
        List<String> lexical,
        List<String> eligible,
        Map<String, String> admissions,
        Map<String, String> registryStatuses,
        Map<String, List<CharRange>> ranges,
        @JsonInclude(JsonInclude.Include.NON_NULL) List<SemanticHit> semantic,
        @JsonInclude(JsonInclude.Include.NON_NULL) Boolean semanticFirst,
        @JsonInclude(JsonInclude.Include.NON_NULL) Double distanceGap,
        @JsonInclude(JsonInclude.Include.NON_NULL) Boolean withheld
) {
    public StoryDiscoveryTrace {
        lexical = List.copyOf(lexical);
        eligible = List.copyOf(eligible);
        admissions = Collections.unmodifiableMap(new LinkedHashMap<>(admissions));
        registryStatuses = Collections.unmodifiableMap(new LinkedHashMap<>(registryStatuses));
        semantic = semantic == null ? null : List.copyOf(semantic);
        ranges = Collections.unmodifiableMap(new LinkedHashMap<>(ranges));
    }
}
