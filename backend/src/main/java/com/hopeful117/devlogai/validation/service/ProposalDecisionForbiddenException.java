package com.hopeful117.devlogai.validation.service;

/** The caller is authenticated but may not decide on this proposal (ADR-094 D4). */
public class ProposalDecisionForbiddenException extends RuntimeException {
    public ProposalDecisionForbiddenException() {
        super("Only the project owner, signed in to the DevLog web interface, can decide on this proposal.");
    }
}
