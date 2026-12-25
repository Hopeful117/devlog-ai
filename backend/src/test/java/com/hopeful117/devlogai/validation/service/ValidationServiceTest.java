package com.hopeful117.devlogai.validation.service;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.CoreProjectAuthorizationService;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.validation.entity.DecisionChannel;
import org.junit.jupiter.api.BeforeEach;
import com.hopeful117.devlogai.proposal.entity.ProposalStatus;
import com.hopeful117.devlogai.proposal.entity.ValidatableProposal;
import com.hopeful117.devlogai.proposal.repository.ValidatableProposalRepository;
import com.hopeful117.devlogai.validation.dto.request.CreateValidationRequest;
import com.hopeful117.devlogai.validation.dto.response.ValidationResponse;
import com.hopeful117.devlogai.validation.entity.Validation;
import com.hopeful117.devlogai.validation.entity.ValidationDecision;
import com.hopeful117.devlogai.validation.mapper.ValidationMapper;
import com.hopeful117.devlogai.validation.repository.ValidationRepository;
import com.hopeful117.devlogai.insight.entity.InsightSeverity;
import com.hopeful117.devlogai.shared.exception.ConflictException;
import com.hopeful117.devlogai.shared.exception.EntityNotFoundException;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

import java.util.Optional;
import java.util.UUID;

import static org.assertj.core.api.AssertionsForClassTypes.assertThat;
import static org.assertj.core.api.AssertionsForClassTypes.assertThatThrownBy;
import static org.mockito.Mockito.*;

@ExtendWith(MockitoExtension.class)
class ValidationServiceTest {
    private static final AuthenticatedPrincipal OWNER =
            new AuthenticatedPrincipal("owner-subject", PrincipalKind.HUMAN, "test-issuer");

    private final Project project = Project.builder().id(UUID.randomUUID()).build();

    @BeforeEach
    void callerOwnsTheProject() {
        service = new ValidationServiceImpl(validationRepository, proposalRepository, validationMapper,
                authorization, new ProposalDecisionRecorder(validationRepository, proposalRepository,
                        validationMapper, promotionService, trustedKnowledgeDuplicateGuard));
        lenient().when(authorization.isHumanProjectOwner(OWNER, project)).thenReturn(true);
    }

    @Mock
    ValidationRepository validationRepository;

    @Mock
    ValidationMapper validationMapper;

    @Mock
    ValidatableProposalRepository proposalRepository;

    @Mock
    ProposalPromotionService promotionService;

    @Mock
    TrustedKnowledgeDuplicateGuard trustedKnowledgeDuplicateGuard;

    @Mock
    CoreProjectAuthorizationService authorization;

    ValidationServiceImpl service;

