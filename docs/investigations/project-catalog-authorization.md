# Investigation: Project Catalog Authorization

**Open question, separate from Story 0293.** Which project metadata, if any,
may Core disclose to an authenticated human without project membership?

## Evidence

In the isolated Story 0293 review using `v0.4.0-rc.2`, an authenticated
synthetic human saw both project summaries in the general catalog, despite
holding membership in only one. The membership-gated MCP activity read
returned `200` for the member project and `404` for the other.

`ProjectController.getAll()` calls `ProjectServiceImpl.getAll()`, which reads
all projects. It does not consult the Core project authorization service.
`McpToolEventController.byProject()` resolves the principal and checks project
authorization before reading data. [ADR-070](../decisions/ADR-070.md)
defines membership and non-disclosure for scoped access, initially snapshot
reads; it does not explicitly define general catalog visibility.

## Decision needed

Determine the intended audience and fields for catalog and project detail
responses, and whether nonmembers should receive a discovery view or no
project metadata. Check the existing client and administration contracts
before choosing a policy. The observation establishes the current behavior,
not whether it was intended. No catalog behavior was changed in Story 0293.
