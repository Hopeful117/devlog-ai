package com.hopeful117.devlogai.shared.exception.handler;

import com.hopeful117.devlogai.installationsetting.AllowanceForbiddenException;
import com.hopeful117.devlogai.ai.engine.dto.AiTaskConflictResponse;
import com.hopeful117.devlogai.ai.engine.exception.AiTaskResultConflictException;
import com.hopeful117.devlogai.ai.engine.exception.InvalidAiTaskResultException;
import com.hopeful117.devlogai.analysis.workflow.exception.UnsupportedAnalysisTypeException;
import com.hopeful117.devlogai.evidence.resolution.EvidenceResolutionException;
import com.hopeful117.devlogai.evidence.resolution.EvidenceResolutionFailureCode;
import com.hopeful117.devlogai.project.exception.ProjectSlugAlreadyExistsException;
import com.hopeful117.devlogai.projectfreshness.SourceRevisionUnavailableException;
import com.hopeful117.devlogai.source.exception.SourceSelectionException;
import com.hopeful117.devlogai.validation.service.ProposalBatchRefusedException;
import com.hopeful117.devlogai.validation.service.ProposalDecisionForbiddenException;
import com.hopeful117.devlogai.projectadministration.ProjectAdministrationForbiddenException;
import com.hopeful117.devlogai.projectadministration.ProjectAdministrationRefusedException;
import com.hopeful117.devlogai.shared.exception.ConflictException;
import com.hopeful117.devlogai.shared.exception.EntityNotFoundException;
import com.hopeful117.devlogai.shared.exception.InvalidParameterException;
import com.hopeful117.devlogai.authorization.UnauthenticatedPrincipalException;
import com.hopeful117.devlogai.authorization.OidcAuthenticationFailureDiagnostics;
import com.hopeful117.devlogai.aicredentialbinding.service.CredentialAssociationVerificationException;
import com.hopeful117.devlogai.shared.logging.CorrelationIdFilter;
import com.hopeful117.devlogai.shared.response.ApiErrorCode;
import com.hopeful117.devlogai.shared.response.ApiErrorResponse;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import lombok.extern.slf4j.Slf4j;
import org.springframework.context.support.DefaultMessageSourceResolvable;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.web.HttpRequestMethodNotSupportedException;
import org.springframework.web.HttpMediaTypeNotSupportedException;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.web.servlet.NoHandlerFoundException;
import org.springframework.web.servlet.resource.NoResourceFoundException;

import java.time.Instant;

@RestControllerAdvice
@Slf4j
public class GlobalExceptionHandler {
    @ExceptionHandler(UnauthenticatedPrincipalException.class)
    public ResponseEntity<ApiErrorResponse> handleUnauthenticated(
            UnauthenticatedPrincipalException exception,
            HttpServletRequest request,
            HttpServletResponse response) {
        response.setHeader(OidcAuthenticationFailureDiagnostics.HEADER_NAME,
                "PRINCIPAL_RESOLUTION_FAILED");
        log.warn("Application authentication rejected path={} diagnostic=PRINCIPAL_RESOLUTION_FAILED",
                request.getRequestURI());
        return response(HttpStatus.UNAUTHORIZED, ApiErrorCode.UNAUTHENTICATED,
                "Authentication is required.", request);
    }

    @ExceptionHandler(ProposalDecisionForbiddenException.class)
    public ResponseEntity<ApiErrorResponse> handleProposalDecisionForbidden(
            ProposalDecisionForbiddenException exception, HttpServletRequest request) {
        return response(HttpStatus.FORBIDDEN, ApiErrorCode.PROPOSAL_DECISION_FORBIDDEN,
                exception.getMessage(), request);
    }

    @ExceptionHandler(ProposalBatchRefusedException.class)
    public ResponseEntity<ApiErrorResponse> handleProposalBatchRefused(
            ProposalBatchRefusedException exception, HttpServletRequest request) {
        return response(HttpStatus.CONFLICT, ApiErrorCode.PROPOSAL_BATCH_REFUSED,
                exception.getMessage(), request);
    }

