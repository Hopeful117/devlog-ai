package com.hopeful117.devlogai.story.service;

import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import com.hopeful117.devlogai.collection.workspace.WorkspaceManager;
import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.project.repository.ProjectRepository;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.repositorycontext.DocumentRoots;
import com.hopeful117.devlogai.repositorycontext.DocumentRootsResolver;
import com.hopeful117.devlogai.shared.exception.ConflictException;
import com.hopeful117.devlogai.shared.exception.EntityNotFoundException;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import com.hopeful117.devlogai.story.entity.EngineeringStory;
import com.hopeful117.devlogai.story.entity.StoryStatus;
import com.hopeful117.devlogai.story.repository.EngineeringStoryRepository;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.TreeMap;
import java.util.UUID;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

@Service
public class StoryCatalogSynchronizationServiceImpl implements StoryCatalogSynchronizationService {

    /** Relative to the Story root of the source. */
    private static final Pattern STORY_DIRECTORY = Pattern.compile("(\\d{1,9})-([^/]+)/story\\.md");
    private static final int MAX_TITLE_CHARACTERS = 255;
    private static final Pattern STORY_TITLE = Pattern.compile(
            "(?m)^#\\s+(?:Story|Engineering Story)(?:\\s+(\\d+))?\\s*(?:-|—|:)\\s*(.+?)\\s*$");

    private final ProjectRepository projectRepository;
    private final SourceRepository sourceRepository;
    private final WorkspaceManager workspaceManager;
    private final EngineeringStoryRepository storyRepository;
    private DocumentRootsResolver documentRoots = DocumentRootsResolver.DEFAULTS;

    @Autowired
    public void setDocumentRoots(DocumentRootsResolver documentRoots) {
        this.documentRoots = documentRoots;
    }

    public StoryCatalogSynchronizationServiceImpl(
            ProjectRepository projectRepository,
            SourceRepository sourceRepository,
            WorkspaceManager workspaceManager,
            EngineeringStoryRepository storyRepository
    ) {
        this.projectRepository = projectRepository;
        this.sourceRepository = sourceRepository;
        this.workspaceManager = workspaceManager;
        this.storyRepository = storyRepository;
    }

    @Override
    @Transactional
    public StoryCatalogSynchronizationResult synchronize(UUID projectId, String targetRevision) {
        Project project = projectRepository.findById(projectId)
                .orElseThrow(() -> new EntityNotFoundException("Project", projectId));
        List<Source> sources = sourceRepository
                .findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(projectId);
        if (sources.isEmpty()) {
            throw new EntityNotFoundException("ActiveSource", projectId);
        }
        if (sources.size() > 1) {
            throw new ConflictException("Story synchronization requires exactly one active source");
        }
        SynchronizedWorkspace workspace = workspaceManager.synchronize(sources.getFirst(), targetRevision);
        return synchronize(project, workspace);
    }

    @Override
    @Transactional
    public StoryCatalogSynchronizationResult synchronize(Project project, SynchronizedWorkspace workspace) {
        if (workspace == null || workspace.path() == null || workspace.resolvedRevision() == null) {
            throw new IllegalArgumentException("A synchronized workspace with a resolved revision is required");
        }
        if (project == null || project.getId() == null) {
            throw new IllegalArgumentException("A project with an id is required");
        }

        DocumentRoots roots = documentRoots.rootsFor(workspace.sourceId());
        RepositoryCatalog catalog = workspace.readPinned(
                () -> discover(workspace.path(), roots),
                () -> {
                    throw new ConflictException(
                            "The source checkout moved to another revision during synchronization");
                });
        List<DiscoveredStory> discovered = catalog.stories();
        // The catalog belongs to the project, which may have several sources importing at once.
        storyRepository.acquireCatalogLock("story-catalog:" + project.getId());
        Map<Integer, EngineeringStory> existing = new HashMap<>();
        for (EngineeringStory story : storyRepository.findByProject_Id(project.getId())) {
            existing.put(story.getStoryNumber(), story);
        }

        int created = 0;
        int updated = 0;
        int unchanged = 0;
        for (DiscoveredStory candidate : discovered) {
            EngineeringStory story = existing.get(candidate.storyNumber());
            if (story == null) {
                storyRepository.save(EngineeringStory.builder()
                        .project(project)
                        .storyNumber(candidate.storyNumber())
                        .title(candidate.title())
                        .storyPath(candidate.storyPath())
                        .status(StoryStatus.REGISTERED)
                        .build());
                created++;
                continue;
            }
            boolean changed = false;
            if (!candidate.title().equals(story.getTitle())) {
                story.setTitle(candidate.title());
                changed = true;
            }
            if (!candidate.storyPath().equals(story.getStoryPath())) {
                story.setStoryPath(candidate.storyPath());
                changed = true;
            }
            if (changed) {
                storyRepository.save(story);
                updated++;
            } else {
                unchanged++;
            }
        }

        List<String> warnings = catalog.warnings();
        return new StoryCatalogSynchronizationResult(
                project.getId(), workspace.sourceId(), workspace.resolvedRevision(),
                created, updated, unchanged, warnings.size(), warnings);
    }

