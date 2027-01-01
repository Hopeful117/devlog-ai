package com.hopeful117.devlogai.repositorycontext.enrichment;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/**
 * Story 0328: what is delivered of a requested file within its share. The whole file when it fits;
 * otherwise the units chosen for the question, then the rest in document order. A supported unit
 * (Story 0283) is never split; other files are cut between whole lines.
 */
final class RequestedFilePassages {

    private RequestedFilePassages() { }

    static Delivery of(
            String[] lines, List<RepositoryPassageUnits.Unit> units,
            List<QuestionAwarePassageLocator.Passage> chosen, int share
    ) {
        if (wholeLength(lines) <= share) {
            List<QuestionAwarePassageLocator.Passage> whole = ranges(lines, all(lines.length));
            return new Delivery(whole, true);
        }
        boolean[] selected = new boolean[lines.length];
        int used = -1; // every selected line costs its text and one separator, but the last one
        for (var passage : chosen) {
            for (int line = passage.startLine() - 1; line < passage.endLine(); line++) {
                if (!selected[line]) {
                    selected[line] = true;
                    used += lines[line].length() + 1;
                }
            }
        }
        int[] blockEnds = blockEnds(lines.length, units);
        for (int start = 0; start < lines.length; start = blockEnds[start]) {
            int cost = 0;
            for (int line = start; line < blockEnds[start]; line++) {
                if (!selected[line]) cost += lines[line].length() + 1;
            }
            if (used + cost > share) continue;
            Arrays.fill(selected, start, blockEnds[start], true);
            used += cost;
        }
        return new Delivery(ranges(lines, selected), false);
    }

    /** The line after each block: a unit that contains no other unit, else the single line. */
    private static int[] blockEnds(int lines, List<RepositoryPassageUnits.Unit> units) {
        int[] ends = new int[lines];
        for (int line = 0; line < lines; line++) ends[line] = line + 1;
        for (var unit : units) {
            var body = unit.body();
            boolean leaf = units.stream().map(RepositoryPassageUnits.Unit::body).noneMatch(other ->
                    !other.equals(body) && other.start() >= body.start() && other.end() <= body.end());
            if (leaf) ends[body.start()] = Math.min(lines, body.end());
        }
        return ends;
    }

    static int wholeLength(String[] lines) {
        int length = lines.length - 1;
        for (String line : lines) length += line.length();
        return length;
    }

    private static boolean[] all(int size) {
        boolean[] selected = new boolean[size];
        Arrays.fill(selected, true);
        return selected;
    }

    private static List<QuestionAwarePassageLocator.Passage> ranges(String[] lines, boolean[] selected) {
        List<QuestionAwarePassageLocator.Passage> result = new ArrayList<>();
        for (int start = 0; start < lines.length; start++) {
            if (!selected[start]) continue;
            int end = start;
            while (end < lines.length && selected[end]) end++;
            String text = String.join("\n", Arrays.copyOfRange(lines, start, end));
            // A range without any character has no position in the serialized text.
            if (!text.isEmpty()) {
                result.add(new QuestionAwarePassageLocator.Passage(text, start + 1, end));
            }
            start = end;
        }
        return List.copyOf(result);
    }

    record Delivery(List<QuestionAwarePassageLocator.Passage> passages, boolean whole) { }
}
