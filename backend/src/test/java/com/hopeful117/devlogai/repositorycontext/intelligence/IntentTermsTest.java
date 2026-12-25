package com.hopeful117.devlogai.repositorycontext.intelligence;

import org.junit.jupiter.api.Test;

import java.text.Normalizer;
import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;

class IntentTermsTest {

    @Test
    void accentedWordsStayWhole() {
        assertEquals(List.of("diffère", "pourquoi", "relevé"),
                IntentTerms.extract("Pourquoi le relevé diffère-t-il ?"));
        assertEquals(List.of("größe", "señal", "échoué"),
                IntentTerms.extract("Größe, señal; ÉCHOUÉ"));
    }

    @Test
    void apostrophesStillSeparateContractions() {
        assertEquals(List.of("don", "entrée", "impact", "étude"),
                IntentTerms.extract("l'étude d’impact n'a qu'1 entrée, don't"));
    }

    @Test
    void canonicallyEquivalentFormsGiveTheSameTermsAndMatches() {
        String composed = Normalizer.normalize("Le relevé ÉCHOUÉ diffère", Normalizer.Form.NFC);
        String decomposed = Normalizer.normalize(composed, Normalizer.Form.NFD);
        List<String> terms = IntentTerms.extract(composed);

        assertEquals(terms, IntentTerms.extract(decomposed));
        assertEquals(3, IntentTerms.matches(terms, composed));
        assertEquals(3, IntentTerms.matches(terms, decomposed));
    }

    @Test
    void anAccentedWordDoesNotMatchItsUnaccentedFragment() {
        assertEquals(0, IntentTerms.matches(IntentTerms.extract("diffère"), "COMMIT_DIFF CommitDiff.java"));
        assertEquals(1, IntentTerms.matches(IntentTerms.extract("diff"), "COMMIT_DIFF CommitDiff.java"));
    }

    @Test
    void asciiTermsAreUnchanged() {
        assertEquals(List.of("0282", "adr", "aitaskresultservice", "backend", "handle", "history",
                        "java", "project", "src", "story", "sync", "v12"),
                IntentTerms.extract("AiTaskResultService handle story-0282, sync_project_history "
                        + "ADR-86 v12 backend/src/A.java"));
        assertEquals(List.of(), IntentTerms.extract(null));
        assertEquals(List.of(), IntentTerms.extract(" - a b1 "));
    }

    @Test
    void symbolsAreStillSeparators() {
        assertEquals(List.of("done", "next", "warning"),
                IntentTerms.extract("\u26A0\uFE0Fwarning \u2192next\u2026 done\u00B2"));
    }
}
