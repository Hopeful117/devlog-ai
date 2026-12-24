package com.hopeful117.devlogai.validation.service;

import java.util.UUID;

/** One proposal prevents the whole batch; nothing was recorded (ADR-094 D5). */
public class ProposalBatchRefusedException extends RuntimeException {
    public ProposalBatchRefusedException(UUID proposalId, String reason) {
        super("No decision was recorded. Proposal %s: %s".formatted(proposalId, reason));
    }
}
