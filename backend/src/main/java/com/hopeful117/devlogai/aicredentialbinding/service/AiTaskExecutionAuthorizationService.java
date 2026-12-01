package com.hopeful117.devlogai.aicredentialbinding.service;

import com.hopeful117.devlogai.ai.task.entity.AiTask;
import com.hopeful117.devlogai.aiuserconfiguration.entity.AiUserConfiguration;
import com.hopeful117.devlogai.aiuserconfiguration.model.AiUserConfigurationState;
import com.hopeful117.devlogai.aiuserconfiguration.repository.AiUserConfigurationRepository;
import com.hopeful117.devlogai.aiuserconfiguration.service.AiUserConfigurationService;
import com.hopeful117.devlogai.aicredentialbinding.entity.AiCredentialBinding;
import com.hopeful117.devlogai.aicredentialbinding.model.AiProviderIdentity;
import com.hopeful117.devlogai.aicredentialbinding.repository.AiCredentialAssociationRepository;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.project.entity.Project;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.Optional;
import java.util.Map;

/** Core-owned authorization boundary for user-bound AI task execution. */
@Service
@RequiredArgsConstructor
public class AiTaskExecutionAuthorizationService {
    private final AiUserConfigurationRepository configurationRepository;
    private final AiUserConfigurationService configurationService;
    private final AiCredentialAssociationRepository associationRepository;
    private final AiCredentialBindingService bindingService;

    @Transactional
    public AuthorizedExecution authorizeAndIssue(AuthenticatedPrincipal principal, AiTask task) {
        return authorize(principal, task, true);
    }

    /**
     * Story 0241: authorize the principal and issue the task binding without
     * writing the execution identity on the task. Tasks outside Story Context
     * record provider and model atomically with the prompt identity at
     * callback time (ck_ai_task_prompt_execution_identity).
     */
    @Transactional
    public AuthorizedExecution authorizeAndIssueBinding(AuthenticatedPrincipal principal, AiTask task) {
        return authorize(principal, task, false);
    }

    private AuthorizedExecution authorize(AuthenticatedPrincipal principal, AiTask task,
                                          boolean recordExecutionIdentity) {
        if (principal == null) {
            throw new IllegalStateException("authenticated principal is required for user-bound AI execution");
        }
        AiUserConfiguration configuration = configurationRepository.findByPrincipalId(principal.principalId())
                .orElseThrow(() -> rejected("AI user configuration is not ready"));
        String provider = AiProviderIdentity.engineProvider(configuration.getProvider());
        var association = associationRepository.findByPrincipalIdAndProvider(principal.principalId(), provider);
        AiUserConfigurationState state = configurationService.state(Optional.of(configuration), association);
        if (state != AiUserConfigurationState.READY) {
            throw rejected("AI user configuration is not READY: " + state);
        }
        if (!AiProviderIdentity.isChatGpt(configuration.getProvider())
                && !"anthropic".equals(configuration.getProvider())) {
            throw rejected("provider is not supported for user-bound Story Agent execution");
        }
        AiCredentialBinding binding = bindingService.issue(principal, task.getId(), provider);
        if (recordExecutionIdentity) {
            task.setProvider(provider);
            task.setModelIdentifier(configuration.getSelectedModel());
        }
        return new AuthorizedExecution(binding, provider, configuration.getSelectedModel(),
                configuration.getAllowedParameters());
    }

    /**
     * Issues a binding for a bounded auxiliary execution which is not an AiTask.
     * The UUID is the execution identity used by the AI Engine binding registry.
     */
    @Transactional
    public AuthorizedExecution authorizeAuxiliaryAndIssue(AuthenticatedPrincipal principal,
                                                          java.util.UUID executionId,
                                                          Project project) {
        if (principal == null) {
            throw new IllegalStateException("authenticated principal is required for user-bound AI execution");
        }
        AiUserConfiguration configuration = configurationRepository.findByPrincipalId(principal.principalId())
                .orElseThrow(() -> rejected("AI user configuration is not ready"));
        String provider = AiProviderIdentity.engineProvider(configuration.getProvider());
        var association = associationRepository.findByPrincipalIdAndProvider(principal.principalId(), provider);
        AiUserConfigurationState state = configurationService.state(Optional.of(configuration), association);
        if (state != AiUserConfigurationState.READY) {
            throw rejected("AI user configuration is not READY: " + state);
        }
        if (!AiProviderIdentity.isChatGpt(configuration.getProvider())) {
            throw rejected("Query Understanding requires the ChatGPT OAuth provider");
        }
        AiCredentialBinding binding = bindingService.issueAuxiliary(principal, executionId, project, provider);
        return new AuthorizedExecution(binding, provider, configuration.getSelectedModel(),
                configuration.getAllowedParameters());
    }

    private IllegalStateException rejected(String message) {
        return new IllegalStateException(message);
    }

    public record AuthorizedExecution(AiCredentialBinding binding, String provider, String model,
                                      Map<String, Object> allowedParameters) {
    }
}
