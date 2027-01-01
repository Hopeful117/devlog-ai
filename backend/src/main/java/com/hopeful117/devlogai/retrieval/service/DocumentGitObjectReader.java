package com.hopeful117.devlogai.retrieval.service;

import com.hopeful117.devlogai.followup.CodedFailureException;
import com.hopeful117.devlogai.followup.FailureClassifier;
import com.hopeful117.devlogai.followup.FollowUpCode;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.time.Duration;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.TreeSet;
import java.util.UUID;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.regex.Pattern;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

/**
 * Read-only, bounded access to the Git objects of a document corpus in an already-present source
 * workspace. This class never fetches or changes the checkout.
 */
@Component
public final class DocumentGitObjectReader {

    private static final Logger log = LoggerFactory.getLogger(DocumentGitObjectReader.class);

    private static final Pattern OBJECT_ID = Pattern.compile("(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})");
    private static final Pattern BLOB_ID = Pattern.compile("(?:[0-9a-f]{40}|[0-9a-f]{64})");
    private static final int MAX_SMALL_OUTPUT_BYTES = 256;
    private static final int MAX_DOCUMENTS = 512;
    private static final int MAX_ERROR_OUTPUT_BYTES = 16 * 1024;
    private static final Duration DEFAULT_COMMAND_TIMEOUT = Duration.ofSeconds(60);

    private final Path workspaceRoot;
    private final Duration commandTimeout;
    private final int maxTreeOutputBytes;

    @Autowired
    public DocumentGitObjectReader(@Value("${collection.workspace-root}") String workspaceRoot) {
        this(Path.of(workspaceRoot), DEFAULT_COMMAND_TIMEOUT, 8 * 1024 * 1024);
    }

    DocumentGitObjectReader(Path workspaceRoot, Duration commandTimeout) {
        this(workspaceRoot, commandTimeout, 8 * 1024 * 1024);
    }

    DocumentGitObjectReader(Path workspaceRoot, Duration commandTimeout, int maxTreeOutputBytes) {
        this.workspaceRoot = workspaceRoot.toAbsolutePath().normalize();
        this.commandTimeout = commandTimeout;
        this.maxTreeOutputBytes = maxTreeOutputBytes;
    }

    public Commit resolve(UUID sourceId, String exactRevision, Duration remaining) {
        if (sourceId == null || exactRevision == null || !OBJECT_ID.matcher(exactRevision).matches()) {
            throw new IllegalStateException("Document inventory requires an exact commit object identifier");
        }
        Path repository = repositoryPath(sourceId);
        String resolved = text(execute(repository,
                List.of("rev-parse", "--verify", exactRevision + "^{commit}"),
                MAX_SMALL_OUTPUT_BYTES, remaining));
        if (!exactRevision.equalsIgnoreCase(resolved)) {
            throw new IllegalStateException("Document revision does not resolve to the exact requested commit");
        }
        String type = text(execute(repository, List.of("cat-file", "-t", resolved),
                MAX_SMALL_OUTPUT_BYTES, remaining));
        if (!"commit".equals(type)) {
            throw new IllegalStateException("Document revision object is not a commit");
        }
        return new Commit(sourceId, repository, resolved.toLowerCase());
    }

    /** Eligible documents of a corpus under its default root. */
    public List<TreeEntry> listEntries(Commit commit, DocumentCorpus corpus, Duration remaining) {
        return listEntries(commit, corpus, corpus.root(), false, remaining);
    }

    /**
     * Eligible documents of a corpus at a commit. Reads the tree only, never a document.
     *
     * @param required a configured root: its absence fails instead of giving an empty corpus (Story 0329)
     */
    public List<TreeEntry> listEntries(Commit commit, DocumentCorpus corpus, String root, boolean required,
            Duration remaining) {
        long started = System.nanoTime();
        if (!regularDirectory(commit, corpus, root, remaining)) {
            if (required) {
                throw new IllegalStateException(corpus.reasonPrefix() + " configured root does not exist: " + root);
            }
            return List.of();
        }

        byte[] output = execute(commit.repository(),
                List.of("ls-tree", "-r", "-z", "--full-tree", commit.objectId(), "--", root + "/"),
                maxTreeOutputBytes, remaining.minusNanos(System.nanoTime() - started));
        List<TreeEntry> eligible = new ArrayList<>();
        for (TreeEntry entry : parseTree(output)) {
            if (!corpus.claims(root, entry.path())) continue;
            if (!regularDocument(corpus, root, entry)) {
                throw new IllegalStateException(
                        corpus.reasonPrefix() + " inventory contains an unsafe Git entry");
            }
            eligible.add(entry);
        }
        Set<String> duplicated = duplicatedNumbers(corpus, root, eligible);
        if (!duplicated.isEmpty()) {
            log.warn("{} documents left out, their number is used more than once: {}", corpus, duplicated);
            eligible.removeIf(entry -> duplicated.contains(corpus.documentNumber(root, entry.path()).orElse("")));
        }
        if (eligible.size() > MAX_DOCUMENTS) {
            throw new IllegalStateException(corpus.reasonPrefix() + " inventory document limit exceeded");
        }
        return List.copyOf(eligible);
    }

