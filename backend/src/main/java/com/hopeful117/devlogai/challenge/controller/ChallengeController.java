package com.hopeful117.devlogai.challenge.controller;

import com.hopeful117.devlogai.authorization.ProjectRouteAccess;
import jakarta.servlet.http.HttpServletRequest;
import com.hopeful117.devlogai.challenge.dto.request.CreateChallengeRequest;
import com.hopeful117.devlogai.challenge.dto.request.UpdateChallengeRequest;
import com.hopeful117.devlogai.challenge.dto.response.ChallengeResponse;
import com.hopeful117.devlogai.challenge.service.ChallengeService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.net.URI;
import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping("/api/v1/challenges")
@RequiredArgsConstructor
public class ChallengeController {

    private final ChallengeService challengeService;
    private final ProjectRouteAccess access;

    @PostMapping
    public ResponseEntity<ChallengeResponse> create(
            @Valid @RequestBody CreateChallengeRequest request,
            HttpServletRequest httpRequest) {
        access.requireOwner(httpRequest, request::getProjectId, "Project", request.getProjectId());
        ChallengeResponse response = challengeService.create(request);

        URI location = URI.create(
                "/api/v1/challenges/" + response.id()
        );

        return ResponseEntity
                .created(location)
                .body(response);
    }

    @GetMapping("/{id}")
    public ResponseEntity<ChallengeResponse> getById(
            @PathVariable UUID id,
            HttpServletRequest httpRequest) {
        ChallengeResponse response = challengeService.getById(id);
        access.requireRead(httpRequest, response.projectId(), "Challenge", id);
        return ResponseEntity.ok(response);
    }

    @GetMapping("/project/{projectId}")
    public ResponseEntity<List<ChallengeResponse>> getByProject(
            @PathVariable UUID projectId,
            HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, projectId, "Project", projectId);
        return ResponseEntity.ok(
                challengeService.getByProject(projectId)
        );
    }

    @PutMapping("/{id}")
    public ResponseEntity<ChallengeResponse> update(
            @PathVariable UUID id,
            @Valid @RequestBody UpdateChallengeRequest request,
            HttpServletRequest httpRequest) {
        access.requireOwner(httpRequest, () -> challengeService.getById(id).projectId(), "Challenge", id);
        return ResponseEntity.ok(
                challengeService.update(id, request)
        );
    }
}
