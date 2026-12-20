export const meta = {
  name: 'sketchnote-explainer',
  description: 'Design, animate and grade every beat of a sketchnote explainer (16:9 + 9:16); full quality by default, lean only when requested',
  whenToUse: 'After the beat plan (assets/motion/beat-plan.json) is approved by the creator and the narration master + timeline exist. Args: {vid: "<abs path to VID project>", beats: ["b01", ...], wave: 3, tier: "lean" | "full", pagesDir: "assets/motion/v2", reuse: ["b04"], safety: "<optional extra rule for every agent>"}. State the expected agent count to the creator before running; pause before any paid provider calls.',
  phases: [
    { title: 'Design', detail: 'lean: one designer per new beat (one styleframe per aspect); reused beats skip it. full: three styleframes per page, three graders, one redesign' },
    { title: 'Animate', detail: 'lean: one animator per beat. full: one animator per page. Each page must pass check_page.py' },
    { title: 'Grade', detail: 'lean: one combined reviewer per wave, one re-animate, then creator review. full: three reviewers per page, up to two re-animates' },
  ],
}

// Workflow scripts have no filesystem API. Role-file paths go into agent prompts, and agents run from the
// project root, so a root-relative path works. args.roles overrides; CLAUDE_PROJECT_DIR is used when exposed.
const PROJECT_DIR = typeof process !== 'undefined' && process.env && process.env.CLAUDE_PROJECT_DIR
const ROLES = args.roles || (PROJECT_DIR ? `${PROJECT_DIR}/studio-plugin/workflows/sketchnote-roles` : 'studio-plugin/workflows/sketchnote-roles')
const CHECK_PAGE = `${PROJECT_DIR ? `${PROJECT_DIR}/` : ''}tools/motion/explainer/check_page.py`
const VID = args.vid
const BEATS = args.beats
const TIER = args.tier === 'lean' ? 'lean' : 'full'
// Where each beat's pages live inside the project; the OpenAI-HF run used assets/motion/v2.
const PAGES = (args.pagesDir || 'assets/motion/pages').replace(/\/$/, '')
// Beats that reuse a banked page pattern (graphics_bank.py reuse) skip design in the lean tier.
const REUSE = new Set(args.reuse || [])
// Extra rule for every agent, e.g. the OpenAI-HF security story's "narrative level only" line. None by default.
const SAFETY = ['Pause for creator approval before any paid image, music, video or model call.', args.safety].filter(Boolean).join(' ')
const pageDirs = (beat) => `${VID}/${PAGES}/${beat}-16x9 and ${VID}/${PAGES}/${beat}-9x16`

let agentRuns = 0
const run = (prompt, opts) => { agentRuns++; return agent(prompt, opts) }

const REVIEWERS = [
  { key: 'story', file: 'story-brand-reviewer.md', min: 21 },
  { key: 'craft', file: 'craft-legibility-reviewer.md', min: 20 },
  { key: 'integrity', file: 'integrity-safety-reviewer.md', min: 21 },
]
const REVIEW = {
  type: 'object',
  properties: {
    scores: { type: 'object', additionalProperties: { type: 'number' } },
    total: { type: 'number' },
    tickets: { type: 'array', items: { type: 'string' } },
    veto: { type: 'boolean' },
  },
  required: ['total', 'tickets', 'veto'],
}
const SECTION_REVIEW = {
  type: 'object',
  properties: {
    beats: {
      type: 'array',
      items: {
        type: 'object',
        properties: { beat: { type: 'string' }, pass: { type: 'boolean' }, tickets: { type: 'array', items: { type: 'string' } } },
        required: ['beat', 'pass', 'tickets'],
      },
    },
  },
  required: ['beats'],
}
const DONE = {
  type: 'object',
  properties: {
    pages: { type: 'array', items: { type: 'string' } },
    stills: { type: 'array', items: { type: 'string' } },
    gate_ok: { type: 'boolean' },
    notes: { type: 'string' },
  },
  required: ['pages', 'gate_ok', 'notes'],
}

