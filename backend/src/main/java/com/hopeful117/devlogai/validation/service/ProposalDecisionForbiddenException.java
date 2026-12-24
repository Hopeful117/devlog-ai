package com.hopeful117.devlogai.validation.service;

/** The caller is authenticated but may not decide on this proposal (ADR-094 D4). */
public class ProposalDecisionForbiddenException extends RuntimeException {
    public ProposalDecisionForbiddenException() {
        this("Only the project owner, signed in to the DevLog web interface, can decide on this proposal.");
    }

    private ProposalDecisionForbiddenException(String message) {
        super(message);
    }

    static ProposalDecisionForbiddenException clientConfirmation() {
        return new ProposalDecisionForbiddenException(
                "Decisions confirmed in the MCP client are not enabled for this project. "
                        + "The project owner can decide in the DevLog web interface.");
    }
}
