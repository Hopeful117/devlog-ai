package com.hopeful117.devlogai.repositorycontext.enrichment;

import java.text.Normalizer;
import com.hopeful117.devlogai.repositorycontext.ContextRequest;
import org.junit.jupiter.api.Test;

import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

class QuestionAwarePassageLocatorTest {
    private final QuestionAwarePassageLocator locator =
            new QuestionAwarePassageLocator();

    @Test
    void selectsStableQuestionRelevantWindowAndReportsInclusiveLines() {
        String source = """
                unrelated opening
                more unrelated text
                unrelated three
                unrelated four
                unrelated five
                unrelated six
                unrelated seven
                unrelated eight
                unrelated nine
                unrelated ten
                unrelated eleven
                unrelated twelve
                callback persistence contract
                validate callback identity before save
                persist the accepted snapshot
                preserve terminal callback digest
                return the stored result
                unrelated ending
                """;
        ContextRequest request = new ContextRequest(null, null, null, List.of(),
                null, null, null, "callback persistence accepted snapshot terminal digest");

        var first = locator.locate(source, request, 250);
        var second = locator.locate(source, request, 250);

        assertEquals(first, second);
        assertTrue(first.startLine() > 0);
        assertTrue(first.startLine() < 13);
        assertTrue(first.text().contains("persist the accepted snapshot"));
        assertTrue(first.text().contains("preserve terminal callback digest"));
    }

    @Test
    void failsClosedWhenRelevantPassageCannotFitWithoutCuttingALine() {
        String source = "callback persistence " + "x".repeat(200);
        ContextRequest request = new ContextRequest(null, null, null, List.of(),
                null, null, null, "callback persistence");

        assertEquals(null, locator.locate(source, request, 40));
    }

    @Test
    void selectsComplementaryWindowsWithinTheCombinedCharacterLimit() {
        String source = String.join("\n",
                "alpha persistence contract", "save accepted snapshot",
                "unrelated context one", "unrelated context two",
                "unrelated context three", "unrelated context four",
                "unrelated context five", "unrelated context six",
                "unrelated context seven", "unrelated context eight",
                "unrelated context nine", "unrelated context ten",
                "unrelated context eleven", "unrelated context twelve",
                "unrelated context thirteen", "unrelated context fourteen",
                "unrelated context fifteen", "unrelated context sixteen",
                "unrelated context seventeen", "unrelated context eighteen",
                "omega validation assertion", "reject unauthorized evidence");
        ContextRequest request = new ContextRequest(null, null, null, List.of(),
                null, null, null, "alpha persistence omega validation");

        var passages = locator.locateComplementary(source, request, 150);

        assertEquals(2, passages.size());
        assertTrue(passages.get(0).text().contains("alpha persistence contract"));
        assertTrue(passages.get(1).text().contains("omega validation assertion"));
        assertTrue(passages.get(0).endLine() < passages.get(1).startLine());
        assertTrue(passages.stream().mapToInt(passage -> passage.text().length()).sum() + 1 <= 150);
    }

    @Test
    void locatesAccentedWordsInEitherUnicodeFormAndReturnsTheSourceVerbatim() {
        String relevant = Normalizer.normalize("Le relevé diffère ici.", Normalizer.Form.NFD);
        String source = "diff of the first commit\n" + "\n".repeat(30) + relevant;
        ContextRequest request = new ContextRequest(null, null, null, List.of(),
                null, null, null, "relevé diffère");

        var passages = locator.locateComplementary(source, request, 40);

        assertEquals(1, passages.size());
        assertTrue(passages.getFirst().text().endsWith(relevant));
        assertTrue(!passages.getFirst().text().contains("commit"));
    }
}