    @ExceptionHandler(AllowanceForbiddenException.class)
    public ResponseEntity<ApiErrorResponse> handleAllowanceForbidden(
            AllowanceForbiddenException exception, HttpServletRequest request) {
        return response(HttpStatus.FORBIDDEN, ApiErrorCode.INSTALLATION_SETTING_FORBIDDEN,
                exception.getMessage(), request);
    }

    @ExceptionHandler(ProjectAdministrationForbiddenException.class)
    public ResponseEntity<ApiErrorResponse> handleProjectAdministrationForbidden(
            ProjectAdministrationForbiddenException exception, HttpServletRequest request) {
        return response(HttpStatus.FORBIDDEN, ApiErrorCode.PROJECT_ADMINISTRATION_FORBIDDEN,
                exception.getMessage(), request);
    }

    @ExceptionHandler(ProjectAdministrationRefusedException.class)
    public ResponseEntity<ApiErrorResponse> handleProjectAdministrationRefused(
            ProjectAdministrationRefusedException exception, HttpServletRequest request) {
        return response(HttpStatus.CONFLICT, ApiErrorCode.PROJECT_ADMINISTRATION_REFUSED,
                exception.getMessage(), request);
    }

    @ExceptionHandler(CredentialAssociationVerificationException.class)
    public ResponseEntity<ApiErrorResponse> credentialAssociationVerification(
            CredentialAssociationVerificationException exception, HttpServletRequest request) {
        return response(HttpStatus.UNAUTHORIZED, ApiErrorCode.UNAUTHENTICATED,
                "AI credential association could not be verified.", request);
    }

    @ExceptionHandler(SourceRevisionUnavailableException.class)
    public ResponseEntity<ApiErrorResponse> handleSourceRevisionUnavailable(
            SourceRevisionUnavailableException ex, HttpServletRequest request) {
        log.warn("Source revision resolution failed path={} message={}",
                request.getRequestURI(), ex.getMessage());
        return response(HttpStatus.SERVICE_UNAVAILABLE,
                ApiErrorCode.SOURCE_REVISION_UNAVAILABLE, ex.getMessage(), request);
    }

    @ExceptionHandler(SourceSelectionException.class)
    public ResponseEntity<ApiErrorResponse> handleSourceSelection(
            SourceSelectionException ex, HttpServletRequest request) {
        ApiErrorCode code = ex.reason() == SourceSelectionException.Reason.AMBIGUOUS_SOURCE
                ? ApiErrorCode.AMBIGUOUS_SOURCE
                : ApiErrorCode.SOURCE_UNAVAILABLE;
        HttpStatus status = ex.reason() == SourceSelectionException.Reason.AMBIGUOUS_SOURCE
                ? HttpStatus.CONFLICT
                : HttpStatus.SERVICE_UNAVAILABLE;
        return response(status, code, ex.getMessage(), request);
    }

    @ExceptionHandler(EvidenceResolutionException.class)
    public ResponseEntity<ApiErrorResponse> handleEvidenceResolution(
            EvidenceResolutionException exception,
            HttpServletRequest request
    ) {
        EvidenceResolutionFailureCode code = exception.code();
        HttpStatus status = switch (code) {
            case AMBIGUOUS_SOURCE -> HttpStatus.CONFLICT;
            case SOURCE_UNAVAILABLE, REVISION_UNAVAILABLE -> HttpStatus.SERVICE_UNAVAILABLE;
            case EVIDENCE_NOT_FOUND, EVIDENCE_NO_LONGER_RESOLVABLE, UNKNOWN_REFERENCE ->
                    HttpStatus.NOT_FOUND;
            case UNAUTHORIZED -> HttpStatus.FORBIDDEN;
            case UNSUPPORTED_REFERENCE_TYPE, UNSUPPORTED_EXPANSION ->
                    HttpStatus.UNPROCESSABLE_ENTITY;
        };
        return response(status, ApiErrorCode.EVIDENCE_RESOLUTION_FAILED,
                code + ": " + exception.getMessage(), request);
    }
    @ExceptionHandler(AiTaskResultConflictException.class)
    public ResponseEntity<AiTaskConflictResponse> handleAiTaskResultConflict(
            AiTaskResultConflictException ex,
            HttpServletRequest request
    ) {
        return ResponseEntity.status(HttpStatus.CONFLICT).body(
                new AiTaskConflictResponse(
                        Instant.now(),
                        HttpStatus.CONFLICT.value(),
                        HttpStatus.CONFLICT.getReasonPhrase(),
                        ex.getCode(),
                        ex.getCurrentStatus(),
                        ex.getMessage(),
                        request.getRequestURI(),
                        correlationId(request)
                )
        );
    }

