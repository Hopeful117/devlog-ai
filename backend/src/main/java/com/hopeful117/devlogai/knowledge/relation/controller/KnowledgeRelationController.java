package com.hopeful117.devlogai.knowledge.relation.controller;

import com.hopeful117.devlogai.authorization.ProjectRouteAccess;
import jakarta.servlet.http.HttpServletRequest;
import com.hopeful117.devlogai.knowledge.relation.dto.request.CreateKnowledgeRelationRequest;
import com.hopeful117.devlogai.knowledge.relation.dto.response.KnowledgeRelationResponse;
import com.hopeful117.devlogai.knowledge.relation.entity.EntityType;
import com.hopeful117.devlogai.knowledge.relation.service.KnowledgeRelationService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.net.URI;
import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping("/api/v1/knowledge-relations")
@RequiredArgsConstructor
public class KnowledgeRelationController {

    private final KnowledgeRelationService knowledgeRelationService;
    private final ProjectRouteAccess access;

    @PostMapping
    public ResponseEntity<KnowledgeRelationResponse> create(
            @Valid @RequestBody CreateKnowledgeRelationRequest request,
            HttpServletRequest httpRequest) {
        access.requireOwner(httpRequest, request::getProjectId, "Project", request.getProjectId());

        KnowledgeRelationResponse response =
                knowledgeRelationService.create(request);

        URI location = URI.create(
                "/api/v1/knowledge-relations/" + response.id()
        );

        return ResponseEntity
                .created(location)
                .body(response);
    }

    @GetMapping("/{id}")
    public ResponseEntity<KnowledgeRelationResponse> getById(
            @PathVariable UUID id,
            HttpServletRequest httpRequest) {
        KnowledgeRelationResponse response = knowledgeRelationService.getById(id);
        access.requireRead(httpRequest, response.projectId(), "KnowledgeRelation", id);
        return ResponseEntity.ok(response);
    }

    @GetMapping("/project/{projectId}")
    public ResponseEntity<List<KnowledgeRelationResponse>> getByProject(
            @PathVariable UUID projectId,
            HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, projectId, "Project", projectId);

        return ResponseEntity.ok(
                knowledgeRelationService.getByProject(projectId)
        );
    }

    @GetMapping("/source/{entityType}/{entityId}")
    public ResponseEntity<List<KnowledgeRelationResponse>> getBySource(
            @PathVariable EntityType entityType,
            @PathVariable UUID entityId,
            HttpServletRequest httpRequest) {

        return ResponseEntity.ok(readable(httpRequest,
                knowledgeRelationService.getBySource(entityType, entityId)));
    }

    @GetMapping("/target/{entityType}/{entityId}")
    public ResponseEntity<List<KnowledgeRelationResponse>> getByTarget(
            @PathVariable EntityType entityType,
            @PathVariable UUID entityId,
            HttpServletRequest httpRequest) {

        return ResponseEntity.ok(readable(httpRequest,
                knowledgeRelationService.getByTarget(entityType, entityId)));
    }

    @DeleteMapping("/{id}")
    public ResponseEntity<Void> delete(@PathVariable UUID id, HttpServletRequest httpRequest) {
        access.requireOwner(httpRequest, () -> knowledgeRelationService.getById(id).projectId(),
                "KnowledgeRelation", id);
        knowledgeRelationService.delete(id);

        return ResponseEntity.noContent().build();
    }

    /** A relation may name an entity of another project, so only its own project decides who reads it. */
    private List<KnowledgeRelationResponse> readable(
            HttpServletRequest httpRequest, List<KnowledgeRelationResponse> relations) {
        return relations.stream()
                .filter(relation -> access.canRead(httpRequest, relation.projectId()))
                .toList();
    }
}
