package com.hopeful117.devlogai.engineeringcontext;

import com.hopeful117.devlogai.contracts.engineeringcontext.EngineeringContext;
import com.hopeful117.devlogai.contracts.engineeringcontext.DocumentaryEngineeringContext;
import com.hopeful117.devlogai.engineeringcontext.mapper.EngineeringContextContractMapper;
import com.hopeful117.devlogai.project.service.ProjectService;
import com.hopeful117.devlogai.projectcontext.ProjectContextProvider;
import com.hopeful117.devlogai.projectcontext.RepositoryContextAdapter;
import com.hopeful117.devlogai.projectfreshness.AnsweredRevision;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessService;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.util.List;
import java.util.Map;
import java.util.UUID;
import com.hopeful117.devlogai.contracts.engineeringcontext.EvidenceRef;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;

@Service
@RequiredArgsConstructor
public class EngineeringContextFacadeImpl implements EngineeringContextFacade {
    private final ProjectService projectService;
    private final ProjectContextProvider projectContextProvider;
    private final RepositoryContextAdapter repositoryContextAdapter;
    private final ProjectFreshnessService freshnessService;
    private final EngineeringContextContractMapper mapper;

    @Override
    public DocumentaryEngineeringContext getDocumentaryContext(
            String projectSlug, String intent, List<String> files, UUID storyId, String question, String revision
    ) {
        var project = projectService.getBySlugForCoreAuthorization(projectSlug);
        var projectContext = projectContextProvider.build(project.getId());
        var repositoryContext = repositoryContextAdapter.buildDocumentaryContext(
                project.getId(), intent, projectContext, files, storyId, question, revision);
        var context = mapper.toDocumentaryContract(projectContext, repositoryContext, intent, files, storyId,
                AnsweredRevision.state(freshnessService.summary(project.getId()), repositoryContext));
        return new DocumentaryEngineeringContext(DocumentaryEngineeringContext.Execution.STRICT, revision,
                repositoryContext.revisionScope().resolvedRevision(), context);
    }

    @Override
    public EngineeringContext getEngineeringContext(
            String projectSlug,
            String intent,
            List<String> files,
            UUID storyId
    ) {
        var project = projectService.getBySlugForCoreAuthorization(projectSlug);
        var projectId = project.getId();

        var projectContext =
                projectContextProvider.build(projectId);

        var repositoryContext =
                repositoryContextAdapter.buildRepositoryContext(
                        projectId,
                        intent,
                        projectContext,
                        files,
                        storyId
                );

        return mapper.toContract(
                projectContext,
                repositoryContext,
                intent,
                files,
                storyId,
                AnsweredRevision.state(freshnessService.summary(projectId), repositoryContext)
        );
    }

    @Override
    public CanonicalEngineeringContext getCanonicalEngineeringContext(
            String projectSlug, String intent, List<String> files, UUID storyId) {
        return getCanonicalEngineeringContext(projectSlug, intent, files, storyId, null);
    }

    @Override
    public CanonicalEngineeringContext getCanonicalEngineeringContext(
            String projectSlug, String intent, List<String> files, UUID storyId, String question) {
        return getCanonicalEngineeringContext(projectSlug, intent, files, storyId, question, (String) null);
    }

    @Override
    public CanonicalEngineeringContext getCanonicalEngineeringContext(
            String projectSlug, String intent, List<String> files, UUID storyId,
            String question, List<String> queryTerms) {
        return getCanonicalEngineeringContext(
                projectSlug, intent, files, storyId, question, null, queryTerms);
    }

    @Override
    public CanonicalEngineeringContext getCanonicalEngineeringContext(
            String projectSlug, String intent, List<String> files, UUID storyId, String question,
            String revision) {
        return getCanonicalEngineeringContext(
                projectSlug, intent, files, storyId, question, revision, List.of());
    }

    @Override
    public CanonicalEngineeringContext getCanonicalEngineeringContext(
            String projectSlug, String intent, List<String> files, UUID storyId, String question,
            String revision, List<String> queryTerms) {
        var project = projectService.getBySlugForCoreAuthorization(projectSlug);
        var projectContext = projectContextProvider.build(project.getId());
        boolean pinned = revision != null && !revision.isBlank();
        List<String> terms = queryTerms == null ? List.of() : List.copyOf(queryTerms);
        var repositoryContext = !terms.isEmpty()
                ? repositoryContextAdapter.buildRepositoryContext(
                        project.getId(), intent, projectContext, files, storyId, question,
                        revision, terms)
                : pinned
                ? repositoryContextAdapter.buildRepositoryContext(
                        project.getId(), intent, projectContext, files, storyId, question, revision)
                : question == null
                ? repositoryContextAdapter.buildRepositoryContext(project.getId(), intent, projectContext, files, storyId)
                : repositoryContextAdapter.buildRepositoryContext(
                        project.getId(), intent, projectContext, files, storyId, question);
        var freshness = AnsweredRevision.state(freshnessService.summary(project.getId()), repositoryContext);
        EngineeringContext context = mapper.toContract(
                projectContext, repositoryContext, intent, files, storyId, freshness);
        var references = repositoryContext.evidence().stream()
                .filter(e -> e.reference() != null && !e.reference().isBlank())
                .map(e -> new EvidenceRef(e.reference(), e.provenance() == null
                        ? e.reference() : e.provenance().repositoryLocation()))
                .toList();
        Map<String, String> trust = references.stream().collect(java.util.stream.Collectors.toUnmodifiableMap(
                EvidenceRef::reference, ref -> "TECHNICAL_EVIDENCE", (left, right) -> left));
        Map<String, List<String>> relations = repositoryContext.evidence().stream()
                .filter(e -> e.reference() != null)
                .collect(java.util.stream.Collectors.toUnmodifiableMap(
                        RepositoryEvidence::reference,
                        e -> e.relatedReferences() == null ? List.of() : List.copyOf(e.relatedReferences()),
                        (left, right) -> left));
        Map<String, RepositoryEvidence.EvidenceProvenance> provenance = repositoryContext.evidence().stream()
                .filter(e -> e.reference() != null && e.provenance() != null)
                .collect(java.util.stream.Collectors.toUnmodifiableMap(
                        RepositoryEvidence::reference, RepositoryEvidence::provenance, (left, right) -> left));
        Map<String, Object> accounting = Map.of(
                "candidateCount", repositoryContext.candidateCount(),
                "selectedCount", repositoryContext.evidence().size(),
                "discardedCount", repositoryContext.discardedCount(),
                "usedTokens", repositoryContext.usedTokens(),
                "budget", repositoryContext.budget().maximumTokens(),
                "truncated", repositoryContext.truncated());
        Map<String, Object> freshnessSnapshot = new java.util.LinkedHashMap<>();
        freshnessSnapshot.put("summary", freshness);
        freshnessSnapshot.put("warnings", context.metadata() == null
                ? List.of() : context.metadata().warnings());
        return new CanonicalEngineeringContext(context, repositoryContext,
                repositoryContext.contextDigest(), repositoryContext.contextVersion(),
                context.requestEcho(), freshnessSnapshot, accounting, repositoryContext.diagnostics(),
                relations, provenance, trust, references);
    }
}