    /**
     * Story 0329 D4: a Story that cannot be registered is skipped with a warning and never fails the catalog.
     * Every Story sharing a number is skipped: nothing tells which one is meant.
     */
    private RepositoryCatalog discover(Path workspace, DocumentRoots roots) {
        String root = roots.root(DocumentCorpus.ENGINEERING_STORY);
        Path directory = workspace;
        for (String segment : root.split("/")) {
            directory = directory.resolve(segment);
            if (Files.isSymbolicLink(directory)) {
                return new RepositoryCatalog(List.of(),
                        List.of("Story root crosses a symbolic link and is not read: " + root));
            }
        }
        if (!Files.isDirectory(directory, LinkOption.NOFOLLOW_LINKS)) {
            // The default root is often absent; a configured one is expected to be there.
            return new RepositoryCatalog(List.of(), roots.configured(DocumentCorpus.ENGINEERING_STORY)
                    ? List.of("Configured Story root does not exist: " + root) : List.of());
        }

        List<String> paths;
        try (var files = Files.walk(directory)) {
            paths = files.filter(path -> path.getFileName().toString().equals("story.md"))
                    .filter(path -> !Files.isDirectory(path, LinkOption.NOFOLLOW_LINKS))
                    .map(path -> workspace.relativize(path).toString().replace('\\', '/'))
                    .sorted()
                    .toList();
        } catch (IOException exception) {
            throw new UncheckedIOException("Unable to scan repository Story catalog", exception);
        }

        List<String> warnings = new ArrayList<>();
        Map<Integer, List<String>> numbered = new TreeMap<>();
        for (String path : paths) {
            Matcher matcher = STORY_DIRECTORY.matcher(path.substring(root.length() + 1));
            if (!matcher.matches()) {
                warnings.add("Skipped non-numbered Story path: " + path);
            } else if (!Files.isRegularFile(workspace.resolve(path), LinkOption.NOFOLLOW_LINKS)) {
                warnings.add("Skipped Story that is not a regular file: " + path);
            } else {
                numbered.computeIfAbsent(Integer.parseInt(matcher.group(1)), ignored -> new ArrayList<>()).add(path);
            }
        }

        List<DiscoveredStory> stories = new ArrayList<>();
        numbered.forEach((number, files) -> {
            if (files.size() > 1) {
                files.forEach(path -> warnings.add("Skipped duplicate Story number " + number + ": " + path));
                return;
            }
            parse(number, root, files.getFirst(), workspace.resolve(files.getFirst()), warnings)
                    .ifPresent(stories::add);
        });
        return new RepositoryCatalog(stories, warnings);
    }

    private Optional<DiscoveredStory> parse(
            int pathNumber, String root, String relativePath, Path path, List<String> warnings) {
        String content;
        try {
            content = Files.readString(path);
        } catch (IOException exception) {
            warnings.add("Skipped unreadable Story: " + relativePath);
            return Optional.empty();
        }
        Matcher title = STORY_TITLE.matcher(content);
        String heading;
        if (title.find()) {
            String titleNumber = title.group(1);
            if (titleNumber != null && !titleNumber.replaceFirst("^0+(?!$)", "").equals(Integer.toString(pathNumber))) {
                warnings.add("Skipped Story number mismatch in " + relativePath + ": path=" + pathNumber
                        + ", heading=" + titleNumber);
                return Optional.empty();
            }
            heading = title.group(0).substring(2).trim();
        } else {
            Matcher directory = STORY_DIRECTORY.matcher(relativePath.substring(root.length() + 1));
            directory.matches();
            heading = "Story " + directory.group(1) + " - " + directory.group(2).replace('-', ' ').strip();
        }
        if (heading.length() > MAX_TITLE_CHARACTERS) heading = heading.substring(0, MAX_TITLE_CHARACTERS);
        return Optional.of(new DiscoveredStory(pathNumber, heading, relativePath));
    }

    private record RepositoryCatalog(List<DiscoveredStory> stories, List<String> warnings) {}

    private record DiscoveredStory(int storyNumber, String title, String storyPath) {}
}
