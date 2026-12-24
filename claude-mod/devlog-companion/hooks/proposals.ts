// Read-only projection of DevLog proposals (ADR-094, step 1). Proposal text is untrusted AI output:
// it is bounded, stripped of control characters and only ever drawn as plain text.

export type ProposalField = { label: string; value: string }
export type Proposal = {
  id: string
  analysisId: string
  type: string
  title: string
  createdOn: string
  confidence: number | null
  fields: ProposalField[]
  references: string[]
  supportCount: number
}
export type EvidenceEntry = { kind: string; content: string; provenance: string }
export type EvidenceState = { proposalId: string; loading: boolean; error: string | null; entries: EvidenceEntry[] }
export type ProposalsState = {
  request: number
  project: string
  loading: boolean
  loaded: boolean
  error: string | null
  items: Proposal[]
  selected: string | null
  evidence: EvidenceState | null
}

export const EMPTY_PROPOSALS: ProposalsState = {
  request: 0, project: '', loading: false, loaded: false, error: null, items: [], selected: null, evidence: null,
}

/** Core refuses a larger review page (devlog.proposal-review.max-page-size). */
export const REVIEW_PAGE_SIZE = 20

const MAX_TITLE = 200
const MAX_TEXT  = 2000
const FIELD_LABEL: Record<string, string> = { insightType: 'Nature', summary: 'Résumé', rationale: 'Justification' }
const FIELD_ORDER = ['insightType', 'summary', 'rationale']

type Json = Record<string, unknown>
const isObject = (v: unknown): v is Json => typeof v === 'object' && v !== null && !Array.isArray(v)

/** Drops control, bidirectional-override and zero-width characters, then bounds the length. */
export function clean(value: unknown, max: number = MAX_TEXT): string {
  const raw  = typeof value === 'string' ? value : value == null ? '' : JSON.stringify(value)
  const text = raw.replace(/[\s\u2028\u2029]+/g, ' ')
    .replace(/[\u0000-\u001f\u007f-\u009f\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]/g, '').trim()
  const points = Array.from(text)
  return points.length > max ? `${points.slice(0, max).join('')}…` : text
}

/** Reads the JSON text of an MCP result; throws with a readable message on an error result. */
export function parseResult(result: { isError?: boolean; content?: readonly unknown[] }): unknown {
  const text = (result.content ?? [])
    .map(block => isObject(block) && typeof block.text === 'string' ? block.text : '').join('')
  if (result.isError) throw new Error(clean(text, 300) || 'erreur sans détail')
  try { return JSON.parse(text) } catch { throw new Error('réponse illisible') }
}

function toProposal(value: unknown): Proposal {
  if (!isObject(value) || typeof value.id !== 'string' || typeof value.analysisId !== 'string') {
    throw new Error('réponse inattendue')
  }
  const payload = isObject(value.payload) ? value.payload : {}
  const keys = [
    ...FIELD_ORDER.filter(key => key in payload),
    ...Object.keys(payload).filter(key => key !== 'title' && !FIELD_ORDER.includes(key)),
  ]
  const count = (list: unknown): number => Array.isArray(list) ? list.length : 0
  return {
    id: value.id,
    analysisId: value.analysisId,
    type: clean(value.type, 40),
    title: clean(payload.title, MAX_TITLE) || '(sans titre)',
    createdOn: clean(value.createdAt, 40).slice(0, 10),
    confidence: typeof value.confidence === 'number' ? value.confidence : null,
    fields: keys.map(key => ({ label: FIELD_LABEL[key] ?? clean(key, 40), value: clean(payload[key]) }))
      .filter(field => field.value !== ''),
    references: Array.isArray(value.evidenceReferences) ? value.evidenceReferences.map(ref => clean(ref, 300)) : [],
    supportCount: count(value.supportingFactIds) + count(value.supportingObservationIds),
  }
}

/** Pending proposals, most recent first. An unexpected shape is an error, never an empty list. */
export function toProposals(value: unknown): Proposal[] {
  if (!Array.isArray(value)) throw new Error('réponse inattendue')
  return value.filter(item => !isObject(item) || item.status === 'PROPOSED').map(toProposal)
    .sort((a, b) => b.createdOn.localeCompare(a.createdOn))
}

/** Evidence of one proposal in a review page, or null when the page does not hold it. */
export function findEvidence(page: unknown, proposalId: string): EvidenceEntry[] | null {
  if (!isObject(page) || !Array.isArray(page.items)) throw new Error('réponse inattendue')
  const item = page.items.find(candidate => isObject(candidate) && candidate.id === proposalId)
  if (!isObject(item)) return null
  const entries = (list: unknown, kind: string): EvidenceEntry[] => (Array.isArray(list) ? list : [])
    .filter(isObject).map(entry => ({
      kind: entry.status === 'AVAILABLE' ? `${kind} · ${clean(entry.type, 60)}` : kind,
      content: entry.status === 'AVAILABLE' ? clean(entry.content) : 'Preuve introuvable dans DevLog.',
      provenance: clean(entry.provenance, 300),
    }))
  return [...entries(item.facts, 'Fait'), ...entries(item.observations, 'Observation')]
}

export const hasNextPage = (page: unknown): boolean =>
  isObject(page) && isObject(page.page) && page.page.hasNext === true