async function review(page, what, phaseName, extra) {
  const rs = await parallel(REVIEWERS.map((r) => () =>
    run(`Follow the role file ${ROLES}/${r.file}. Project: ${VID}. Review page ${page.id} for beat ${page.beat} (${what}). Page: ${page.dir} (read brief.md, look at the PNGs in stills/ and renders/, read index.html). ${extra || ''} ${SAFETY}`,
      { label: `${r.key}:${page.id}`, phase: phaseName, schema: REVIEW })))
  const tickets = []
  let pass = true
  rs.forEach((r, i) => {
    if (!r) { pass = false; tickets.push(`${REVIEWERS[i].key} reviewer returned nothing`); return }
    // reviewers sometimes mis-add; trust the per-dimension scores (first five numeric dimensions) over their total
    const dims = Object.entries(r.scores || {}).filter(([k, v]) => typeof v === 'number' && !k.startsWith('_')).map(([, v]) => v)
    const total = dims.length >= 4 ? dims.slice(0, 5).reduce((a, b) => a + b, 0) * (5 / Math.min(5, dims.length)) : r.total
    if (r.veto || total < REVIEWERS[i].min) pass = false
    r.tickets.forEach((t) => tickets.push(`[${REVIEWERS[i].key}] ${t}`))
  })
  return { pass, tickets, totals: rs.map((r) => (r ? r.total : null)) }
}

const design = (beat, note) => run(`Follow the role file ${ROLES}/beat-designer.md. Project: ${VID}. Design beat ${beat} from assets/motion/beat-plan.json. Pages go in ${pageDirs(beat)}. ${note || ''} ${SAFETY}`,
  { label: `design:${beat}`, phase: 'Design', schema: DONE })
const animate = (beat, tickets, label) => run(`Follow the role file ${ROLES}/beat-animator.md. Project: ${VID}. Animate beat ${beat} in both pages (${pageDirs(beat)}). Run python3 ${CHECK_PAGE} on both pages until it exits 0. Tickets to fix or respect:\n- ${(tickets || []).join('\n- ') || 'none'}\n${SAFETY}`,
  { label: label || `animate:${beat}`, phase: 'Animate', schema: DONE })

// Renders are heavy (headless Chrome + ffmpeg): run beats in waves so the laptop never hangs.
const WAVE = args.wave || 3
const results = []
log(`tier ${TIER}: ${BEATS.length} beats in waves of ${WAVE}; ${REUSE.size} reused; pages in ${PAGES}`)