    @ExceptionHandler(UnsupportedAnalysisTypeException.class)
    public ResponseEntity<ApiErrorResponse> handleUnsupportedAnalysisType(
            UnsupportedAnalysisTypeException ex,
            HttpServletRequest request
    ) {
        return response(HttpStatus.UNPROCESSABLE_ENTITY,
                ApiErrorCode.UNSUPPORTED_ANALYSIS_TYPE, ex.getMessage(), request);
    }

    @ExceptionHandler({NoResourceFoundException.class, NoHandlerFoundException.class})
    public ResponseEntity<ApiErrorResponse> handleRouteNotFound(
            Exception ex,
            HttpServletRequest request
    ) {
        return response(HttpStatus.NOT_FOUND, ApiErrorCode.ROUTE_NOT_FOUND,
                "No API route matches this request.", request);
    }

    @ExceptionHandler(ResponseStatusException.class)
    public ResponseEntity<ApiErrorResponse> handleResponseStatus(
            ResponseStatusException ex,
            HttpServletRequest request) {
        HttpStatus status = HttpStatus.resolve(ex.getStatusCode().value());
        if (status == null) {
            status = HttpStatus.INTERNAL_SERVER_ERROR;
        }
        ApiErrorCode code = status == HttpStatus.NOT_FOUND
                ? ApiErrorCode.ROUTE_NOT_FOUND
                : ApiErrorCode.INTERNAL_ERROR;
        String message = status == HttpStatus.NOT_FOUND
                ? "No API route matches this request."
                : "Request could not be completed.";
        return response(status, code, message, request);
    }

    @ExceptionHandler(HttpRequestMethodNotSupportedException.class)
    public ResponseEntity<ApiErrorResponse> handleMethodNotSupported(
            HttpRequestMethodNotSupportedException ex,
            HttpServletRequest request
    ) {
        ApiErrorResponse body = body(HttpStatus.METHOD_NOT_ALLOWED,
                ApiErrorCode.METHOD_NOT_ALLOWED,
                "HTTP method '%s' is not supported for this route."
                        .formatted(ex.getMethod()), request);
        return ResponseEntity.status(HttpStatus.METHOD_NOT_ALLOWED)
                .headers(ex.getHeaders())
                .body(body);
    }

    @ExceptionHandler(HttpMediaTypeNotSupportedException.class)
    public ResponseEntity<ApiErrorResponse> handleMediaTypeNotSupported(
            HttpMediaTypeNotSupportedException ex,
            HttpServletRequest request
    ) {
        ApiErrorResponse body = body(HttpStatus.UNSUPPORTED_MEDIA_TYPE,
                ApiErrorCode.UNSUPPORTED_MEDIA_TYPE,
                "The request content type is not supported for this route.", request);
        return ResponseEntity.status(HttpStatus.UNSUPPORTED_MEDIA_TYPE)
                .headers(ex.getHeaders())
                .body(body);
    }

    @ExceptionHandler(MethodArgumentTypeMismatchException.class)
    public ResponseEntity<ApiErrorResponse> handleTypeMismatch(
            MethodArgumentTypeMismatchException ex,
            HttpServletRequest request
    ) {
        String message = "Invalid value for parameter '" + ex.getName() + "'.";
        return response(HttpStatus.BAD_REQUEST, ApiErrorCode.INVALID_PARAMETER,
                message, request);
    }

    @ExceptionHandler(InvalidParameterException.class)
    public ResponseEntity<ApiErrorResponse> handleInvalidParameter(
            InvalidParameterException exception,
            HttpServletRequest request) {
        return response(HttpStatus.BAD_REQUEST, ApiErrorCode.INVALID_PARAMETER,
                exception.getMessage(), request);
    }

