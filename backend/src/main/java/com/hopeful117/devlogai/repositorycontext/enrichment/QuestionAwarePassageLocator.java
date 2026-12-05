package com.hopeful117.devlogai.repositorycontext.enrichment;

import com.hopeful117.devlogai.repositorycontext.ContextRequest;
import com.hopeful117.devlogai.repositorycontext.intelligence.IntentTerms;

import java.util.List;
import java.util.Locale;
import java.util.HashSet;
import java.util.LinkedHashSet;
import java.util.Set;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Deterministic bounded locator over content already read from an authorized,
 * selected repository artifact. It performs no retrieval or repository access.
 */
final class QuestionAwarePassageLocator {
    private static final Pattern QUOTED_PHRASE = Pattern.compile("[\"']([^\"']{3,})[\"']");
    private static final Pattern TECHNICAL_IDENTIFIER = Pattern.compile("\\b[a-zA-Z]+[0-9]+\\b");
    private final RepositoryPassageUnits units = new RepositoryPassageUnits();

    UnitSelection locateUnits(
            String path, String source, ContextRequest request, int maximumCharacters, boolean firstOnly
    ) {
        String[] lines = source.split("\\R", -1);
        String question = request.question();
        List<String> terms = IntentTerms.extract(question);
        List<String> phrases = quotedPhrases(question);
        Set<String> identifiers = TECHNICAL_IDENTIFIER.matcher(question).results()
                .map(result -> result.group().toLowerCase(Locale.ROOT))
                .collect(java.util.stream.Collectors.toSet());
        List<MatchedUnit> matching = units.identify(path, source, lines).stream()
                .map(unit -> matchUnit(unit, lines, terms, phrases, identifiers))
                .filter(unit -> !unit.terms().isEmpty() || !unit.phrases().isEmpty() || unit.anchored())
                .toList();
        if (matching.isEmpty()) return new UnitSelection(List.of(), "NO_COMPLETE_MATCHING_UNIT");

        Set<String> coveredTerms = new HashSet<>();
        Set<String> coveredPhrases = new HashSet<>();
        Set<RepositoryPassageUnits.Range> selected = new LinkedHashSet<>();
        List<MatchedUnit> remainder = new ArrayList<>(matching);
        int used = 0;
        while (!remainder.isEmpty()) {
            int remaining = maximumCharacters - used;
            MatchedUnit next = remainder.stream()
                    .filter(unit -> cost(unit, selected) <= remaining)
                    .max(Comparator.comparingLong((MatchedUnit unit) ->
                                    newMatches(unit.phrases(), coveredPhrases))
                            .thenComparingLong(unit -> newMatches(unit.terms(), coveredTerms))
                            .thenComparing(MatchedUnit::anchored)
                            .thenComparingInt(unit -> unit.terms().size())
                            .thenComparingInt(unit -> -cost(unit, selected))
                            .thenComparingInt(unit -> -unit.body().start()))
                    .orElse(null);
            if (next == null) break;
            boolean contributes = newMatches(next.terms(), coveredTerms) > 0
                    || newMatches(next.phrases(), coveredPhrases) > 0;
            // A result table row can answer a different part of a question even when
            // its terms also occur in explanatory prose elsewhere in the artifact.
            if (contributes || next.anchored() || (next.header() != null
                    && selected.stream().noneMatch(range -> range.equals(next.header())))) {
                used += cost(next, selected);
                if (next.header() != null) selected.add(next.header());
                selected.add(next.body());
                coveredTerms.addAll(next.terms());
                coveredPhrases.addAll(next.phrases());
                if (firstOnly) break;
            }
            remainder.remove(next);
            remainder.removeIf(unit -> selected.stream().anyMatch(range -> overlaps(unit.body(), range)));
        }
        if (selected.isEmpty()) return new UnitSelection(List.of(), "COMPLETE_UNIT_EXCEEDS_BUDGET");
        return new UnitSelection(selected.stream().sorted(Comparator.comparingInt(RepositoryPassageUnits.Range::start))
                .map(range -> new Passage(text(lines, range), range.start() + 1, range.end()))
                .toList(), null);
    }

    private MatchedUnit matchUnit(
            RepositoryPassageUnits.Unit unit, String[] lines, List<String> terms, List<String> phrases,
            Set<String> identifiers
    ) {
        String text = text(lines, unit.body());
        String body = normalize(text.replaceAll("([a-z0-9])([A-Z])", "$1 $2"));
        String raw = normalize(text);
        return new MatchedUnit(unit.body(), unit.header(), text.length(),
                unit.header() == null ? 0 : text(lines, unit.header()).length(),
                terms.stream().filter(term -> body.contains(term) || raw.contains(term))
                        .collect(java.util.stream.Collectors.toSet()),
                phrases.stream().filter(phrase -> raw.contains(normalize(phrase)))
                        .collect(java.util.stream.Collectors.toSet()),
                TECHNICAL_IDENTIFIER.matcher(raw).results().anyMatch(result -> identifiers.contains(result.group())));
    }

