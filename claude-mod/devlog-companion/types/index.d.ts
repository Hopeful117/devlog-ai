declare module 'claude-code' {
  interface PluginState {
    'devlog-companion': {
      ops: Array<{
        id: string
        tool: string
        startedAt: number
        duration: number | null
        status: 'running' | 'done' | 'failed'
        projectId?: string
        projectSlug?: string
        aiTaskId?: string
        intent?: string
      }>
      trace: {
        opId: string
        section: 'overview' | 'sources' | 'context' | 'diagnostics'
        data: Record<string, unknown> | null
        loading: boolean
        error: string | null
      } | null
      view: 'now' | 'context' | 'proposals' | 'history'
      disconnected: boolean
      proposals: {
        request: number
        project: string
        loading: boolean
        loaded: boolean
        error: string | null
        items: Array<{
          id: string
          analysisId: string
          type: string
          title: string
          createdOn: string
          confidence: number | null
          fields: Array<{ label: string; value: string }>
          references: string[]
          supportCount: number
        }>
        selected: string | null
        evidence: {
          proposalId: string
          loading: boolean
          error: string | null
          entries: Array<{ kind: string; content: string; provenance: string }>
        } | null
      }
    }
  }
}
