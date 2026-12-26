package com.hopeful117.devlogai.repositorycontext;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;

/**
 * Story 0311: file ranges behind the text of a discovered Story. The text is built from the file
 * ranges, joined by {@link #SEPARATOR} where a part is omitted, so the ranges stay exact when a
 * later budget step keeps only the beginning of the text.
 */
public final class DeliveredRanges {
    public static final String METADATA_KEY = "deliveredCharacterRanges";
    public static final String SEPARATOR = "\n\n[… excerpt: lines omitted …]\n\n";

    private DeliveredRanges() { }

    public static String format(List<AdrDiscoveryTrace.CharRange> ranges) {
        return ranges.stream().map(range -> range.start() + "-" + range.end()).collect(Collectors.joining(","));
    }

    public static boolean present(RepositoryEvidence evidence) {
        return evidence.extractionMetadata().containsKey(METADATA_KEY);
    }

    /** Aligns the ranges with the content finally kept; {@code original} is the text they described. */
    public static RepositoryEvidence reconcile(RepositoryEvidence evidence, RepositoryEvidenceContent original) {
        if (!present(evidence) || original == null || original.text() == null) return evidence;
        String kept = evidence.content() == null ? null : evidence.content().text();
        if (original.text().equals(kept)) return evidence;
        Map<String, String> metadata = new LinkedHashMap<>(evidence.extractionMetadata());
        String clipped = kept != null && original.text().startsWith(kept)
                ? clip(metadata.get(METADATA_KEY), kept.length()) : "";
        // Other text (passages of an explicitly requested file) carries its own line ranges.
        if (clipped.isEmpty()) metadata.remove(METADATA_KEY);
        else metadata.put(METADATA_KEY, clipped);
        return evidence.withExtractionMetadata(metadata);
    }

    private static String clip(String ranges, int retained) {
        List<AdrDiscoveryTrace.CharRange> kept = new ArrayList<>();
        int position = 0;
        int cursor = 0;
        for (String value : ranges.split(",")) {
            int dash = value.indexOf('-');
            int start = Integer.parseInt(value.substring(0, dash));
            int end = Integer.parseInt(value.substring(dash + 1));
            if (start > cursor) position += SEPARATOR.length();
            if (position >= retained) break;
            kept.add(new AdrDiscoveryTrace.CharRange(start, Math.min(end, start + retained - position)));
            position += end - start;
            cursor = end;
        }
        return format(kept);
    }
}