    /**
     * Whether the root is a directory of the commit. Every segment is looked at: Git lists nothing behind a
     * symbolic link, which would otherwise read as an absent root.
     *
     * @throws IllegalStateException when the path of the root crosses something else than a directory
     */
    public boolean regularDirectory(Commit commit, DocumentCorpus corpus, String root, Duration remaining) {
        long started = System.nanoTime();
        int end = 0;
        while (end < root.length()) {
            int slash = root.indexOf('/', end);
            end = slash < 0 ? root.length() : slash;
            String prefix = root.substring(0, end);
            List<TreeEntry> found = parseTree(execute(commit.repository(),
                    List.of("ls-tree", "-z", commit.objectId(), "--", prefix),
                    MAX_SMALL_OUTPUT_BYTES + prefix.length() * 4,
                    remaining.minusNanos(System.nanoTime() - started)));
            if (found.isEmpty()) return false;
            if (found.size() != 1 || !"040000".equals(found.getFirst().mode())
                    || !"tree".equals(found.getFirst().type()) || !prefix.equals(found.getFirst().path())) {
                throw new IllegalStateException(corpus.reasonPrefix() + " root path is not a regular Git tree");
            }
            end++;
        }
        return true;
    }

    /** Story 0329 D3: numbers of ADRs carried by several files; Stories keep every file. */
    private static Set<String> duplicatedNumbers(DocumentCorpus corpus, String root, List<TreeEntry> entries) {
        if (corpus != DocumentCorpus.ADR) return Set.of();
        Set<String> seen = new HashSet<>();
        Set<String> duplicated = new TreeSet<>();
        for (TreeEntry entry : entries) {
            String number = corpus.documentNumber(root, entry.path()).orElse("");
            if (!seen.add(number)) duplicated.add(number);
        }
        return duplicated;
    }

    public byte[] readBlob(Commit commit, DocumentCorpus corpus, TreeEntry entry, Duration remaining) {
        if (entry == null || !regularBlob(entry)) {
            throw new IllegalStateException(corpus.reasonPrefix() + " blob reference is invalid");
        }
        return execute(commit.repository(), List.of("cat-file", "blob", entry.objectId()),
                maxTreeOutputBytes, remaining);
    }

    private static boolean regularDocument(DocumentCorpus corpus, String root, TreeEntry entry) {
        return corpus.documentNumber(root, entry.path()).isPresent() && regularBlob(entry);
    }

    private static boolean regularBlob(TreeEntry entry) {
        return ("100644".equals(entry.mode()) || "100755".equals(entry.mode()))
                && "blob".equals(entry.type())
                && BLOB_ID.matcher(entry.objectId()).matches();
    }

    private Path repositoryPath(UUID sourceId) {
        try {
            Path root = workspaceRoot.toRealPath();
            Path repository = root.resolve(sourceId.toString()).normalize();
            if (!repository.startsWith(root)
                    || Files.isSymbolicLink(repository)
                    || !Files.isDirectory(repository, LinkOption.NOFOLLOW_LINKS)) {
                throw new CodedFailureException(
                        FollowUpCode.REVISION_MISSING, "Existing repository workspace is unavailable");
            }
            Path realRepository = repository.toRealPath();
            if (!realRepository.startsWith(root)) {
                throw new IllegalStateException("Document repository workspace escapes its configured root");
            }
            Path gitMetadata = realRepository.resolve(".git");
            if (Files.isSymbolicLink(gitMetadata)
                    || !Files.isDirectory(gitMetadata, LinkOption.NOFOLLOW_LINKS)
                    || !gitMetadata.toRealPath().startsWith(realRepository)) {
                throw new IllegalStateException("Document repository metadata is outside its workspace");
            }
            return realRepository;
        } catch (IOException | SecurityException failure) {
            throw new IllegalStateException("Existing repository workspace is unavailable", failure);
        }
    }

