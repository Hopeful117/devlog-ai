package com.hopeful117.devlogai.repositorycontext;

import java.util.regex.Pattern;

/**
 * Where one repository source keeps its documents (Story 0329). A {@code null} root was never configured and
 * means the default one of the corpus. A configured root is kept even when it equals the default: it tells that
 * the user chose it, so that no content is sent to a provider before an explicit start.
 */
public record DocumentRoots(String adr, String stories) {

    public static final DocumentRoots DEFAULT = new DocumentRoots(null, null);

    private static final int MAX_LENGTH = 255;
    private static final Pattern SEGMENT = Pattern.compile("[\\p{L}\\p{N}._][\\p{L}\\p{N}._-]*");

    /** The root in effect for a corpus. */
    public String root(DocumentCorpus corpus) {
        String configured = corpus == DocumentCorpus.ADR ? adr : stories;
        return configured == null ? corpus.root() : configured;
    }

    public boolean configured(DocumentCorpus corpus) {
        return (corpus == DocumentCorpus.ADR ? adr : stories) != null;
    }

    /**
     * A relative directory inside the repository, without a trailing slash. Symbolic links cannot be seen in the
     * text: they are refused where the repository is read.
     *
     * @throws IllegalArgumentException when the text is not such a directory
     */
    public static String normalize(String root) {
        String value = root == null ? "" : root.strip();
        while (value.endsWith("/")) value = value.substring(0, value.length() - 1);
        if (value.isEmpty() || value.length() > MAX_LENGTH) {
            throw new IllegalArgumentException("A document root is a directory of at most 255 characters");
        }
        for (String segment : value.split("/", -1)) {
            if (!SEGMENT.matcher(segment).matches() || segment.equals(".") || segment.equals("..")
                    || segment.equalsIgnoreCase(".git")) {
                throw new IllegalArgumentException("A document root is a relative directory inside the repository, "
                        + "without \"..\", made of letters, digits, \".\", \"_\" and \"-\"");
            }
        }
        return value;
    }
}