    @Test
    void shouldAcceptProposal() {

        UUID proposalId = UUID.randomUUID();

        ValidatableProposal proposal =
                ValidatableProposal.builder()
                        .id(proposalId)
                        .project(project)
                        .status(ProposalStatus.PROPOSED)
                        .build();

        CreateValidationRequest request =
                new CreateValidationRequest(
                        proposalId,
                        ValidationDecision.ACCEPTED,
                        "Approved",
                        InsightSeverity.WARNING
                );

        Validation validation =
                Validation.builder()
                        .build();

        Validation savedValidation =
                Validation.builder()
                        .id(UUID.randomUUID())
                        .proposal(proposal)
                        .decision(ValidationDecision.ACCEPTED)
                        .build();

        ValidationResponse response =
                mock(ValidationResponse.class);

        when(proposalRepository.findByIdForValidation(proposalId))
                .thenReturn(Optional.of(proposal));

        when(validationRepository.existsByProposalId(proposalId))
                .thenReturn(false);

        when(validationMapper.toEntity(request))
                .thenReturn(validation);

        when(validationRepository.save(validation))
                .thenReturn(savedValidation);

        when(validationMapper.toResponse(savedValidation))
                .thenReturn(response);

        ValidationResponse result =
                service.validate(request, OWNER);

        assertThat(result)
                .isSameAs(response);

        assertThat(proposal.getStatus())
                .isEqualTo(ProposalStatus.ACCEPTED);

        assertThat(proposal.getDecidedAt())
                .isNotNull();

        assertThat(validation.getProposal())
                .isSameAs(proposal);
        assertThat(validation.getChannel()).isEqualTo(DecisionChannel.WEB);
        assertThat(validation.getDecidedBy()).isEqualTo("owner-subject");
        assertThat(validation.getDecidedByKind()).isEqualTo(PrincipalKind.HUMAN);
        assertThat(validation.getValidatedBy()).isNull();

        verify(proposalRepository)
                .save(proposal);

        verify(validationRepository)
                .save(validation);

        verify(trustedKnowledgeDuplicateGuard).assertCanAccept(proposal);
        verify(promotionService).promote(proposal, savedValidation, InsightSeverity.WARNING);
    }
    @Test
    void shouldRejectWhenProposalDoesNotExist() {

        UUID proposalId = UUID.randomUUID();

        CreateValidationRequest request =
                new CreateValidationRequest(
                        proposalId,
                        ValidationDecision.ACCEPTED,
                        "Approved"
                );

        when(proposalRepository.findByIdForValidation(proposalId))
                .thenReturn(Optional.empty());

        assertThatThrownBy(() ->
                service.validate(request, OWNER)
        )
                .isInstanceOf(EntityNotFoundException.class)
                .hasMessageContaining(proposalId.toString());

        verify(proposalRepository)
                .findByIdForValidation(proposalId);

        verifyNoInteractions(validationRepository);
        verifyNoInteractions(validationMapper);
    }
    @Test
    void shouldRejectAlreadyAcceptedProposal() {

        UUID proposalId = UUID.randomUUID();

        ValidatableProposal proposal =
                ValidatableProposal.builder()
                        .id(proposalId)
                        .project(project)
                        .status(ProposalStatus.ACCEPTED)
                        .build();

        CreateValidationRequest request =
                new CreateValidationRequest(
                        proposalId,
                        ValidationDecision.REJECTED,
                        "Changed my mind"
                );

        when(proposalRepository.findByIdForValidation(proposalId))
                .thenReturn(Optional.of(proposal));

        assertThatThrownBy(() ->
                service.validate(request, OWNER)
        )
                .isInstanceOf(ConflictException.class)
                .hasMessage("Proposal has already been decided");

        verify(proposalRepository)
                .findByIdForValidation(proposalId);

        verifyNoInteractions(validationRepository);
        verifyNoInteractions(validationMapper);

        assertThat(proposal.getStatus())
                .isEqualTo(ProposalStatus.ACCEPTED);
    }
    @Test
    void shouldRejectAlreadyRejectedProposal() {

        UUID proposalId = UUID.randomUUID();

        ValidatableProposal proposal =
                ValidatableProposal.builder()
                        .id(proposalId)
                        .project(project)
                        .status(ProposalStatus.REJECTED)
                        .build();

        CreateValidationRequest request =
                new CreateValidationRequest(
                        proposalId,
                        ValidationDecision.ACCEPTED,
                        "Trying to accept again"
                );

        when(proposalRepository.findByIdForValidation(proposalId))
                .thenReturn(Optional.of(proposal));

        assertThatThrownBy(() ->
                service.validate(request, OWNER)
        )
                .isInstanceOf(ConflictException.class)
                .hasMessage("Proposal has already been decided");

        verify(proposalRepository)
                .findByIdForValidation(proposalId);

        verifyNoInteractions(validationRepository);
        verifyNoInteractions(validationMapper);

        assertThat(proposal.getStatus())
                .isEqualTo(ProposalStatus.REJECTED);
    }
    @Test
    void shouldRejectAlreadyValidatedProposal() {

        UUID proposalId = UUID.randomUUID();

        ValidatableProposal proposal =
                ValidatableProposal.builder()
                        .id(proposalId)
                        .project(project)
                        .status(ProposalStatus.PROPOSED)
                        .build();

        CreateValidationRequest request =
                new CreateValidationRequest(
                        proposalId,
                        ValidationDecision.ACCEPTED,
                        "Approved"
                );

        when(proposalRepository.findByIdForValidation(proposalId))
                .thenReturn(Optional.of(proposal));

        when(validationRepository.existsByProposalId(proposalId))
                .thenReturn(true);

        assertThatThrownBy(() ->
                service.validate(request, OWNER)
        )
                .isInstanceOf(ConflictException.class)
                .hasMessage("Proposal has already been validated");

        verify(proposalRepository)
                .findByIdForValidation(proposalId);

        verify(validationRepository)
                .existsByProposalId(proposalId);

        verifyNoInteractions(validationMapper);

        verify(proposalRepository, never())
                .save(any());

        verify(validationRepository, never())
                .save(any());

        assertThat(proposal.getStatus())
                .isEqualTo(ProposalStatus.PROPOSED);
    }
    @Test
    void shouldRejectWhenValidationDoesNotExist() {

        UUID validationId = UUID.randomUUID();

        when(validationRepository.findById(validationId))
                .thenReturn(Optional.empty());

        assertThatThrownBy(() ->
                service.getById(validationId, OWNER)
        )
                .isInstanceOf(EntityNotFoundException.class)
                .hasMessageContaining(validationId.toString());

        verify(validationRepository)
                .findById(validationId);

        verifyNoInteractions(validationMapper);
    }
    @Test
    void shouldRejectWhenValidationDoesNotExistForProposal() {

        UUID proposalId = UUID.randomUUID();

        when(validationRepository.findByProposalId(proposalId))
                .thenReturn(Optional.empty());

        assertThatThrownBy(() ->
                service.getByProposalId(proposalId, OWNER)
        )
                .isInstanceOf(EntityNotFoundException.class)
                .hasMessageContaining(proposalId.toString());

        verify(validationRepository)
                .findByProposalId(proposalId);

        verifyNoInteractions(validationMapper);
    }
    @Test
    void shouldNotRunDuplicateGuardForRejectedProposal() {
        UUID proposalId = UUID.randomUUID();
        ValidatableProposal proposal = ValidatableProposal.builder()
                .id(proposalId)
                .project(project)
                .status(ProposalStatus.PROPOSED)
                .build();
        CreateValidationRequest request = new CreateValidationRequest(
                proposalId,
                ValidationDecision.REJECTED,
                "Rejected"
        );
        Validation validation = Validation.builder().build();
        Validation savedValidation = Validation.builder()
                .id(UUID.randomUUID())
                .proposal(proposal)
                .decision(ValidationDecision.REJECTED)
                .build();
        ValidationResponse response = mock(ValidationResponse.class);

        when(proposalRepository.findByIdForValidation(proposalId)).thenReturn(Optional.of(proposal));
        when(validationRepository.existsByProposalId(proposalId)).thenReturn(false);
        when(validationMapper.toEntity(request)).thenReturn(validation);
        when(validationRepository.save(validation)).thenReturn(savedValidation);
        when(validationMapper.toResponse(savedValidation)).thenReturn(response);

        ValidationResponse result = service.validate(request, OWNER);

        assertThat(result).isSameAs(response);
        verifyNoInteractions(trustedKnowledgeDuplicateGuard);
        verify(promotionService, never()).promote(any(), any(), any());
    }