    private byte[] execute(Path repository, List<String> arguments, int outputLimit, Duration remaining) {
        Duration timeout = remaining.compareTo(commandTimeout) < 0 ? remaining : commandTimeout;
        if (timeout.isZero() || timeout.isNegative()) {
            throw new CodedFailureException(FollowUpCode.GIT_TIMEOUT, "Git read deadline exceeded");
        }
        Process process = null;
        ExecutorService readers = Executors.newVirtualThreadPerTaskExecutor();
        Future<CapturedOutput> stdout = null;
        Future<CapturedOutput> stderr = null;
        long deadline = System.nanoTime() + timeout.toNanos();
        try {
            List<String> command = new ArrayList<>(arguments.size() + 2);
            command.add("git");
            command.add("-C");
            command.add(repository.toString());
            command.addAll(arguments);
            ProcessBuilder builder = new ProcessBuilder(command);
            builder.environment().put("GIT_TERMINAL_PROMPT", "0");
            builder.environment().put("GIT_OPTIONAL_LOCKS", "0");
            builder.environment().put("GIT_NO_REPLACE_OBJECTS", "1");
            builder.environment().put("LC_ALL", "C");
            process = builder.start();
            Process started = process;
            stdout = readers.submit(() -> capture(started.getInputStream(), outputLimit));
            stderr = readers.submit(() -> capture(started.getErrorStream(), MAX_ERROR_OUTPUT_BYTES));
            if (!started.waitFor(timeout.toMillis(), TimeUnit.MILLISECONDS)) {
                // Killed with its descendants in the finally block, while they are still linked to it.
                throw new CodedFailureException(FollowUpCode.GIT_TIMEOUT, "Git read timed out");
            }
            CapturedOutput output = awaitOutput(stdout, deadline);
            CapturedOutput error = awaitOutput(stderr, deadline);
            if (output.exceededLimit() || error.exceededLimit()) {
                throw new IllegalStateException("Git output limit exceeded");
            }
            if (started.exitValue() != 0) {
                throw new CodedFailureException(
                        FailureClassifier.fromGitOutput(text(error.bytes())), "Git object operation failed");
            }
            return output.bytes();
        } catch (IOException failure) {
            throw new IllegalStateException("Git object operation failed", failure);
        } catch (InterruptedException failure) {
            Thread.currentThread().interrupt();
            throw new IllegalStateException("Git read was interrupted", failure);
        } catch (TimeoutException failure) {
            throw new CodedFailureException(
                    FollowUpCode.GIT_TIMEOUT, "Git output could not be read completely", failure);
        } catch (ExecutionException failure) {
            throw new IllegalStateException("Git output could not be read completely", failure);
        } finally {
            if (process != null) {
                // Listing descendants scans every process of the machine: only do it for a live one.
                if (process.isAlive()) {
                    process.toHandle().descendants().forEach(ProcessHandle::destroyForcibly);
                    process.destroyForcibly();
                }
                try {
                    process.getInputStream().close();
                    process.getErrorStream().close();
                } catch (IOException ignored) {
                    // The read is already failing; closing pipes is best-effort cleanup.
                }
            }
            if (stdout != null) stdout.cancel(true);
            if (stderr != null) stderr.cancel(true);
            readers.shutdownNow();
        }
    }

    private static CapturedOutput awaitOutput(Future<CapturedOutput> output, long deadline)
            throws InterruptedException, ExecutionException, TimeoutException {
        long remaining = deadline - System.nanoTime();
        if (remaining <= 0) throw new TimeoutException("Git read deadline exceeded");
        return output.get(remaining, TimeUnit.NANOSECONDS);
    }

    private static CapturedOutput capture(InputStream input, int limit) throws IOException {
        ByteArrayOutputStream captured = new ByteArrayOutputStream(Math.min(limit, 8192));
        byte[] buffer = new byte[8192];
        boolean exceeded = false;
        int read;
        while ((read = input.read(buffer)) != -1) {
            int remaining = limit - captured.size();
            if (remaining > 0) captured.write(buffer, 0, Math.min(read, remaining));
            if (read > remaining) exceeded = true;
        }
        return new CapturedOutput(captured.toByteArray(), exceeded);
    }

    private static String text(byte[] bytes) {
        return new String(bytes, StandardCharsets.UTF_8).trim();
    }

    private static List<TreeEntry> parseTree(byte[] bytes) {
        List<TreeEntry> entries = new ArrayList<>();
        int start = 0;
        for (int i = 0; i < bytes.length; i++) {
            if (bytes[i] != 0) continue;
            if (i == start) throw new IllegalStateException("Git tree output is malformed");
            int tab = start;
            while (tab < i && bytes[tab] != '\t') tab++;
            if (tab == i) throw new IllegalStateException("Git tree output is malformed");
            String header = new String(bytes, start, tab - start, StandardCharsets.US_ASCII);
            String[] fields = header.split(" ", -1);
            if (fields.length != 3 || fields[0].isBlank() || fields[1].isBlank()
                    || !OBJECT_ID.matcher(fields[2]).matches()) {
                throw new IllegalStateException("Git tree entry is malformed");
            }
            String path;
            try {
                path = StandardCharsets.UTF_8.newDecoder()
                        .onMalformedInput(CodingErrorAction.REPORT)
                        .onUnmappableCharacter(CodingErrorAction.REPORT)
                        .decode(ByteBuffer.wrap(bytes, tab + 1, i - tab - 1)).toString();
            } catch (CharacterCodingException failure) {
                throw new IllegalStateException("Git path is not valid UTF-8", failure);
            }
            entries.add(new TreeEntry(fields[0], fields[1], fields[2], path));
            start = i + 1;
        }
        if (start != bytes.length) {
            throw new IllegalStateException("Git tree output is truncated");
        }
        return List.copyOf(entries);
    }

    private record CapturedOutput(byte[] bytes, boolean exceededLimit) {}

    public record Commit(UUID sourceId, Path repository, String objectId) {}

    public record TreeEntry(String mode, String type, String objectId, String path) {}
}
