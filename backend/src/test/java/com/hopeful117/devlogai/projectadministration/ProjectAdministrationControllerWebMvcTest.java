package com.hopeful117.devlogai.projectadministration;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.shared.controller.ControllerWebMvcTestSupport;
import org.junit.jupiter.api.Test;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;

import java.util.List;
import java.util.Optional;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

class ProjectAdministrationControllerWebMvcTest extends ControllerWebMvcTestSupport {
    private static final String BASE = "/api/v1/project-administration";
    private static final String ARCHIVE = "{\"operation\":\"ARCHIVE\",\"projectSlug\":\"test\",\"clientConfirmed\":true}";
    private final ClientProjectAdministrationService service = mock(ClientProjectAdministrationService.class);

    @Test
    void requiresAnAuthenticatedCallerAndAKnownOperation() throws Exception {
        MockMvc anonymous = mvc(null);
        anonymous.perform(get(BASE + "/projects")).andExpect(status().isUnauthorized());
        MockMvc agent = mvc(new AuthenticatedPrincipal("agent", PrincipalKind.AI_AGENT, "issuer"));
        for (String path : List.of("/preview", "/operations")) {
            anonymous.perform(json(path, ARCHIVE)).andExpect(status().isUnauthorized());
            agent.perform(json(path, "{\"operation\":\"ARCHIVE\"}")).andExpect(status().isBadRequest());
            agent.perform(json(path, ARCHIVE.replace("ARCHIVE", "RENAME"))).andExpect(status().isBadRequest());
        }
        verifyNoInteractions(service);
    }

    @Test
    void namesTheReasonOfARefusal() throws Exception {
        MockMvc agent = mvc(new AuthenticatedPrincipal("agent", PrincipalKind.AI_AGENT, "issuer"));
        when(service.preview(any(), any())).thenThrow(new ProjectAdministrationForbiddenException());
        when(service.submit(any(), any())).thenThrow(new ProjectAdministrationRefusedException("reason."));
        agent.perform(json("/preview", ARCHIVE)).andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("PROJECT_ADMINISTRATION_FORBIDDEN"));
        agent.perform(json("/operations", ARCHIVE)).andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("PROJECT_ADMINISTRATION_REFUSED"))
                .andExpect(jsonPath("$.message").value("Nothing was changed: reason."));
    }

    private static org.springframework.test.web.servlet.request.MockHttpServletRequestBuilder json(
            String path, String body) {
        return post(BASE + path).contentType(MediaType.APPLICATION_JSON).content(body);
    }

    private MockMvc mvc(AuthenticatedPrincipal principal) {
        return mockMvc(new ProjectAdministrationController(service, request -> Optional.ofNullable(principal)));
    }
}