for (let w = 0; w < BEATS.length; w += WAVE) {
  const wave = BEATS.slice(w, w + WAVE)
  log(`wave ${w / WAVE + 1}: ${wave.join(', ')}`)
  if (TIER === 'lean') {
    // lean: design only new beats (one styleframe per aspect), one animator per beat gated by check_page.py,
    // one combined reviewer for the wave on contact sheets, one re-animate for a failing beat, then creator decides.
    await parallel(wave.map((beat) => async () => {
      if (!REUSE.has(beat)) await design(beat, 'Lean tier: one styleframe per aspect.')
      return animate(beat, REUSE.has(beat) ? ['reuse the banked page pattern named in the beat plan; adapt it, do not redesign'] : [])
    }))
    const g = await run(`Act as one combined reviewer using the role files ${ROLES}/story-brand-reviewer.md, ${ROLES}/craft-legibility-reviewer.md and ${ROLES}/integrity-safety-reviewer.md together. Project: ${VID}. Review these beats as one section: ${wave.join(', ')}. For each, look at the start, middle and end stills of ${PAGES}/<beat>-16x9 and -9x16 and run python3 ${CHECK_PAGE} on both pages (any FAIL is a hard fail). Return pass and tickets per beat. ${SAFETY}`,
      { label: `review:${wave.join('+')}`, phase: 'Grade', schema: SECTION_REVIEW })
    const verdicts = new Map(((g && g.beats) || []).map((b) => [b.beat, b]))
    for (const beat of wave) {
      const v = verdicts.get(beat) || { pass: false, tickets: ['the section reviewer returned nothing for this beat'] }
      if (!v.pass) {
        await animate(beat, v.tickets, `reanimate:${beat}`)
        results.push({ beat, pass: false, cycles: 1, open_tickets: v.tickets, note: 're-animated once; creator decides' })
      } else {
        results.push({ beat, pass: true, cycles: 0, open_tickets: [] })
      }
    }
    continue
  }
  const waveResults = await parallel(wave.map((beat) => async () => {
    const pages = await parallel(['16x9', '9x16'].map((aspect) => async () => {
      const id = `${beat}-${aspect}`
      const page = { id, beat, dir: `${VID}/${PAGES}/${id}` }
      const designPage = (note) => run(`Follow the role file ${ROLES}/beat-designer.md. Project: ${VID}. Design page ${id} for beat ${beat} from assets/motion/beat-plan.json. Produce three distinct styleframes for this aspect in ${page.dir}. ${note} ${SAFETY}`,
        { label: `design:${id}`, phase: 'Design', schema: DONE })
      const animatePage = (tickets, cycle) => run(`Follow the role file ${ROLES}/beat-animator.md. Project: ${VID}. Animate page ${id} only. Run python3 ${CHECK_PAGE} "${page.dir}" and return gate_ok true only if it exits 0. Tickets to fix or respect:
- ${tickets.join('\n- ') || 'none'}
${SAFETY}`,
        { label: cycle ? `reanimate${cycle}:${id}` : `animate:${id}`, phase: 'Animate', schema: DONE })

      await designPage('')
      let style = await review(page, 'three styleframes', 'Design')
      if (!style.pass) {
        await designPage(`Redesign this page, fixing these tickets:
- ${style.tickets.join('\n- ')}`)
        style = await review(page, 'three styleframes, second round', 'Design')
      }

      let tickets = style.tickets
      for (let cycle = 0; cycle <= 2; cycle++) {
        const animation = await animatePage(tickets, cycle)
        const grade = await review(page, `rendered animation, cycle ${cycle}`, 'Grade',
          `Look at start, middle and end stills and renders/*.mp4. Also run python3 ${CHECK_PAGE} "${page.dir}" and treat any FAIL as a veto.`)
        tickets = [...grade.tickets]
        if (!animation?.gate_ok) tickets.push('Animation did not pass the mechanical check.')
        if (!style.pass) tickets.push(...style.tickets)
        const pass = !!animation?.gate_ok && grade.pass && style.pass
        if (pass || cycle === 2) {
          return { page: id, pass, cycles: cycle, totals: grade.totals, open_tickets: pass ? [] : tickets }
        }
      }
    }))
    const completedPages = pages.filter(Boolean)
    const missing = 2 - completedPages.length
    const openTickets = completedPages.flatMap((p) => p.open_tickets.map((ticket) => `[${p.page}] ${ticket}`))
    if (missing) openTickets.push(`${missing} page result(s) missing.`)
    return {
      beat, pass: !missing && completedPages.every((p) => p.pass),
      cycles: Math.max(0, ...completedPages.map((p) => p.cycles)),
      open_tickets: openTickets, pages: completedPages,
    }
  }))
  results.push(...waveResults.filter(Boolean))
}

const flagged = results.filter((r) => !r.pass)
log(`${results.length - flagged.length}/${BEATS.length} beats passed; ${flagged.length} for creator review; ${agentRuns} agent runs (${TIER} tier)`)
return { tier: TIER, agent_runs: agentRuns, results, flagged: flagged.map((f) => f.beat), dropped: BEATS.length - results.length }
