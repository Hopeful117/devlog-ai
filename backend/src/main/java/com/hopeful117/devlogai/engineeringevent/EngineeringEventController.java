package com.hopeful117.devlogai.engineeringevent;

import com.hopeful117.devlogai.authorization.ProjectRouteAccess;
import jakarta.servlet.http.HttpServletRequest;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import java.util.UUID;

@RestController
@RequiredArgsConstructor
public class EngineeringEventController {
    private final EngineeringEventQueryService service;
    private final ProjectRouteAccess access;
    @GetMapping("/api/v1/projects/{projectId}/engineering-events")
    ResponseEntity<EngineeringEventPageResponse> byProject(@PathVariable UUID projectId,
            @RequestParam(defaultValue = "0") int page, @RequestParam(defaultValue = "20") int size,
            HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, projectId, "Project", projectId);
        return ResponseEntity.ok(service.byProject(projectId, page, size));
    }
    @GetMapping("/api/v1/engineering-events/{id}")
    ResponseEntity<EngineeringEventResponse> get(@PathVariable UUID id,
            HttpServletRequest httpRequest) {
        EngineeringEventResponse response = service.get(id);
        access.requireRead(httpRequest, response.projectId(), "Engineering Event", id);
        return ResponseEntity.ok(response);
    }
}
