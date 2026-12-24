package com.hopeful117.devlogai.validation.dto.response;

import com.hopeful117.devlogai.proposal.entity.ProposalType;

import java.util.List;
import java.util.UUID;

/** What the MCP server must show before it asks for a confirmation. Titles are untrusted AI output. */
public record ClientDecisionPreviewResponse(String projectName, String projectSlug, List<Item> proposals) {
    public record Item(UUID proposalId, ProposalType type, String title, String contentDigest) {
    }
}