    @Test
    void shouldRejectAcceptedProposalWhenTrustedDuplicateGuardFails() {
        UUID proposalId = UUID.randomUUID();
        ValidatableProposal proposal = ValidatableProposal.builder()
                .id(proposalId)
                .project(project)
                .status(ProposalStatus.PROPOSED)
                .build();
        CreateValidationRequest request = new CreateValidationRequest(
                proposalId,
                ValidationDecision.ACCEPTED,
                "Approved",
                InsightSeverity.INFO
        );

        when(proposalRepository.findByIdForValidation(proposalId)).thenReturn(Optional.of(proposal));
        when(validationRepository.existsByProposalId(proposalId)).thenReturn(false);
        doThrow(new ConflictException("Accepted insight would create duplicate trusted knowledge"))
                .when(trustedKnowledgeDuplicateGuard).assertCanAccept(proposal);

        assertThatThrownBy(() -> service.validate(request, OWNER))
                .isInstanceOf(ConflictException.class)
                .hasMessage("Accepted insight would create duplicate trusted knowledge");

        assertThat(proposal.getStatus()).isEqualTo(ProposalStatus.PROPOSED);
        assertThat(proposal.getDecidedAt()).isNull();
        verify(validationRepository, never()).save(any());
        verify(proposalRepository, never()).save(any());
        verifyNoInteractions(promotionService);
    }

    @Test
    void shouldRefuseACallerWhoDoesNotOwnTheProjectBeforeRevealingItsState() {
        UUID proposalId = UUID.randomUUID();
        AuthenticatedPrincipal other = new AuthenticatedPrincipal(
                "other-subject", PrincipalKind.HUMAN, "test-issuer");
        ValidatableProposal proposal = ValidatableProposal.builder()
                .id(proposalId)
                .project(project)
                .status(ProposalStatus.ACCEPTED)
                .build();
        CreateValidationRequest request = new CreateValidationRequest(
                proposalId, ValidationDecision.REJECTED, "No");
        when(proposalRepository.findByIdForValidation(proposalId)).thenReturn(Optional.of(proposal));

        assertThatThrownBy(() -> service.validate(request, other))
                .isInstanceOf(ProposalDecisionForbiddenException.class);

        assertThat(proposal.getStatus()).isEqualTo(ProposalStatus.ACCEPTED);
        verify(proposalRepository, never()).save(any());
        verifyNoInteractions(validationRepository, validationMapper, promotionService);
    }
}
