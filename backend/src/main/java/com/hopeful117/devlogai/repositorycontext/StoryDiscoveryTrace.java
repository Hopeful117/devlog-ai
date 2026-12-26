package com.hopeful117.devlogai.repositorycontext;

import com.hopeful117.devlogai.repositorycontext.AdrDiscoveryTrace.CharRange;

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
 */
public record StoryDiscoveryTrace(
        List<String> lexical,
        List<String> eligible,
        Map<String, String> admissions,
        Map<String, String> registryStatuses,
        Map<String, List<CharRange>> ranges
) {
    public StoryDiscoveryTrace {
        lexical = List.copyOf(lexical);
        eligible = List.copyOf(eligible);
        admissions = Collections.unmodifiableMap(new LinkedHashMap<>(admissions));
        registryStatuses = Collections.unmodifiableMap(new LinkedHashMap<>(registryStatuses));
        ranges = Collections.unmodifiableMap(new LinkedHashMap<>(ranges));
    }
}