    @ExceptionHandler(HttpMessageNotReadableException.class)
    public ResponseEntity<ApiErrorResponse> handleUnreadableMessage(
            HttpMessageNotReadableException ex,
            HttpServletRequest request
    ) {
        return response(HttpStatus.BAD_REQUEST, ApiErrorCode.MALFORMED_REQUEST,
                "Malformed or invalid JSON request.", request);
    }

    @ExceptionHandler(InvalidAiTaskResultException.class)
    public ResponseEntity<ApiErrorResponse> handleInvalidAiTaskResult(
            InvalidAiTaskResultException ex,
            HttpServletRequest request
    ) {
        return response(HttpStatus.BAD_REQUEST, ApiErrorCode.INVALID_AI_TASK_RESULT,
                ex.getMessage(), request);
    }

    @ExceptionHandler(EntityNotFoundException.class)
    public ResponseEntity<ApiErrorResponse> handleEntityNotFound(
            EntityNotFoundException ex,
            HttpServletRequest request) {

        return response(HttpStatus.NOT_FOUND, ApiErrorCode.ENTITY_NOT_FOUND,
                ex.getMessage(), request);
    }

    @ExceptionHandler(ProjectSlugAlreadyExistsException.class)
    public ResponseEntity<ApiErrorResponse> handleProjectSlugAlreadyExists(
            ProjectSlugAlreadyExistsException ex,
            HttpServletRequest request
    ) {
        return response(HttpStatus.CONFLICT,
                ApiErrorCode.PROJECT_SLUG_ALREADY_EXISTS, ex.getMessage(), request);
    }

    @ExceptionHandler(ConflictException.class)
    public ResponseEntity<ApiErrorResponse> handleConflict(
            ConflictException ex,
            HttpServletRequest request) {

        return response(HttpStatus.CONFLICT, ApiErrorCode.RESOURCE_CONFLICT,
                ex.getMessage(), request);
    }
    @ExceptionHandler(MethodArgumentNotValidException.class)
    public ResponseEntity<ApiErrorResponse> handleValidation(
            MethodArgumentNotValidException ex,
            HttpServletRequest request) {
        var violations = ex.getBindingResult().getFieldErrors().stream()
                .map(error -> error.getField() + ":" + error.getDefaultMessage())
                .toList();
        log.warn("Request validation failed method={} path={} violations={}",
                request.getMethod(), request.getRequestURI(), violations);

        String message = ex.getBindingResult()
                .getFieldErrors()
                .stream()
                .findFirst()
                .map(DefaultMessageSourceResolvable::getDefaultMessage)
                .orElse("Validation failed");

        return response(HttpStatus.BAD_REQUEST, ApiErrorCode.VALIDATION_FAILED,
                message, request);
    }
    @ExceptionHandler(Exception.class)
    public ResponseEntity<ApiErrorResponse> handleUnexpected(
            Exception ex,
            HttpServletRequest request) {

        log.error(
                "Unhandled exception method={} path={} exceptionType={}",
                request.getMethod(),
                request.getRequestURI(),
                ex.getClass().getName(),
                ex
        );

        return response(HttpStatus.INTERNAL_SERVER_ERROR, ApiErrorCode.INTERNAL_ERROR,
                "An unexpected error occurred.", request);
    }

    private ResponseEntity<ApiErrorResponse> response(
            HttpStatus status,
            ApiErrorCode code,
            String message,
            HttpServletRequest request
    ) {
        return ResponseEntity.status(status).body(body(status, code, message, request));
    }

    private ApiErrorResponse body(
            HttpStatus status,
            ApiErrorCode code,
            String message,
            HttpServletRequest request
    ) {
        return new ApiErrorResponse(
                Instant.now(),
                status.value(),
                status.getReasonPhrase(),
                code,
                message,
                request.getRequestURI(),
                correlationId(request)
        );
    }

    private String correlationId(HttpServletRequest request) {
        Object value = request.getAttribute(CorrelationIdFilter.REQUEST_ATTRIBUTE);
        return value instanceof String correlationId ? correlationId : null;
    }
}
