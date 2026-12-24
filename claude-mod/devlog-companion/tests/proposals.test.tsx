import { expect, test } from 'claude-code/testing'
import type { TestBody } from 'claude-code/testing'

const PANE = {
  plugin: 'devlog-companion', component: 'Pane', requestId: 'devlog-companion',
  props: { title: 'DevLog Companion', isFocused: false, bodyColumns: 60, placement: 'dock', scroll: { offset: 0, bodyRows: 40 }, view: {} },
} as const
const SURFACES = ['terminal', 'desktop', 'vscode', 'mobile'] as const

const proposal = (id: string, over: Record<string, unknown> = {}) => ({
  id, analysisId: `analysis-${id}`, type: 'INSIGHT', status: 'PROPOSED', confidence: 0.98,
  payload: { title: `Titre ${id}`, summary: `Résumé ${id}`, rationale: `Raison ${id}`, extra: 'Valeur extra' },
  supportingFactIds: ['f1'], supportingObservationIds: [], evidenceReferences: ['backend/pom.xml'],
  createdAt: '2026-12-24T19:20:10Z', ...over,
})
const reply = (value: unknown, isError = false) =>
  ({ value: { isError, content: [{ type: 'text' as const, text: typeof value === 'string' ? value : JSON.stringify(value) }] } })

type Call = { server: string; tool: string; args: Record<string, unknown> }
type Kit = Parameters<TestBody>

/** Stands for the engine and for DevLog; records every MCP call. */
async function start([$, on]: Kit, answer: (call: Call) => unknown): Promise<Call[]> {
  const calls: Call[] = []
  on('command.register', () => ({ value: { command: 'devlog-companion' } }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('clock.now', () => ({ value: 1 }))
  on('tool.call', () => ({ result: {} }))
  on('mcp.call', async (_, e) => {
    const call = { server: e.server, tool: e.tool, args: { ...e.args } }
    calls.push(call)
    return await answer(call) as never
  })
  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })
  return calls
}

for (const surface of SURFACES) {
  test(`lists, opens and leaves a proposal on ${surface}`, async (...kit) => {
    const [$] = kit
    const calls = await start(kit, call => call.tool === 'list_pending_proposals'
      ? reply([proposal('old', { createdAt: '2026-11-25T10:00:00Z' }), proposal('new'), proposal('done', { status: 'REJECTED' })])
      : reply({ page: { hasNext: false }, items: [{ id: 'new', facts: [
          { status: 'AVAILABLE', type: 'FRAMEWORK', content: 'Spring détecté', provenance: 'pom.xml' }], observations: [] }] }))
    const ui = await $.ui.mount({ ...PANE, surface })
    expect(calls.length).toBe(0)

    await ui.press({ key: 'proposals' })
    expect((await ui.find({ type: 'Text', text: /en attente/ }))?.text).toBe('2 en attente')
    expect(await ui.find({ type: 'Text', text: /Titre done/ })).toBeUndefined()

    await ui.press({ key: 'proposal-new' })
    for (const text of [/Résumé new/, /Raison new/, /Valeur extra/, /backend\/pom.xml/, /Spring détecté/, /non validé/, /98 %/]) {
      expect(await ui.find({ type: 'Text', text })).toBeDefined()
    }
    await ui.press({ key: 'proposals-back' })
    expect(await ui.find({ type: 'Text', text: /Titre old/ })).toBeDefined()

    expect(calls).toEqual([
      { server: 'devlog', tool: 'list_pending_proposals', args: { projectSlug: 'devlog-ai' } },
      { server: 'devlog', tool: 'get_proposal_review', args: { projectSlug: 'devlog-ai', analysisId: 'analysis-new', page: 0, size: 20 } },
    ])
    await ui.unmount()
  })
}

test('evidence is searched on later review pages', async (...kit) => {
  const [$] = kit
  const calls = await start(kit, call => call.tool === 'list_pending_proposals' ? reply([proposal('a')])
    : call.args.page === 0 ? reply({ page: { hasNext: true }, items: [{ id: 'other' }] })
    : reply({ page: { hasNext: false }, items: [{ id: 'a', facts: [{ status: 'MISSING' }], observations: [] }] }))
  const ui = await $.ui.mount({ ...PANE, surface: 'desktop' })
  await ui.press({ key: 'proposals' })
  await ui.press({ key: 'proposal-a' })
  expect(await ui.find({ type: 'Text', text: /introuvable/ })).toBeDefined()
  expect(calls.length).toBe(3)
  await ui.unmount()
})

for (const [name, answer, message] of [
  ['an MCP error', () => reply('UNAUTHENTICATED', true), /UNAUTHENTICATED/],
  ['an unreadable reply', () => reply('<html>'), /réponse illisible/],
  ['an unexpected shape', () => reply({ error: 'x' }), /réponse inattendue/],
] as const) {
  test(`${name} is shown, never as an empty list`, async (...kit) => {
    const [$] = kit
    await start(kit, answer)
    const ui = await $.ui.mount({ ...PANE, surface: 'desktop' })
    await ui.press({ key: 'proposals' })
    expect(await ui.find({ type: 'Text', text: message })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /Aucune proposition/ })).toBeUndefined()
    await ui.unmount()
  })
}

test('an empty list says so', async (...kit) => {
  const [$] = kit
  await start(kit, () => reply([]))
  const ui = await $.ui.mount({ ...PANE, surface: 'desktop' })
  await ui.press({ key: 'proposals' })
  expect(await ui.find({ type: 'Text', text: /Aucune proposition/ })).toBeDefined()
  await ui.unmount()
})

test('proposal text loses control characters and is bounded', async (...kit) => {
  const [$] = kit
  await start(kit, () => reply([proposal('a', { payload: { title: `A\u001b[31m\u202eB${'x'.repeat(400)}` }, supportingFactIds: [] })]))
  const ui = await $.ui.mount({ ...PANE, surface: 'desktop' })
  await ui.press({ key: 'proposals' })
  const title = (await ui.find({ type: 'Text', text: /31mBx/ }))?.text ?? ''
  expect(title.startsWith('A[31mBx')).toBe(true)
  expect(Array.from(title).length).toBe(201)
  await ui.unmount()
})

test('the project follows the last successful DevLog call', async (...kit) => {
  const [$] = kit
  const calls = await start(kit, () => reply([]))
  await $.tool.call({ tool: 'mcp__devlog__get_project_baseline_status', projectSlug: 'autre-projet' } as never)
  const ui = await $.ui.mount({ ...PANE, surface: 'desktop' })
  await ui.press({ key: 'proposals' })
  expect(calls[0]?.args).toEqual({ projectSlug: 'autre-projet' })
  await ui.unmount()
})

test('a failed refresh stays visible on an open proposal', async (...kit) => {
  const [$] = kit
  let isDown = false
  await start(kit, () => isDown ? reply('BACKEND_UNAVAILABLE', true) : reply([proposal('a', { supportingFactIds: [] })]))
  const ui = await $.ui.mount({ ...PANE, surface: 'desktop' })
  await ui.press({ key: 'proposals' })
  await ui.press({ key: 'proposal-a' })
  isDown = true
  await ui.press({ key: 'proposals' })
  expect(await ui.find({ type: 'Text', text: /BACKEND_UNAVAILABLE/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /Titre a/ })).toBeDefined()
  await ui.unmount()
})
