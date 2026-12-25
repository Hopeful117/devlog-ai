package com.hopeful117.devlogai.timeline.controller;

import com.hopeful117.devlogai.authorization.ProjectRouteAccess;
import jakarta.servlet.http.HttpServletRequest;
import com.hopeful117.devlogai.timeline.dto.TimelineResponse;
import com.hopeful117.devlogai.timeline.service.TimelineProjectionService;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import java.util.UUID;

@RestController
@RequestMapping("/api/v1/projects")
@RequiredArgsConstructor
public class TimelineController {

    private final TimelineProjectionService timelineService;
    private final ProjectRouteAccess access;

    @GetMapping("/{projectId}/timeline")
    public TimelineResponse getTimeline(
            @PathVariable UUID projectId,
            HttpServletRequest httpRequest
    ) {
        access.requireRead(httpRequest, projectId, "Project", projectId);
        return timelineService.getTimeline(projectId);
    }
}