    private boolean overlaps(RepositoryPassageUnits.Range a, RepositoryPassageUnits.Range b) {
        return a.start() < b.end() && b.start() < a.end();
    }

    private int cost(MatchedUnit unit, Set<RepositoryPassageUnits.Range> selected) {
        int characters = unit.bodyCharacters() + (selected.isEmpty() ? 0 : 1);
        if (unit.header() != null && !selected.contains(unit.header())) {
            characters += unit.headerCharacters() + 1;
        }
        return characters;
    }

    private static String text(String[] lines, RepositoryPassageUnits.Range range) {
        return String.join("\n", java.util.Arrays.copyOfRange(lines, range.start(), range.end()));
    }

    private long newMatches(Set<String> candidates, Set<String> covered) {
        return candidates.stream().filter(value -> !covered.contains(value)).count();
    }
    Passage locate(String source, ContextRequest request, int maximumCharacters) {
        List<Passage> passages = locateComplementary(source, request, maximumCharacters);
        return passages.stream()
                .max(Comparator.comparingInt((Passage passage) ->
                                IntentTerms.matches(IntentTerms.extract(query(request)), passage.text()))
                        .thenComparingInt(passage -> -Math.abs(
                                (passage.endLine() - passage.startLine() + 1) - 12))
                        .thenComparingInt(passage -> -passage.startLine()))
                .orElse(null);
    }

    private String query(ContextRequest request) {
        return request == null ? "" : String.join(" ",
                request.question() == null ? "" : request.question(),
                request.intent() == null ? "" : request.intent().objective(),
                request.guidance() == null ? "" : request.guidance().focus(),
                request.guidance() == null ? "" : request.guidance().outputContext(),
                request.guidance() == null ? "" : String.join(" ",
                        request.guidance().priorities()));
    }

