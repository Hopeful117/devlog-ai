package com.hopeful117.devlogai.repositorycontext.intelligence;

import java.text.Normalizer;
import java.util.List;
import java.util.Locale;
import java.util.regex.MatchResult;
import java.util.regex.Pattern;
import java.util.stream.Collectors;
import java.util.stream.Stream;

/**
 * Shared deterministic intent-term extraction (ADR-063 shared retrieval
 * primitive). The ranking family shares this splitting rule (lowercase
 * alphanumeric words, minimum length 3) so every stage scores candidates
 * against the same vocabulary.
 *
 * <p>Accented letters belong to their word: they are neither separators nor
 * folded to ASCII. Text compared with these terms must go through
 * {@link #normalize}, so canonically equivalent Unicode forms match. This is for
 * relevance only, never for identifiers, paths or references compared exactly.
 */
public final class IntentTerms {

    private static final Pattern WORD = Pattern.compile("[\\p{L}\\p{Nd}][\\p{L}\\p{Nd}\\p{M}]*");
    private static final int MINIMUM_LENGTH = 3;

    private IntentTerms() {
    }

    public static List<String> extract(String text) {
        if (text == null || text.isBlank()) return List.of();
        return words(text)
                .filter(token -> token.length() >= MINIMUM_LENGTH)
                .collect(Collectors.toSet())
                .stream()
                .sorted()
                .toList();
    }

    /** Lower-cases and composes (NFC) text; ASCII text is only lower-cased. */
    public static String normalize(String text) {
        return Normalizer.normalize(text.toLowerCase(Locale.ROOT), Normalizer.Form.NFC);
    }

    /** Normalized words of any length, in text order. */
    public static Stream<String> words(String text) {
        return WORD.matcher(normalize(text)).results().map(MatchResult::group);
    }

    public static int matches(List<String> terms, String content) {
        if (terms.isEmpty() || content == null || content.isBlank()) return 0;
        String haystack = normalize(content);
        int matches = 0;
        for (String term : terms) {
            if (haystack.contains(term)) matches++;
        }
        return matches;
    }
}