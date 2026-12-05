package com.hopeful117.devlogai.repositorycontext.enrichment;

import com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceSymbols;

import java.util.ArrayList;
import java.util.List;
import java.util.regex.Pattern;

/** Source ranges whose boundaries can be established without interpreting their claims. */
final class RepositoryPassageUnits {
    private static final Pattern LIST_ITEM = Pattern.compile("^\\s*(?:[-+*]|\\d+[.)])\\s+.*");
    private static final Pattern TABLE_SEPARATOR =
            Pattern.compile("^\\s*\\|?\\s*:?-+:?\\s*(?:\\|\\s*:?-+:?\\s*)+\\|?\\s*$");
    private static final Pattern FENCE = Pattern.compile("^\\s{0,3}(`{3,}|~{3,}).*");
    private final JavaDeclarationExtractor java = new JavaDeclarationExtractor();
    private final RepositorySymbolPolicy symbols = new RepositorySymbolPolicy();

    List<Unit> identify(String path, String source, String[] lines) {
        if (path.endsWith(".md")) return markdown(lines);
        if (path.endsWith(".java") && source.length() <= symbols.getMaxInputCharactersPerFile()) {
            return java.extract(source, symbols).declarations().stream()
                    .map(RepositoryEvidenceSymbols.JavaDeclaration::location)
                    .filter(location -> location != null)
                    .map(location -> new Unit(new Range(location.beginLine() - 1, location.endLine()), null))
                    .distinct().toList();
        }
        return List.of();
    }

    private List<Unit> markdown(String[] lines) {
        List<Unit> units = new ArrayList<>();
        for (int start = 0; start < lines.length;) {
            String line = lines[start];
            if (line.isBlank() || line.startsWith("#")) {
                start++;
                continue;
            }
            if (start + 1 < lines.length && line.contains("|")
                    && TABLE_SEPARATOR.matcher(lines[start + 1]).matches()) {
                Range header = new Range(start, start + 2);
                start += 2;
                while (start < lines.length && lines[start].contains("|") && !lines[start].isBlank()) {
                    units.add(new Unit(new Range(start, start + 1), header));
                    start++;
                }
                continue;
            }
            var fence = FENCE.matcher(line);
            if (fence.matches()) {
                String marker = fence.group(1);
                int end = start + 1;
                while (end < lines.length && !closesFence(lines[end], marker)) end++;
                if (end < lines.length) units.add(new Unit(new Range(start, end + 1), null));
                start = end + 1;
                continue;
            }
            int end = start + 1;
            while (end < lines.length && !lines[end].isBlank() && !lines[end].startsWith("#")
                    && !LIST_ITEM.matcher(lines[end]).matches() && !FENCE.matcher(lines[end]).matches()) {
                if (end + 1 < lines.length && TABLE_SEPARATOR.matcher(lines[end + 1]).matches()) break;
                end++;
            }
            units.add(new Unit(new Range(start, end), null));
            start = end;
        }
        return units;
    }

    private boolean closesFence(String line, String marker) {
        String text = line.strip();
        return text.startsWith(marker) && text.chars().allMatch(character -> character == marker.charAt(0));
    }

    record Range(int start, int end) {}
    record Unit(Range body, Range header) {}
}