    /**
     * Selects non-overlapping windows by marginal query-term coverage. This
     * prevents a single broad/high-coverage window from hiding a complementary
     * relevant section later in the same already-authorized artifact.
     */
    List<Passage> locateComplementary(String source, ContextRequest request,
            int maximumCharacters) {
        if (source == null || source.isEmpty() || maximumCharacters < 1) {
            return List.of();
        }
        String query = request == null ? "" : String.join(" ",
                request.question() == null ? "" : request.question(),
                request.intent() == null ? "" : request.intent().objective(),
                request.guidance() == null ? "" : request.guidance().focus(),
                request.guidance() == null ? "" : request.guidance().outputContext(),
                request.guidance() == null ? "" : String.join(" ",
                        request.guidance().priorities()));
        List<String> terms = IntentTerms.extract(query);
        List<String> exactPhrases = quotedPhrases(query);
        String[] lines = source.split("\\R", -1);
        List<Set<String>> lineTerms = new java.util.ArrayList<>(lines.length);
        List<Set<String>> linePhrases = new java.util.ArrayList<>(lines.length);
        for (int lineNumber = 0; lineNumber < lines.length; lineNumber++) {
            String normalized = normalize(lines[lineNumber]);
            Set<String> matches = new HashSet<>();
            for (String term : terms) {
                if (normalized.contains(term.toLowerCase(Locale.ROOT))) matches.add(term);
            }
            lineTerms.add(matches);
            Set<String> phraseMatches = new HashSet<>();
            for (String phrase : exactPhrases) {
                if (normalized.contains(normalize(phrase))) {
                    phraseMatches.add(phrase + "@" + lineNumber);
                }
            }
            linePhrases.add(phraseMatches);
        }
        List<Window> candidates = new ArrayList<>();
        for (int start = 0; start < lines.length; start++) {
            int characters = 0;
            Set<String> coverage = new HashSet<>();
            Set<String> phraseCoverage = new HashSet<>();
            // Twelve-line windows are the existing locator's context unit.
            // Keep each candidate independently interpretable, then use
            // complementary windows when distinct relevant regions exist.
            for (int end = start; end < lines.length && end - start < 12; end++) {
                int lineCharacters = lines[end].length() + (end == start ? 0 : 1);
                if (characters + lineCharacters > maximumCharacters) break;
                characters += lineCharacters;
                coverage.addAll(lineTerms.get(end));
                phraseCoverage.addAll(linePhrases.get(end));
                candidates.add(new Window(start, end + 1, characters,
                        Set.copyOf(coverage), Set.copyOf(phraseCoverage),
                        Math.abs((end + 1 - start) - 12)));
            }
        }
        Set<String> covered = new HashSet<>();
        Set<String> coveredPhrases = new HashSet<>();
        List<Window> selectedWindows = new ArrayList<>();
        int usedCharacters = 0;
        while (true) {
            int remainingCharacters = maximumCharacters - usedCharacters;
            Window next = candidates.stream()
                    .filter(candidate -> candidate.coverage().stream()
                            .anyMatch(term -> !covered.contains(term))
                            || candidate.phraseCoverage().stream()
                            .anyMatch(phrase -> !coveredPhrases.contains(phrase)))
                    .filter(candidate -> selectedWindows.stream().noneMatch(existing ->
                            candidate.start() < existing.end() && existing.start() < candidate.end()))
                    .filter(candidate -> candidate.characters()
                            + (selectedWindows.isEmpty() ? 0 : 1) <= remainingCharacters)
                    .max(Comparator.comparingInt((Window candidate) ->
                                    (int) candidate.phraseCoverage().stream()
                                            .filter(phrase -> !coveredPhrases.contains(phrase)).count())
                            .thenComparingDouble(candidate ->
                                    (double) candidate.coverage().stream()
                                            .filter(term -> !covered.contains(term)).count()
                                            / candidate.characters())
                            .thenComparingInt(candidate -> -candidate.contextDistance())
                            .thenComparingInt(candidate -> (int) candidate.coverage().stream()
                                    .filter(term -> !covered.contains(term)).count())
                            .thenComparingInt(candidate -> -candidate.start()))
                    .orElse(null);
            if (next == null) break;
            selectedWindows.add(next);
            covered.addAll(next.coverage());
            coveredPhrases.addAll(next.phraseCoverage());
            usedCharacters += next.characters() + (selectedWindows.size() == 1 ? 0 : 1);
        }
        selectedWindows.sort(Comparator.comparingInt(Window::start));
        List<Window> merged = new ArrayList<>();
        for (Window candidate : selectedWindows) {
            if (!merged.isEmpty() && candidate.start() <= merged.getLast().end() + 1) {
                Window previous = merged.removeLast();
                int characters = String.join("\n", java.util.Arrays.copyOfRange(
                        lines, previous.start(), candidate.end())).length();
                Set<String> combinedCoverage = new HashSet<>(previous.coverage());
                combinedCoverage.addAll(candidate.coverage());
                Set<String> combinedPhrases = new HashSet<>(previous.phraseCoverage());
                combinedPhrases.addAll(candidate.phraseCoverage());
                merged.add(new Window(previous.start(), candidate.end(), characters,
                        Set.copyOf(combinedCoverage), Set.copyOf(combinedPhrases),
                        Math.abs((candidate.end() - previous.start()) - 12)));
            } else {
                merged.add(candidate);
            }
        }
        List<Window> selected = merged;
        if (selected.size() == 1) {
            Window chosen = selected.getFirst();
            int end = chosen.end();
            int characters = chosen.characters();
            while (end < lines.length && end - chosen.start() < 64) {
                int lineCharacters = lines[end].length() + 1;
                if (characters + lineCharacters > maximumCharacters) break;
                characters += lineCharacters;
                end++;
            }
            while (chosen.start() > 0 && end - chosen.start() < 64) {
                int lineCharacters = lines[chosen.start() - 1].length() + 1;
                if (characters + lineCharacters > maximumCharacters) break;
                characters += lineCharacters;
                chosen = new Window(chosen.start() - 1, chosen.end(), characters,
                        chosen.coverage(), chosen.phraseCoverage(),
                        Math.abs((chosen.end() - chosen.start() + 1) - 12));
            }
            if (end > chosen.end()) {
                selected.set(0, new Window(chosen.start(), end, characters,
                        chosen.coverage(), chosen.phraseCoverage(),
                        Math.abs((end - chosen.start()) - 12)));
            } else {
                selected.set(0, chosen);
            }
        }
        return selected.stream().sorted(Comparator.comparingInt(Window::start))
                .map(window -> new Passage(
                        String.join("\n", java.util.Arrays.copyOfRange(
                                lines, window.start(), window.end())),
                        window.start() + 1, window.end()))
                .toList();
    }

    record Passage(String text, int startLine, int endLine) {}
    record UnitSelection(List<Passage> passages, String reason) {}
    private record MatchedUnit(
            RepositoryPassageUnits.Range body, RepositoryPassageUnits.Range header,
            int bodyCharacters, int headerCharacters,
            Set<String> terms, Set<String> phrases, boolean anchored) {}
    private record Window(int start, int end, int characters,
            Set<String> coverage, Set<String> phraseCoverage, int contextDistance) {}

    private List<String> quotedPhrases(String query) {
        Matcher matcher = QUOTED_PHRASE.matcher(query);
        List<String> phrases = new ArrayList<>();
        while (matcher.find()) phrases.add(matcher.group(1).trim());
        return List.copyOf(phrases);
    }

    private String normalize(String value) {
        return value.toLowerCase(Locale.ROOT).replaceAll("\\s+", " ").trim();
    }
}
