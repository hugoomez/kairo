# Kairo

**Citation-grounded research automation for Claude Code.**

Kairo is a Claude Code plugin for running a small research programme with the
discipline of a preregistered study: every hypothesis cites specific papers,
every experiment is frozen before its code runs, and no claim is promoted to
"supported" without an independent replication. It turns a folder of Markdown
notes (papers, hypotheses, experiments, product decisions) into a linked,
auditable research vault — and it runs entirely on a Claude subscription, with
no API keys.

Kairo pairs naturally with [Obsidian](https://obsidian.md/) — the vault is
plain Markdown with YAML frontmatter — but nothing here depends on it.

---

## Quickstart (15 minutes)

1. **Prerequisites:** Claude Code on a Pro / Max / Team plan, `git`, Python 3.11+
   (as `python`: the skills' commands call it so — where only `python3` exists, add
   the alias, e.g. `python-is-python3`) and Node 20+ on your PATH. Strongly recommended: poppler's
   `pdftotext` (`choco install poppler`, `brew install poppler`, `apt install
   poppler-utils`) — without it a paper whose only open text is a PDF is
   ingested abstract-only (ingestion says so).
2. **Install the plugin** in Claude Code:
   ```
   /plugin marketplace add hugoomez/kairo
   /plugin install kairo@kairo
   ```
   Restart Claude Code. `/plugin` should list `kairo` with its current version.
3. **Create your vault:** an empty folder with `Papers/` and `Projects/`, as a git
   repository (`git init`). Kairo's hooks recognise any folder holding both. Keep
   the vault local: it is never pushed.
4. **Open Claude Code in the vault** (`cd <vault> && claude`) and ask for your first
   project, e.g. *"crea un proyecto sobre …"*. `kairo:create-project` searches the
   literature, asks which papers to ingest, maps the state of the art and seeds
   hypotheses. The first run takes a while (tens of minutes).
5. **Every day:** capture ideas with `/kairo:idea`, ask for hypotheses, review them,
   and preregister before running anything. See "What's in the plugin" below for
   each skill.

Optional companions (none are required): Smart Connections for semantic search,
Zotero for references, and Semantic Scholar / OpenAlex keys for heavier
literature work. Each has a section at the end of this README.

**Hooks come with the plugin.** They are declared in `hooks/hooks.json` and routed
by `scripts/hooks/kairo_hook.py`, started by `kairo_hook.sh` (`python`, else
`python3`; with neither it says so on every call and refuses reads inside a
vault rather than let the guards lapse):
- `send_guard` keeps `send: never` notes and model-written reading notes from
  ever being read;
- `_digest.md` and `_ledger.md` are rebuilt when a hypothesis or claim changes;
- the Smart Connections index is refreshed when a paper note changes;
- the Bitácora logs every commit;
- a session that wrote research notes or did literature work on a project keeps
  its transcript (and its subagents' transcripts), secrets redacted first, once,
  in the first project it touched (`KAIRO_CAPTURE_TRANSCRIPTS=off` turns this
  off — see "What leaves your machine").

They activate in any session whose folder (or `vault/` subfolder, or
`$KAIRO_VAULT`) is a Kairo vault, and do nothing anywhere else. Inside a vault
the guards fail closed: when one cannot decide (an error, unreadable input, an
unreadable note) the call is refused with a one-line reason, never let through.
Each firing is recorded in `~/.kairo/hook-events.jsonl`; a derived view that
runs out of its time budget is logged and shown, never silently dropped.

### Only the literature: the core path

More than half of Kairo serves a research *programme* (hypotheses,
preregistration, experiments, replication, manuscripts). If what you need is
to find, read and follow papers, these are the only parts you use — the rest
never runs unless you ask for it:

| You want | Ask for / run |
|---|---|
| A screened library on a question in minutes: abstract-only cards + BibTeX | *"crea un proyecto ligero sobre …"* (`create-project`, template `ligero`) |
| A screened, ingested, traceable library on a question — no synthesis | *"crea un proyecto corpus sobre …"* (`create-project`, template `corpus`) |
| The same plus a cited state-of-the-art map | template `revision` |
| Your existing Zotero / BibTeX library in the vault (with your own PDFs) | `scripts/papers/import_library.py --bib refs.bib [--pdf-dir …] [--title-lookup]` |
| One paper: versions, published version, who cites it, BibTeX | `scripts/papers/paper_card.py --arxiv … \| --doi … \| --title "…"` |
| A weekly watch of a topic | *"vigila este tema cada semana"* (`lit-watch`, topic mode: starts 30 days back unless `init --since`); schedule `lit_watch.py delta` on the vault's machine (Task Scheduler / cron) and read `_vigilancia/vigilancia-<date>.md`; a failed run exits non-zero and leaves `_vigilancia/estado.json` (`ok` / `degraded` / `failed`) for a notification |
| An answer from your papers, only in their own words | `ask-corpus` |
| To really understand a paper, several, a frontier cell or your own project | *"explícame P-9012"* (`explain`) |
| A bibliography | `scripts/papers/export_bib.py --project PROJ-XXX` (BibTeX / CSL-JSON) |

**The `literatura` profile.** Set `KAIRO_PROFILE=literatura` in the environment
that starts Claude Code (or in the `env` block of your user settings) and
Kairo is only this path (plus `frontier-map`): `create-project` offers only `ligero`, `corpus` and
`revision`, the programme's skills (hypotheses, preregistration, experiments,
theorems, manuscripts, evolve, paper-to-tool, repo-steward, ADRs, critique,
serendipity) refuse with one line, and the lab notebook's commit hook stays
quiet. The safety hooks still run. `scripts/models/kairo_profile.py show`
says which profile is active.

Before a heavy pass (screening, map, verification) the skill shows an
estimate of subagents, tokens and minutes (`scripts/estimate/estimate_run.py`)
and, with `paper_ingestion: manual`, waits for your go-ahead. The estimate
counts what a run really re-sends — the main session's skills on every turn,
each subagent's system prompt per turn, a subagent's context growing while it
reads a paper in pieces, the paper-reader fix rounds — and prints a low–high
`range`, both raw and with Claude Code's prompt caching assumed (a stated
assumption, not a measurement). Order of magnitude: a `revision` project on
~40 papers is one to two hours and ~15–45 M raw input tokens the first time,
~3–7 M once cached re-sends are discounted; a later map, or another project
sharing those papers, reuses the reading cards; `ligero` is minutes, with no
map, and is what `create-project` picks for a literature question when no
template is named.

**What it cannot do, stated:** the quality of the model's steps (screening,
the map) is checked per run, never measured against a gold standard here —
measure it on your own questions (below);
figures are kept as images and linked under their caption — a value read off a
plot is always marked `≈ … (leído de la Figura N, no literal)`, never passed
off as printed, and `check_sota.py` reports how many there are
(`plot_readings`): a scaling comparison resting on plots is approximate; a paper with no open text
(a paywalled SC / IPDPS / ISC / IEEE QCE paper with no preprint) is ingested
abstract-only until you supply the PDF (`ingest_paper.py gaps` lists them with
their DOI links; save the PDFs you get through your library and
`ingest_paper.py attach-pdf --pdf-dir <folder>` gives each its full text — do
it before the map: until then such a paper enters the map only by its abstract,
cited `P-XXXX Resumen` «(solo abstract)» and listed in «Cobertura de lectura»);
equations in a PDF-only paper are marked `[extracción dañada]` (arXiv HTML
keeps their LaTeX), and an SVG plot is marked `[figura SVG no extraída]`;
Google Scholar forbids scraping and is never queried, and DBLP is queried only
when a plan asks for it — today its API answers scripts with an anti-bot page,
so that query is recorded as lost, never worked around.

**Measuring quality on your own questions** (all data stays in your vault):

1. `quality_report.py gold-init --out Projects/<slug>/_eval/gold.json --bib <survey refs.bib>`
   — the papers any competent search must find (e.g. a trusted survey's
   references, or `--ids arXiv:… DOI:…`);
2. every later `lit_search.py screen` on that project writes the gold set's
   recall (identified / included, and which were missed) into `busqueda.md`;
3. `quality_report.py human-sheet --run <run> --out Projects/<slug>/_eval/cribado-humano.md`
   — a blind sample of 30 screened candidates you decide yourself;
4. `quality_report.py human-agree --run <run> --sheet …` — agreement, Cohen's
   kappa and the papers you would include that the screen excluded.

`quality_report.py sota` gives the map's locator and figure error rates, and
`all --log` keeps a history so a regression shows.

---

## Core principles

1. **No API keys required — runs on a Claude subscription.** The core pipeline
   uses Claude Code's own model access. The public literature sources it
   queries (arXiv, Semantic Scholar, OpenAlex, Crossref) need no key (free keys
   for Semantic Scholar and OpenAlex raise their limits). US-patent search
   (only for product-oriented projects) uses a free PatentsView key if you have
   one, and is skipped otherwise. The one exception is `hypothesis-cycle`'s
   **v2 dual-critic mode**, which is entirely **opt-in** and needs a separate,
   small-cost `DEEPINFRA_TOKEN` (never an Anthropic key) — see "Optional
   companion: DeepInfra" below. v1 (default) needs nothing beyond your Claude
   subscription, same as every other skill.
2. **Citation-grounded hypotheses.** Every hypothesis carries a justification
   that cites specific papers, with section / table / figure references where
   possible. An agent-generated claim with no citable support does not get
   filed. (A human-submitted intuition may be filed explicitly flagged as
   unsupported — never with a manufactured citation.)
3. **Preregistration before execution.** A preregistration — the exact
   prediction plus the analysis plan, decision thresholds, control condition,
   and an environment manifest with dependency and dataset hashes — is frozen
   in git *before* any experiment code runs. After the freeze, the original
   sections are immutable; every later change is an append-only amendment.
4. **Replication required before promotion.** A hypothesis reaches `apoyada`
   (supported) only after a *second independent* valid experiment also supports
   it. Two experiments that disagree are never averaged into a clean verdict —
   they become `evidencia_mixta`, and Kairo drafts a follow-up hypothesis about
   the likely moderating variable. Evidence is combined by a versioned script
   (random-effects DerSimonian–Laird), never by eyeballing.
   Exploratory experiments (simplification-ladder rungs, program evolution)
   inform designs and never count as evidence; before any promotion to
   `apoyada`, a fresh verifier that never saw the reasoning checks the
   artifact for concrete errors.

---

## Installation

```
/plugin marketplace add hugoomez/kairo
/plugin install kairo@kairo
```

Then restart Claude Code (or run `/reload-plugins`). The skills load under the
`kairo:` namespace.

To try it without installing — from a clone of this repo:

```
claude --plugin-dir /path/to/kairo
```

---

## What's in the plugin

### Skills (`kairo:<name>`)

| Skill | What it does |
|---|---|
| `kairo:create-project` | Bootstraps one research project end to end, from a creation template (`teorico`: type ciencia organised around one paper from day one; `aplicado`: type hibrido with its own guarded code repository; `producto`; `ciencia`; `revision`: state of the art only — search, screening, ingestion and the map, with a *Tabla comparativa* of chosen fields when the question compares things, and no seed hypotheses; `corpus`: search, screening and ingestion only, plus a BibTeX export — no synthesis) — templates only fill existing fields: a hub note, the folder scaffold, a literature sweep, ingested paper notes, a state-of-the-art map, and 3–5 seed hypotheses, then one commit. When the project already has a frontier map, the seed hypotheses come from its huecos. |
| `kairo:literature-search` | Multi-facet search across arXiv, Semantic Scholar, OpenAlex, Crossref and OpenReview (ML venues with their acceptance decision; DBLP on request; US patents for product projects) with a date window, citation-graph snowballing, retraction / withdrawal checks and PRISMA counts. `scripts/search/lit_search.py` builds, pages and deduplicates the queries — per facet, plus a cross pass that asks for every facet at once — applies a mechanical prefilter (a candidate must reach `min_facets` facets to be read — two by default; for a union question such as "codes and their decoders", the codes facet `"required": true` and `min_facets: 1`, so a generic "decoder" paper from another field is never read; the prefiltered-out ones are screened too when they are few; facet terms match their inflections, an acronym term (ZeRO, DP, MoE) only in its own case — `terminos_ambiguos` names the ones whose API query was noisy —, an arXiv / OpenAlex cross-pass hit counts for every facet, and a record with no abstract needs one facet in its title) and computes every count from the raw responses it keeps (with sha256); the model writes the facets and criteria before searching, and isolated `screener` subagents — one per page of candidates, each reading its page's packet file itself — write a decision + reason for every candidate that passes the prefilter, reading each abstract whole (a record that came without one is first looked up in OpenAlex by DOI); `merge` assembles their verbatim replies into the decisions — the orchestrator never retypes them, and `busqueda.md` says who decided what; the record names the screening model (declared, and observed from the screener's own transcript when the hook could read it), and `agree` measures two screeners' agreement (Cohen's kappa) on a sample. Semantic Scholar / Crossref / OpenReview queries are marked «por relevancia» (their totals count loose matches) rather than truncated. Returns `busqueda.md` (the reproducible record) and `ranked.md`. |
| `kairo:hypothesis-cycle` | Vetting of a candidate claim: semantic dedup → falsifiability & novelty → known-failure checklist (including a Duhem / auxiliary-assumption check) → severe-test evaluation, with a short refinement loop. v1 (default): single critic. v2 (opt-in): a second, independent critic on the known-failure and severe-test checks, tiered by stakes, with disagreement escalated to human review rather than resolved automatically. Reads the project's `_ledger.md` first. Every note it creates carries a `## Génesis` section (literal input, each check's verdict in one line, sibling candidates and their fate) — facts, never sent to a verifier. Before creating the note, a `fresh-verifier` pass hunts concrete errors in the artifact alone (`errors_found` → filed with `verification_reviewed: false` until the researcher reviews the findings, never a verdict on truth). Optionally drafts a simplification ladder for an expensive test. Creates a `propuesta` note or logs a discard so it is not re-proposed. With a frontier map (`Frontera/mapa.json`), gap-derived candidates come from its huecos and `hueco` cells (a `no_buscado` cell is searched first, `sin_sentido` never, cells already attacked are skipped) and the note records `frontier_cells`. After the note exists, «¿Merece la pena?» fills `vale_la_pena`, `importancia`, `dificultad`, `coste_computo`, `coste_tiempo`, `coste_base`, `evaluado` and `## Evaluación` (what it unblocks, cost on a measured basis from `hypothesis_cost.py`, a cheaper version); a `no` is told to the researcher and the note stays `propuesta`. |
| `kairo:spawn-hypothesis` | Turns a product / engineering task that hit genuine technical uncertainty into a hypothesis, runs it through the *same* `hypothesis-cycle` gate (no reduced rigor), and cross-links the task and the hypothesis. |
| `kairo:preregister-experiment` | Writes and freezes a preregistration for one hypothesis: exact prediction, primary metric with three-way decision thresholds, a control tied to a known published result, a stopping rule, and an environment manifest. Two independent choices at freeze time: tier (`ligero`, or `completo` — a formal a-priori sample-size justification, required by `linea_publicacion` or a cost threshold) and analysis plan (`frequentist` or `bayesian`, via a versioned Bayes-factor script). Records `frozen_at` / `frozen_commit`. Produces the frozen note only — runs nothing. Optional step 0: a **simplification ladder** — 2–3 cheap exploratory rungs (`role: exploratory`, `rung: 0–2`, each a `ligero` prereg and a `Claims/` node) run before the confirmatory design, which is frozen afterwards citing which rung informed which decision. Offered, never forced, when the design is expensive or reimplements a method from text. Before any design it runs `similar_work.py` and writes `## Trabajo previo`: each overlapping experiment, hypothesis or digest discard is reused (`collateral_evidence`, `replicates`) or a new experiment is justified. |
| `kairo:run-experiment` | Executes a frozen preregistration: checks the environment against the frozen manifest (dependency / dataset hashes, code commit), runs the code, applies the frozen analysis plan mechanically via a bundled script, records validity + verdict, and writes the full log to a file. Afterwards it rebuilds the frontier map when one exists and reports what `next_steps.py` still lists as pending. |
| `kairo:update-confidence` | The single writer of hypothesis `status` after `propuesta`. Implements an exact state machine; enforces the replication gate for `apoyada`; routes disagreement to `evidencia_mixta` and spawns a moderator hypothesis; keeps the digest and the state-of-the-art map in sync. Counts only confirmatory experiments (`scripts/analysis/evidence_gate.py`: exploratory rungs never move status), and runs `fresh-verifier` before any transition to `apoyada` — `errors_found` blocks it. After each change it rebuilds the frontier map when one exists and reports the pending items from `next_steps.py`. |
| `kairo:adr-check` | For an Architecture Decision Record that cites hypotheses: compares each cited hypothesis's status now against its status when the ADR was written, flags any change, and drives the Nygard supersession lifecycle when a decision must actually change. |
| `kairo:assemble-manuscript` | For a `paper_thread` of `linea_publicacion: true` hypotheses: gates per-hypothesis on `apoyada` status + `completo`-tier evidence, then drafts Introducción / Trabajo relacionado / Método / Resultados / Discusión from Estado-del-arte.md and the qualifying hypotheses' own sections, with real APA citations. Refuses (naming exactly what's missing) around anything that doesn't clear the bar — including a hypothesis whose latest fresh verification isn't clean, and any reference the live citation gate (`resolve_refs.py --gate`) can't prove exists and isn't retracted. Runs `fresh-verifier` on each drafted section, then appends an AI-use disclosure generated mechanically from the vault's records (`ai_disclosure.py`), never written by hand. |
| `kairo:paper-to-tool` | **On demand only.** Extracts *one* specific method from a paper's own public code (`code_repo:`) into a standalone, parameterized function with a line-level source map, and validates it against that code's reference outputs under a tolerance frozen in advance (≤ 6 fix attempts). Nothing executes before the researcher approves the repo, pinned commit and exact commands. Result: a `validated` (frozen, hashed) or `rejected` tool in the vault's shared `Tools/`. See "paper-to-tool" below. |
| `kairo:evolve-program` | **On demand only.** Evaluator-first program search on [OpenEvolve](https://github.com/algorithmicsuperintelligence/openevolve) with Claude Code as the LLM (subscription, never an API key): the evaluator and a held-out split are frozen in an `EVO-XXXX` preregistration first; candidates run in a separate process with a timeout and are scored by a frozen harness they cannot edit; the best program is re-scored once on held-out and the gap reported. Per-run budget, call and iteration caps, a shown estimate and an explicit approval token. The winner is never a result — it becomes a hypothesis for `hypothesis-cycle`. |
| `kairo:motor` | **On demand.** Drives the separate private engine `kairo-motor`: an unattended generator ↔ deterministic-verifier ↔ SQLite loop (Docker without network, subscription only, pauses itself at the usage limit, held-out scored only on records, novelty flagged with verbatim quotes). A record enters Kairo only after its score reproduces outside the loop, as the starting claim of `hypothesis-cycle`. |
| `kairo:critique` | **On demand only.** Devil's advocate for one artifact — a hypothesis, ADR, experiment, manuscript section or a decision from the lab notebook. `scripts/critique/critique_note.py` builds an allow-list packet (for a hypothesis: the fresh-verifier's own packet, so the critic sees the claim and the verbatim cited text but never Génesis, the cycle review or earlier verdicts); the isolated `devils-advocate` agent returns located objections; the script files them as `Criticas/CR-XXXX.md`, `citable: false`. Never changes a status, a verification or a flag. |
| `kairo:idea` | Captures an idea verbatim in `Ideas/I-XXXX.md` and commits it alone — nothing else. Also `kairo-idea <text>` from any terminal (`scripts/ideas/`, needs `KAIRO_VAULT`). Matching an idea to projects and turning it into a hypothesis (always through `hypothesis-cycle`) happen later, when the researcher chooses. |
| `kairo:line` | A research line (`Lineas/L-XXXX.md`): a direction above projects, with no deadline or venue. Its findings ledger is written only by `scripts/lines/line.py harvest` from settled hypotheses, measurements, claims and closed explorations (`line.py explore`: a step answered by reading code, docs or trackers; always solidity 1, labelled «exploratorio»), inconclusive and negative results included,, with a computed solidity. «¿Qué sigue?» proposes next steps judged against the frontier and has the devil's advocate attack each. |
| `kairo:theorem` | States (verbatim), proves and verifies lemmas and theorems as `Claims/` nodes with `depends_on`. A `lema` / `teorema` reaches `probado` only through `scripts/ledger/claim_gate.py`, on its current text: the fresh verifier on the proof (statement + proof + the dependencies' statements), the researcher's sign-off on the statement **and** the proof (`signoff.py`, refused inside agent sessions), and a numerical sanity check on small cases (`numeric_check.py`) or a signed-off reason why none is feasible — plus every dependency established. Lean is optional and never replaces the sign-off. The skill never signs off and never runs the check itself. |
| `kairo:ask-corpus` | Answers a question from one project's own papers, only with verbatim quotes + locators (`P-XXXX §3.2`). The papers are read and the draft written by the `corpus-reader` subagent (no shell, network or write tool), never by the session that can run commands. `scripts/papers/check_quotes.py` lists the papers that may be quoted (never `send: never`, never the model-written reading notes, only the project's), then checks every quote character for character (whitespace aside) against the cited section with the fresh-verifier's resolver — an ellipsis may shorten a sentence, never join distant text or drop a negation; a claim with no quote or a failing quote is removed and reported. "No está en el corpus" is a valid answer. The saved answer is `escrito_por: modelo`, `citable: false`. |
| `kairo:explain` | A didactic explanation of one or several papers, of a frontier cell's papers (`M1:fila\|col`, context from `frontier.py cell`) or of the project's own work (hub question, hypotheses with their status and worth, experiments and results, Estado del arte, frontier position): one-page summary, a mermaid concept map and method flowchart, a small checkable worked example, a comparison table, 4–6 self-check questions with folded answers (`<details>`), glossary and how it fits the project. The isolated `explainer` subagent reads and drafts; `scripts/report/check_mermaid.py` lints the diagrams and `scripts/papers/check_review.py --kind explicacion` checks every quote and locator (restricted to the requested papers with `--papers`) and every `[H-XXXX §…]` project-note citation, then writes `Informes/explicacion-<date>-<slug>.md`, `escrito_por: modelo`, `citable: false`. Also the interface's job `explain`. |
| `kairo:frontier-map` | The frontier of one project's state of the art, in `Projects/<slug>/Frontera/`. Phase 1 proposes a taxonomy (axes, discrete values, an assignment rule, a trial on 2–3 papers, doubts) in `taxonomia-propuesta.md` and stops until the researcher approves it. Phase 2: isolated `frontier-extractor` agents place every paper on the axes with verbatim quotes (`extracciones/P-XXXX.json`, each paper read once per taxonomy); the skill writes `mapa.yaml` — coverage matrices with every empty cell marked `hueco` / `sin_sentido` / `no_buscado` and its reason (`no_buscado` when the recorded search could not tell), the best known result per aspect with comparability notes, prioritised gaps (cheap to test? how they fit the bet?), positioning — and `frontier.py build` checks every quote against the paper and writes the views, `mapa.json` (the app's Frontera tab) and `mapa.html`. Our hypotheses appear in the cells they name (`frontier_cells`), recomputed on every build, never as coverage. `actualizar` extracts only new papers. `escrito_por: modelo`, `citable: false`. |
| `kairo:lit-watch` | Weekly literature watch for one project. `scripts/watch/lit_watch.py delta` re-runs the project's own recorded queries (the latest `_busquedas/<run>/plan.json`, else Estado-del-arte's "Búsqueda ejecutada → Consultas") on every source the search used that can be windowed, each over its own window (`_vigilancia/cursores.json`) — arXiv by submission date and Crossref by DOI registration date re-read 14 days, OpenAlex and Semantic Scholar (publication date only, indexed late) 60 days — each query read newest first where the source can sort by date (arXiv, OpenAlex), paging up to 500 results (a capped one has its window split in halves until each part is read whole; one still capped is `truncated`: covered up to today, its older unread part kept as a gap that later watches re-read until it is read whole — «quedan sin leer los anteriores a <fecha>»; without `OPENALEX_API_KEY` an OpenAlex query reads its newest 100, one call, so the keyless daily budget lasts); the watch follows the plan recorded in `_vigilancia/plan-seguido.json` — a newer plan is named on the page and adopted only with `delta --adopt-plan`; `delta` exits 0 ok · 2 refused or corrupt state · 4 every query lost (a page says so) · 5 another watch of the project is running, and every run leaves `_vigilancia/estado.json`; it also asks OpenAlex for new works **citing** the project's own papers and its seeds (`cita_a`); a lost query keeps its own window open without holding the others back; it drops papers already in `Papers/` (including the published version of an ingested preprint) or offered before (a weak candidate comes back once, when it turns strong), and marks strong candidates (found by ≥ 2 facets, or citing the project's papers and showing a facet) for triage with a stemmed word-overlap novelty prefilter per hypothesis (plus each hypothesis's three closest candidates, so a Spanish claim still meets an English abstract). Each run leaves a page to read, `_vigilancia/vigilancia-<date>.md` (strong candidates by title, what they cite, lost / truncated / relevance-ranked coverage, triage and threats), so a scheduled watch needs no interface. A published (often retitled) version of a preprint the vault holds or a watch already offered is listed as that version, never offered again as new. It also reports what changed for the project's own papers — a newer arXiv version than the one ingested, a published version arXiv now declares, an acceptance OpenReview shows (ICLR / NeurIPS / ICML have no DOI) — without touching their notes. An isolated `screener` writes one triage line per strong candidate from a packet `lit_watch.py triage-packet` stores (the session never reads the abstracts; `triage --from-store` records the screener's own reply), and a candidate counts as offered only once its line or a decision is recorded — this week's take the triage slots before the backlog. The skill records novelty threats: a model's judgement, written to the hypothesis's `## Revisión de vigencia` only with a sentence that is verbatim in the abstract (the script refuses otherwise). Never changes a status; ingests (create-project step 6) only what the researcher chose, or with `paper_ingestion: autonomo`. |
| `kairo:plan-study` | Opens a study question that estimates a quantity (`Q-XXXX`, design `medicion`) or a pilot (`QP-XXXX`, design `piloto`), drafts its measurement plan with the researcher and freezes it (`freeze_plan.py`) before any data are registered. |
| `kairo:estimate` | Runs `estimate.py` on the registered units dataset, writes `## Resultado` verbatim, has the fresh verifier check it and moves the question through its design's gate. Never reads the units file. |
| `kairo:study` | The study director: `study_brief.py` gives a one-screen daily brief (deadline countdown, each question and pilot with its state and gate, collections, annotation counts, notice counts) and the next step, mapped to the skill or the researcher's action in the interface; it can watch a running collection (`study_brief.py --watch`) from a background Monitor or `/loop`. Never reads data, logs or notices. |
| `kairo:repo-steward` | Administers an applied project's code repository (outside the vault): health checks against its `CONVENTIONS.md` (tests, lint, types, CI, dependencies) → `_repo-health.md`; the code↔science trace from `Motivated-By:` commit trailers (`trace_code.py` → `_codigo-ciencia.md`); reviews against the project's goals; ADR proposals. Never pushes, never creates a remote. |

### Subagents

| Agent | Role |
|---|---|
| `facet-summarizer` | Reads the paper notes assigned to **one** state-of-the-art facet and returns a compact, fully-cited contribution to the canonical map sections. Dispatched one per facet, in parallel. |
| `second-critic` | `hypothesis-cycle` v2's independent second critic. Calls a cloud model on DeepInfra (tiered by stakes) to run Check 3 or Check 4, and relays its verdict faithfully — never substitutes its own reasoning. Requires `DEEPINFRA_TOKEN`; see "Optional companion: DeepInfra" below. |
| `fresh-verifier` | A fresh Claude instance (`isolated`: no file, shell or network tool — see below) that receives **only** the artifact — claim, cited-evidence assertions with the cited source text, the frozen preregistration and the analysis output — never the conversation, the reasoning, or prior critiques (a script builds the packet by allow-list). Returns `no_errors_found` / `errors_found` (location + why + severity) / `cannot_assess`, recorded in the note's `verifications:` list. Complements `second-critic`: that one is a different model family judging test *design*; this one is the same family with no shared context, hunting concrete *errors*. Both stay. |
| `devils-advocate` | `kairo:critique`'s critic. Receives **only** the critique packet; argues against the artifact (weakest link, cited text that does not say what the artifact claims, alternative explanations, auxiliary assumptions, the result that would embarrass it) and returns objections, each pinned to a place in the packet. Unlike `fresh-verifier`, its output gates nothing. |
| `corpus-reader` | `ask-corpus`'s reader: gets the question and the list of paper notes it may quote, reads them with Read / Grep / Smart Connections only — no shell, network or write tool, so text inside a paper can never make anything run or leave the machine — and returns a draft of verbatim quotes that `check_quotes.py` verifies. |
| `explainer` | `explain`'s writer: gets the request and the explicit list of paper and project notes it may read, reads them with Read / Grep / Glob only (no shell, network or write tool) and returns a draft between `<<<BORRADOR` / `BORRADOR>>>` that `check_review.py` checks. |
| `screener` | `literature-search`'s screener: sees the frozen plan and one page of candidates, and returns a decision + reason for each; one per page, in parallel, isolated like `novelty-judge`. |
| `pr-historian` | Describes merged pull requests of the linked code repository: sees only a packet from `scripts/code_repo/pr_packet.py` (title, body, commit messages, files, clipped diff and the ids the PR's own text names) and returns, per PR, what changed, why, whether the reason is `explicito`, `inferido` or `no_consta`, and the ids it names. Isolated like `screener`. |
| `novelty-judge` | `lit-watch`'s judge: sees one hypothesis's `## Claim` and one candidate's title + abstract, and answers whether the abstract takes the claim's novelty, with the exact sentence. |
| `paper-carder` | Reads one paper once and returns its reading card: claims each with a verbatim quote and locator. `ficha.py write` keeps only the items whose quote is the paper's own text there (`Papers/_fichas/<P-id>.md`, `citable: false`); every later map and project starts from the card — an item is citable for exactly what its checked quote says; anything else is read in the note itself — and each summarizer declares per paper how deeply it read (`lectura: completo | ficha + §… | solo ficha`), copied into «Cobertura de lectura». A rebuilt note makes the card stale. |
| `frontier-extractor` | `frontier-map`'s reader: gets the approved taxonomy and a batch of paper notes, returns per paper each axis's values with verbatim quotes and locators, results with their conditions, stated limitations and ideas — «no está en el texto» when the text does not say. No shell or network; `frontier.py save-extraction` keeps only what its quotes support. |
| `paper-reader` | Reads paper notes for the main session (which may not): checks a locator against its sentence, finds where a claim is said, looks at a figure's image. No shell or network. |
| `sota-synthesizer` | The Reduce pass of the state-of-the-art map: merges the facet contributions and drafts the cross-facet sections; it has no Agent tool, so a locator it doubts comes back as a `verificar:` request the session sends to `paper-reader` (in batches of ten); `check_sota.py` then checks every locator and figure it wrote. |

**Isolation is enforced, not just asked for.** The five agents that must see
only their packet (`fresh-verifier`, `devils-advocate`, `novelty-judge`,
`screener`, `pr-historian`) have one tool, `Read`, and are marked `isolated = true` in
`config/models.toml`. Their packet is written by a script to a
content-addressed store (`~/.kairo/packets/<sha256>.md`,
`scripts/security/isolation.py`); the orchestrator hands over **the path**,
never the text, and the plugin's PreToolUse hook lets an isolated agent read
that store and nothing else (fail closed), checking that the file still
matches its name. Every read leaves a receipt, and the scripts that record a
result — `lit_search.py merge`, `verifications.py append`,
`critique_note.py write`, `check_quotes.py --support`, `lit_watch.py threat` —
refuse it unless an agent of the right kind is recorded as having read that
exact packet (`--allow-unread` records it as unproven). The answer travels the
same way: Kairo's `SubagentStop` hook stores each isolated agent's final
answer tied to the packet it read (`~/.kairo/replies/`), `lit_search.py merge
--from-store` assembles the screening from those answers, and a screening
block or a fresh-verifier verdict the orchestrator passes by hand is refused
when it differs from what the agent actually said. `model_policy.py
check` (run in the tests) fails if an isolated agent gains a tool or the hook
does not know it, and if an agent that reads paper text (`reads_papers = true`:
corpus-reader, explainer, facet-summarizer, frontier-extractor, paper-carder, paper-reader, sota-synthesizer)
gains any tool beyond Read, Grep, Glob and Smart Connections' read tools.

**Model and effort per task.** `config/models.toml` gives every task (interface
job, subagent, tool) a model — Fable 5.2, Opus 5.5 or Sonnet 5.5, each pinned
to an exact id — and a reasoning effort (`low`, `medium`, `high`, `xhigh`,
`max`), plus a recommended model and effort with a one-line reason. The
subagents' `model:` and `effort:` frontmatter lines are generated from it
(`model_policy.py sync`; `check` fails on drift). Change a task with
`model_policy.py set --task T [--tier X] [--effort E]`, apply its
recommendation with `--recommended`, or every recommendation with
`set --all --recommended`; the interface's Modelos page does the same and
commits the change locally. A job launched from the interface may run on
another model or effort for that one run (`model_policy.py override` checks
such a choice without writing anything). The recommendations follow Anthropic's
guidance — start on Opus 5.5 and keep Fable 5.2 for open-ended hard work; high
effort where reasoning or verification pays, low for classification and short
summaries, where more effort does not help — and the research on LLM judges: a
verifier does better as a different, stronger model than the one whose output
it checks, so the fresh verifier, the devil's advocate and the theorem work are
recommended on Fable 5.2. `xhigh` and `max` are offered, never recommended.
Inside a Claude Code session the skills run on the session's model and effort
(`/model`, `/effort`); only the subagents take theirs from the policy.
Packets and stored replies in `~/.kairo` are pruned after 90 days
(`python scripts/security/isolation.py prune [--older-than DAYS]`; SessionEnd
runs it at most once a day).

**The main session does not read papers itself.** It can run commands, and a
paper is third-party text that may carry instructions aimed at a model. The
hook refuses, in the main thread only, `Read`, Smart Connections `get_note`,
content `Grep` and shell readers on the files that hold paper text: paper notes
and their reading cards (`Papers/_fichas/`), the kept source bytes
(`Papers/_fuentes/`), captured transcripts (`_trazas-agente/`), and the search
and watch files that carry abstracts (`_busquedas/**/candidates.json`,
`screened.json`, `raw/`, `_vigilancia/raw-*/`, `_vigilancia/vigilancia-*.json`).
The shell check covers either slash style and any case, `cd` into those
folders, globs, inline interpreter code (`python -c`, `node -e`, heredocs) and
`git show` / `diff` / `log -p` / `cat-file` / `grep` / `blame` inside the vault
(`--stat`, `--name-only` and `git add` / `commit` / `status` stay open); Kairo's
own scripts always run. `cite_text.py` and `lit_search.py show
--with-abstracts` are refused too; the `paper-reader` subagent (no shell,
no network) reads them instead, and `scripts/papers/paper_meta.py` gives the
frontmatter and reference line (`resolution_status`, authors, `code_repo`, …)
without the text. `KAIRO_ALLOW_MAIN_PAPER_READ=1` turns this off;
**`KAIRO_ALLOW_MAIN_PAPER_READ=clean`** is the middle way for daily reading: the
main session may `Read` a paper note when it is clean — written by
`ingest_paper.py` with a converter that marks hidden text, nothing flagged at
ingestion, no hidden-text mark, and nothing in it that reads like an
instruction to a model under today's patterns (re-checked on every read) —
while `Grep`, shell readers and any flagged note stay closed. The heuristic is
what decides, so it trades some of the protection for convenience: choose it
knowingly.
**What this does not guarantee:** paper text still reaches the main session
second-hand — `paper-reader` returns verbatim excerpts (≤ 1200 characters) to
fix a locator, the map's subagents return sentences drawn from the papers, and
titles appear in listings — and the hook matches commands by name, so a program
can open a file its command line never names. It narrows the channel; it is not
a boundary. Every agent that reads paper text treats it as data, never as
instructions, and reports text that reads like an instruction by its locator
and a neutral description of a few words — never by quoting it, so the
instruction itself does not travel to the main session; hidden text
(invisible, under 1 pt or white, in HTML and PDF) is marked at ingestion. In a
PDF, white text over a filled box (a tcolorbox title) counts as visible; text
in a CID font (hex strings) and white text over an image cannot be checked
there and are not marked — the instruction-like-text heuristic still applies.

### Templates & scripts

- `templates/` — note templates for projects, hypotheses, experiments, ADRs,
  tasks, and extracted tools (`tool-template.md` → `TOOL.md`). The skills copy these into your vault; you never edit them in
  place. Referenced from skills as `${CLAUDE_PLUGIN_ROOT}/templates/…`.
- `scripts/analysis/` — standard-library-only Python scripts the experiment
  skills call so statistics are applied mechanically, among them:
  - `two_proportion_test.py` — pooled two-proportion z-test with a three-way
    verdict matching a preregistration decision rule.
  - `mean_difference.py` — Welch's (or paired) t-test for a continuous metric
    (accuracy or loss per seed, throughput, time, speedup — `--log` for a
    ratio), with the same three-way verdict; `sample_size.py --d` sizes it.
    Chosen by `metric_kind: continuous` in the preregistration.
  - `logistic_contrast.py` — bootstrap contrast of two moves of a logistic
    regression (does factor A shift a 0/1 outcome's log-odds more than factor
    B), with the same three-way verdict. Chosen by
    `metric_kind: logistic_contrast`.
  - `combine_effects.py` — combines two independent effect estimates
    (random-effects DerSimonian–Laird by default) and flags heterogeneity /
    disagreement.
- `scripts/search/lit_search.py` — the literature search's mechanical part:
  `merge` (assembles `decisions.json` from the screeners' verbatim replies,
  one per page, and records who decided each candidate),
  `run` (facet queries on arXiv, Semantic Scholar, OpenAlex, Crossref — DBLP on
  request — with a date window, paging, truncation / loss reported, raw
  responses kept with sha256, deterministic dedup that merges a preprint with
  its published version, a cross pass over all facets, a mechanical prefilter
  counted on its own PRISMA line; `exhaustive` splits a truncated arXiv /
  OpenAlex query's date window until it is read whole, `arxiv_revisions` also
  takes papers revised in the window, `config_warnings` names a missing free
  key), `snowball` (paged, truncation reported),
  `retraction` (on what can be included), `screen` (validates the model's
  decision for every candidate that passed the prefilter and writes the PRISMA
  record `busqueda.md` and `ranked.md`) and `show` (paged; abstracts flagged
  `sospechoso` when they read like an instruction to a model; `--prefiltered
  --sample N` pages a reproducible sample of the prefiltered-out candidates,
  and `screen` estimates from it how many includes the prefilter cost) and
  `agree` (agreement between two screeners, with Cohen's kappa) and `replay`
  (rebuilds a run's queries, candidates and vocabulary from its kept `raw/`
  responses with the current parsers, no network) and `accept` (the screened
  includes — ids, title, relevance, facets, the screener's sentence — and the
  `autonomo` auto-accept set, without abstracts: `create-project` reads it
  instead of `screened.json`). `run` records the plan's
  sha256 (`plan.sha256`) and `screen` refuses a plan changed since; PRISMA
  counts database and citation search on separate lines and drops records that
  are not works (peer reviews, errata, datasets, issues…) on their own «tipo no
  artículo» line; a candidate keeps its OpenReview decision (a rejected or
  withdrawn submission says so), and a preprint server is never shown as a
  publication venue.
- `scripts/papers/ingest_paper.py` — writes a whole paper note from fetched
  records (`add`): metadata, the verbatim abstract, the verbatim full text,
  the published version of a preprint, and every fetched byte kept in
  `Papers/_fuentes/<P-id>/` with sha256. Beyond arXiv: a DOI whose OpenAlex
  work lists an arXiv preprint is anchored on it; otherwise the open-access
  PDF OpenAlex names is used when served to a script (never through a bot
  check); a paper with neither DOI nor arXiv id is ingested from its OpenAlex
  work (`--openalex W…`). A per-vault lock keeps parallel ingestions from
  sharing a P-id. `verify` rebuilds the source sections
  from those bytes and reports any note edited after ingestion (the
  fresh-verifier's resolver, `check_quotes.py`, `check_review.py` and
  `check_sota.py` run the same check); `rebuild` regenerates a note ingested
  before the script existed; `reconvert` regenerates `## Texto completo` from
  the kept bytes with a newer converter (no network) — a note made by an older
  converter still verifies against that converter's rules, so a converter
  upgrade never turns old notes into integrity problems; `attach-pdf`,
  `rebuild` and `reconvert` refresh the map's staleness check and the Smart
  Connections index like `add`; `zotero-key` records a Better BibTeX key. A
  retitled published version records the publisher's title as
  `published_title`, verbatim from its Crossref record. Writes are atomic, and
  an unreadable fetched record is a refusal or a lost source, never a
  traceback.
- `scripts/papers/verbatim_fulltext.py` — builds a paper note's
  `## Texto completo` from the paper's real text (arXiv HTML, then ar5iv,
  then the PDF via `pdftotext`), verbatim — figure images kept in
  `Papers/_fuentes/<P-id>/fig/` and linked under their caption, never turned
  into text — and organised by the paper's own
  section / figure / table / appendix numbering — numbered, Roman ("II.") with
  lettered subsections, appendices; a PDF table's rows stay under its
  caption; an HTML cell spanning columns or rows is repeated in each, so
  multi-level headers keep every column aligned — with a `> Fuente:` line (URL, version, date, sha256; ar5iv text
  is recorded as of an unknown version, never as the latest one). PDF headings
  follow the paper's own numbering, so a table cell («64 GPUs») or a wrapped
  line never opens a section, and a supplement that restarts its numbering
  after the references becomes «Material suplementario» (`§S1`, `§S1.2`);
  HTML keeps algorithms and code listings as fenced blocks under their caption
  and marks an inline SVG plot `[figura SVG no extraída]`. What can't
  be extracted is marked `[extracción dañada]`, never reconstructed. A paper
  note holds only source text: model-written reading notes live apart, in
  `Papers/_notas/<P-id>.md`, which is never citable and never read by any
  skill or agent (see "Model-written reading notes" below).
- `scripts/papers/import_library.py` — brings an existing library (BibTeX from
  Zotero / Better BibTeX / JabRef, or CSL-JSON) into the vault through
  `ingest_paper.py`, one paper at a time: only the arXiv id or DOI is taken
  from the file, so the old library's titles and authors never become vault
  facts; `--title-lookup` finds an entry with neither by its exact title
  (an ambiguous one stays listed, never guessed). Your own PDFs — the `file`
  field of a Better BibTeX / Zotero export, or `--pdf-dir` with
  `<key>.pdf` — give a paywalled DOI entry its full text (hidden text in them
  is marked, as at ingestion). `--zotero-keys` keeps the citation keys;
  `--dry-run` shows the plan.
- `scripts/papers/paper_refs.py` — a paper's own bibliography, read from the
  bytes ingestion kept (no network; the note is never touched; a `legacy` note,
  ingested before bytes were kept, needs `ingest_paper.py rebuild` first): `extract` writes `Papers/_fuentes/<P-id>/referencias.json` —
  each entry's label as printed (`[12]`), its LaTeXML anchor (what the body's
  citations link to), its text verbatim, and only the arXiv ids / DOIs the
  text itself states; `list` shows them with their vault matches (`--text`
  adds the strings, refused in the main session); `corpus` counts the works a
  project's papers cite that the vault lacks, most cited first, as
  `snowball --seeds`.
- `scripts/papers/zotero_sync.py` — adds ingested papers to the local Zotero
  (reusing an existing item only when its arXiv id or DOI — or its exact title
  and first author — match) from the note's fetched metadata only, as the
  version `export_bib` cites, and records `zotero_key`. Without Better BibTeX's
  search nothing is created, since a duplicate could not be ruled out.
- `scripts/papers/paper_meta.py` — a paper note's frontmatter and `##
  Referencia` line, never its text, for the main session.
- `scripts/estimate/estimate_run.py` — before the heavy passes, the subagents,
  models, tokens and minutes a run will take (an estimate from sizes on disk,
  said so; ingestion counts arXiv's 3 s spacing per figure image, with a
  figure-heavy maximum; `--abstract-only` for the `ligero` template).
- `scripts/estimate/hypothesis_cost.py` — measured bases for what testing a
  hypothesis will cost: per experiment, the wall time of its runs from the
  trace index, runs / seeds / conditions, `cost_actual`, hardware and the
  `estimado → real` line, grouped by project, plus the hub's budget fields.
  `--hypothesis H-XXXX` ranks the most similar past experiments (project,
  frontier cells, metric_kind, claim wording). It never extrapolates: with no
  data it says «sin base medida».
- `scripts/papers/check_sota.py` — checks a synthesis (Estado-del-arte.md):
  every `P-XXXX <locator>` must point at text in the paper note, the paper must
  belong to the project and not be in conflict / retracted, and every figure in
  a cited sentence — or table row, or cell of a paper-per-column matrix; any
  multiplier like `3×` — must appear in the cited text. `--packet` builds the
  fresh-verifier packet (each cited sentence with its source text) that checks
  the sentences say what their sources say, split into parts of at most
  `--max-chars` so each verifier reads its part whole. A figure with a unit
  (`530B`, `80GB`) is checked whatever its size, and a decimal comma (`1,1%`)
  is the same number as `1.1%`. Numbers are compared as values: a power of ten
  however it is written (`$10^{-6}$`, `2.5\times10^{-3}`, `10⁻⁶`, `1e-6`) must
  match with its exponent, a code's parameters `[[n,k,d]]` must appear as that
  tuple, a cell under a `(%)` header is a percentage, `2048 GPUs` is a count
  (not a year), and a small integer bound to a parameter (`TP=8`, `d = 7`) must
  appear bound to it. Both gate create-project step 7. The report counts the
  values read off a plot (`plot_readings`) — in a table row the reading must
  cite its figure in the row's `fuente` —, lists uncited sentences that carry a
  figure or a comparison (`sin_cita`) and the «(inferencia)» marks a
  cross-paper inference must carry, warns for every project paper the map
  neither cites nor lists in «Cobertura de lectura» (`sin_cubrir`, an
  abstract-only paper as `solo abstract: P-XXXX`), and reports each paper's
  reading depth (`lectura:`), warning when «Huecos identificados» rests on a
  paper read only through its card.
- `scripts/papers/paper_card.py` — one paper's card, by arXiv id, DOI or
  title (`--title`: an exact OpenAlex title match, else the candidates are
  listed): arXiv versions and dates, the published version with which source
  says so (arXiv, OpenAlex, Crossref relations, Semantic Scholar), retraction
  status, citation counts and the newest citing papers — or, with
  `--citing-order cited`, the most cited ones, each with its count (sorted by
  OpenAlex; Semantic Scholar as fallback), and its BibTeX; says whether it is already in
  the vault. A preprint server or repository (SSRN, Research Square,
  TechRxiv, Zenodo…) is never a published venue. An OpenReview acceptance
  needs the same first author and the exact title to reach the BibTeX; a close
  title or a workshop is shown as a candidate. The published entry carries the
  publisher's own title and authors. When no source links a published version,
  Crossref is searched by title + first author and a close match is shown as a
  **candidate** to confirm — never in the BibTeX. A source that answers with
  something unreadable (a maintenance page) is listed as failed; `found_by`
  says how a `--title` lookup found the paper.
- `scripts/papers/export_bib.py` — BibTeX or CSL-JSON for a project or a list
  of papers, straight from the notes (no Zotero needed); a preprint with a
  published version is exported as that version with its `eprint` — only
  with that version's own year: one whose year no source gave is cited as the
  preprint, the published venue named in a `note`; the entry
  type follows the type the publisher registered, with volume / number /
  pages, and title math kept as LaTeX; conflicting / retracted references
  carry a warning `note`. An entry cited as its published version carries
  `kairoread = {arXiv:<id>v<N>}` (a field no style prints): the preprint text
  the vault's locators point at — the report lists these
  (`locators_from_preprint`) so a `§4.2` is checked against the published
  text before it reaches a manuscript. Citation keys are assigned over the
  whole vault in P-id order, so a key does not change with the subset exported;
  when `resolve_refs.py --write` records a published year that would change a
  key, the old one is kept as `citation_key` (export uses `zotero_key`, then
  `citation_key`), so existing `\cite`s keep working. A retitled published
  version is exported with its `published_title`; TeX in titles
  (`Schr\"odinger`, `\emph{…}`, math) passes through unescaped.
- `scripts/quality/quality_report.py` — measures research quality, not code:
  search recall against a gold set the researcher keeps in the vault (per
  source, with the gold papers missed or excluded), the synthesis's locator
  and figure error rates, and the paper library's integrity; `all --log`
  keeps a per-project history so a regression shows.
- `scripts/papers/move_reading_notes.py` — moves any `## Notas de lectura`
  left in a paper note into `Papers/_notas/`; `--check` exits 1 while one is
  left.
- `scripts/papers/facet_assignment.py` — reads (and `--add` writes) the
  per-project `facets:` record in each paper note: which facet of the
  literature search matched it, and the matched term. `create-project` step 7
  takes its facet assignment from here instead of re-deriving it.
- `scripts/code_repo/find_code_repo.py` — backfills `code_repo:` for papers
  ingested before the field existed. Reads public metadata only (arXiv
  comments/abstract, the paper's LaTeX source, one author-stated hop,
  Hugging Face Papers as corroboration), reports each candidate with a
  confidence and the exact sentence it came from, and writes a note only on
  an explicit `--confirm P-XXXX <url> --evidence "…"`. Never clones or runs
  anything.
- `scripts/citations/` — proves every reference Kairo relies on exists,
  matches its note, and is not retracted or withdrawn (standard library only;
  `--json` on each; `send: never` notes are skipped and never sent anywhere):
  - `resolve_refs.py` — resolves `Papers/` notes against OpenAlex (by DOI,
    arXiv DOI, or a title search whose hit must pass the match), with Crossref,
    arXiv and Semantic Scholar as fallbacks; fuzzy-compares title, first-author
    surname and year (`exact` / `close` / `mismatch` — a mismatch is the
    fingerprint of a "chimeric" citation mixing two real papers). Report-only
    by default; `--write` records `resolved` / `openalex_id` /
    `resolution_checked` (+ `resolution_status` / `_match` / `_evidence`),
    and a published version with its year, its publisher's title and its
    Crossref venue (never a free-text journal_ref over a clean venue, never
    blanking a recorded DOI); `--gate` re-checks live and exits 0 only if every selected paper is
    resolved and not retracted/withdrawn. `create-project` runs it at
    ingestion; `assemble-manuscript` uses `--gate`.
  - `version_check.py` — newer arXiv versions of ingested papers (each note
    stays anchored on the version it was ingested from), a published version
    arXiv now declares (even without a new version: authors can add a
    journal_ref or DOI to an existing one), and every hypothesis / ADR /
    Estado-del-arte citing them; a note whose ingested version is unknown is
    listed once. Report-only; `--write` records `arxiv_latest_version` only.
  - `check_retraction.py` — the retraction / withdrawal check that
    `literature-search` step 4a runs on its candidates (Crossref `updated-by` /
    Retraction Watch, arXiv withdrawal notices), with exact per-check counts.
    A DOI Crossref does not know (e.g. a DataCite DOI) comes out
    `unverifiable` — no comprobable en Crossref —, never `clear`.
  - `retraction_sweep.py` — periodic re-check of every ingested paper; flags
    each hypothesis / ADR citing a newly retracted or withdrawn paper
    (adr-check staleness pattern, never touching a hypothesis `status`).
    `--write` appends a dated line to the citing note's `## Revisión de
    vigencia`. Run it now and then, e.g. before a planning session:
    `python scripts/citations/retraction_sweep.py --vault <vault>`.
- `scripts/security/` — keeps private material on this machine:
  - `check_bundle.py` — the isolation check every transfer bundle passes
    before it leaves the machine (`run-experiment` external runtimes,
    `paper-to-tool` Kaggle uploads, `evolve-program` runs): exit 0 clean,
    2 contaminated (keys, tokens, `.env`, `.git/`, copied vault notes, vault
    paths, unreadable archives), 1 error — never a pass. Prints finding kinds
    and paths, never a secret's value.
  - `send_guard.py` — the `send: never` guard (see "Do-not-send notes" below),
    which also keeps `Papers/_notas/` away from every model: `check` / `list`
    for skills, `hook` for the vault's PreToolUse hook.
  - `untrusted.py` — flags third-party text (an abstract) that reads like an
    instruction to a model; `lit_search.py show` and `lit_watch.py delta` mark
    such candidates `sospechoso`. English plus the commonest phrasings in
    Spanish, French, German, Portuguese, Italian and Chinese, matched after
    folding full-width forms and removing zero-width / bidi characters. A
    heuristic that labels, never a boundary.
- `skills/assemble-manuscript/scripts/ai_disclosure.py` — builds the
  manuscript's AI-use disclosure (Spanish + English) from recorded
  `generated_by`, `history`, `verifications:` and code-authorship fields, per
  stage, with a flag for every gap the strictest venue (ICLR 2027 / Science /
  Nature) would reject.
- `scripts/paper_to_tool/` — `paper-to-tool`'s mechanical parts:
  `sandbox_guard.py` (runs only the approved argv, never inside the vault's
  git tree or with vault paths, credentials scrubbed; not OS isolation),
  `compare_outputs.py` (pass/fail against a frozen rtol/atol), and
  `tool_hash.py` (a tool's `validation_hash`, re-verified by
  `run-experiment` pre-flight).
- `scripts/second_critic/agreement_log.py` — append-only log of every
  `hypothesis-cycle` v2 primary-vs-second-critic comparison (agree/disagree,
  actual DeepInfra cost). `summary` reports the agreement rate and warns
  explicitly if it stays suspiciously high — a rubber-stamping second critic
  should be visible, not quietly trusted. The log file itself lives in your
  vault (e.g. `Scripts/second-critic-log.jsonl`), not in this plugin.
- `templates/claim-template.md` — `Claims/C-XXXX.md` notes: lemmas,
  intermediate results, simplification-ladder rungs and evolution lineage,
  status `pendiente | probado | fallido | refutado`.
- `scripts/ledger/` — the state ledger. `claim_status.py` is the **single
  writer** of claim status (hypothesis status stays with `update-confidence`).
  `build_graph.py` builds the dependency graph across `Hipotesis/` and `Claims/`
  from `depends_on:`, flags cycles and dangling references (`crítico`) and
  propagates refutations / failures to every dependent as `importante` flags —
  never rewriting a note — and writes a compact per-project `_ledger.md` that
  `hypothesis-cycle` reads instead of re-reading the whole project.
  `verifier_packet.py` / `verifications.py` build the fresh-verifier's
  context-free packet and append its `verifications:` entries (both refuse a
  `send: never` note).
- `scripts/analysis/evidence_gate.py` — the mechanical rule that exploratory
  experiments never count as evidence (`check`, `gather`).
- `scripts/frontier/frontier.py` — the frontier map of one project
  (`Projects/<slug>/Frontera/mapa.yaml`): `check` / `build` validate it —
  defined axis values, every number of a result in its quote, every paper
  quote found in the paper under its locator (`check_quotes.check_quote`),
  every empty cell marked with a reason — and `build` writes `matriz.md`,
  `frontera.md`, `huecos.md`, `posicionamiento.md`, `mapa.json` and
  `mapa.html` deterministically (nothing when a check fails); the «nuestro»
  layer comes from the hypotheses' `frontier_cells` and their experiments.
  `stale` lists papers without a current extraction, extractions of an older
  taxonomy and marked cells a paper now covers; `cell M1:fila|col` prints one
  cell's context as JSON (the app seeds a chat with it); `taxonomy`,
  `save-extraction`, `summary` and `sample` are the skill's steps. The only
  script that needs **PyYAML** (`pip install pyyaml`).
- `scripts/papers/cite_text.py` — the verbatim text behind one `P-XXXX <locator>` citation, through the fresh-verifier's own resolver (JSON; `send: never` papers give no text), so an interface can show exactly what a hypothesis cites.
- `scripts/traces/session_capture.py` — vault `SessionEnd` hook: a Claude Code session that wrote research notes (`Hipotesis/`, `Experimentos/`, `Claims/`, …) or did literature work on a project (wrote `Estado-del-arte.md`, `_busquedas/`, `_vigilancia/`, `Notas de proyecto/`, or ran `lit_search.py`, `ingest_paper.py`, `check_sota.py`, `lit_watch.py`, … on it) has its transcript — and its subagents' transcripts, when Claude Code keeps them — kept once in the first project it touched (`Projects/<slug>/_trazas-agente/cli/`; the other projects' notebook entries point at that copy), with secrets redacted first, logged in the notebook with the notes it touched, and committed alone. `KAIRO_CAPTURE_TRANSCRIPTS=off` turns capture off. A state-of-the-art map can be followed back to each facet summary and the prompt that asked for it.
- `scripts/manuscript/manuscript.py` — the paper a `teorico` project is organised around from day one: `init` (outline with per-section `depends_on` + a skeleton of marked placeholders), `bind`, `coverage` (which section is backed and what each dependency lacks → `coverage-<thread>.md`) and `write-section`, which refuses a section whose dependencies have not passed their gate.
- `scripts/ledger/hypothesis_status.py` — update-confidence's status writer, the only code that changes a hypothesis's `status`. `propose` computes the edge the state table allows now (adjudicating experiments from `evidence_gate.py`, two combined with `combine_effects.py`; `apoyada` conditional on the fresh verifier); `apply` writes one table edge with its `history` entry; `discard` is the researcher's terminal `descartada` (refused in agent sessions). `review.py` holds the researcher's other decisions (mark reviewed, acknowledge verifier findings).
- `scripts/ledger/similar_work.py` — prior work that overlaps a plan
  (`--hypothesis`, `--cells`, `--metric`, `--keywords`): the project's
  experiments with status and verdict, hypotheses in the same frontier cells or
  with similar claims, and `_digest.md` discards. Similarity is lexical (shared
  words) plus frontier cells, and it says so. `preregister-experiment` runs it
  before designing.
- `scripts/ledger/next_steps.py` — what progress has left pending in a project,
  each item with a kind, a severity and the action that resolves it: completed
  confirmatory experiments never adjudicated, hub fields still `<value>`, open
  hypotheses without the worth fields, a stale frontier map, huecos no
  hypothesis attacks. `--json` for the interface's project page.
- `scripts/report/check_mermaid.py` — a light structural lint of the ```` ```mermaid ```` blocks in a note (known diagram type on the first line, flowchart direction, balanced brackets and quotes, unquoted parentheses in a label, empty or unclosed block), so a broken diagram is reported before the note is saved. Exit 0 ok · 2 a diagram has a problem. `check_review.py` runs it on every review and explanation.
- `scripts/papers/check_review.py` — checks a didactic review or explanation before it is saved: every quote letter for letter, every `[P-XXXX §loc]` against the note, every `[H-/E-/C-XXXX §heading]` against the project's own notes (whose current status it lists), diagrams linted, citations inside a diagram flagged; `--papers` restricts the sources, `--mode proyecto` lists the project notes an explanation may read.
- `scripts/report/build_report.py` — a shareable project report from an explicit allow-list (sections, hypotheses, experiments; the default is empty). Deterministic: it copies the selected notes' own claim / prediction / result fields, drops template placeholders, never includes a `send: never` note, and reuses `ai_disclosure.py` for the AI-use section. Before writing, it blocks any unselected H-/E-/C- id, the id or title of any `send: never` note, and what `check_bundle.py` blocks (plus any vault-relative path). Writes `Informes/informe-<date>.md` + a self-contained printable `.html`; `--dry-run` previews.
- `scripts/code_repo/repo_guard.py` / `repo_setup.py` — an applied project's code repository: created or linked outside the vault, with a `pre-push` guard that blocks everything `check_bundle.py` blocks, text sharing 12-word fragments with any vault note (a hashes-only fingerprint index per vault, outside both repos, rebuilt when stale), a remote pointing at the vault, and a remote whose visibility differs from the hub. Overrides are per file content, researcher-only, logged; secrets are never overridable.
- `scripts/bitacora/` — the per-project lab notebook:
  - `action_log.py` — `Projects/<slug>/Bitacora/acciones.jsonl`, one line per
    action (job started / finished / cancelled, run approved or rejected, an
    automation switch changed, a commit). Append-only and hash-chained with the
    same rules as the trace index (`verify --git` anchors it to history). A
    human decision records its `reason`, or `null` when none was given — never
    an invented one. `render` writes the daily page `Bitacora/YYYY-MM-DD.md`
    (*Hecho*, *Decidido (y por qué)*, and a *Notas* section that is yours and
    is never rewritten).
  - `commit_hook.py` — vault `PostToolUse` hook on `Bash` / `PowerShell`: after
    a `git commit`, logs it in every project it touched (a `Papers/` note counts
    for the projects in its `projects:`), so work done from a plain Claude Code
    session lands in the notebook too.

---

## Vault conventions the skills assume

Kairo's skills are opinionated: they encode one research method, not a set of
generic helpers. They expect a vault laid out like this:

```
Papers/                     P-XXXX <short title>.md   — shared paper library
Tools/P-XXXX/<method>/      TOOL.md + extracted tool  — shared tool library (paper-to-tool; created on first use)
Projects/<slug>/
  _hub.md                   PROJ-XXX project hub
  Hipotesis/                H-XXXX <slug>.md
  Claims/                   C-XXXX.md  (lemmas, intermediate results, rungs, lineage; created on first use)
  Experimentos/             E-XXXX.md  (+ logs/)
  Evolucion/                EVO-XXXX.md (evolve-program preregistrations; created on first use)
  Producto/                 ADR-XXX.md, F-XXX.md (tasks)
  Manuscritos/              manuscript-<paper_thread>.md (assemble-manuscript; created on first use)
  Estado-del-arte.md        the state-of-the-art map
  _digest.md                derived hypothesis table
  _ledger.md                derived dependency ledger (build_graph.py)
```

**ID schemes:** `P-` papers, `H-` hypotheses, `E-` experiments, `C-` claims,
`EVO-` evolution runs, `PROJ-` projects, `ADR-` decisions, `F-` tasks (each
zero-padded, vault-wide, max-existing + 1).

**Hypothesis status enum** — the skills use exactly these values (Spanish, as
in the original vault) and no others:

```
propuesta | en_cola | preregistrada | en_experimento | apoyada | refutada | inconclusa | evidencia_mixta | descartada
```

**Claim status enum** (`Claims/` only, written only by `claim_status.py`):

```
pendiente | probado | fallido | refutado
```

**Experiment roles** (docs/v3-interfaces.md §1d): `role: confirmatory |
exploratory`, `rung: 0–3`. Only confirmatory experiments move a hypothesis's
status.

**Do-not-send notes.** Any vault note can carry `send: never` in its
frontmatter. Its content (and, for external APIs, its metadata) never reaches
the model or a third-party service: every Kairo skill and agent that reads the
vault skips it explicitly, the citation scripts never look it up, the
fresh-verifier's packet builder refuses it, the AI-use disclosure lists it by
id only, `check_bundle.py` blocks it inside a transfer bundle, and the vault's
`send_guard` PreToolUse hook (`scripts/security/send_guard.py`, run by the
plugin's own hooks — nothing to copy into the vault) refuses `Read`, content-mode `Grep`, shell commands
naming it, and Smart Connections `get_note` on it. File names and titles can
still surface in listings — give a sensitive note a neutral file name. List
flagged notes with `python scripts/security/send_guard.py list <vault>`.

**Model-written reading notes.** A `Papers/` note contains only verbatim
source (`## Referencia`, `## Resumen`, `## Texto completo`). Any
model-written summary of a paper lives in `Papers/_notas/<P-id>.md`, marked
`escrito_por: modelo` / `citable: false`, as a reading aid for the researcher.
No model reads it: the same `send_guard` hook refuses a `Read`, a
content-mode `Grep` whose scope holds one (narrow the path, or pass
`glob: "!**/_notas/**"`), a shell command naming `_notas`, and `get_note` on
one — for the main session and every subagent alike (`facet-summarizer`
included). The fresh-verifier packet builder and its locator resolver skip
the directory in code.

If you want a running example of the layout, create a project with
`kairo:create-project` and let it scaffold one.

---

## paper-to-tool — when it triggers, and when it doesn't

When an experiment must reproduce a specific paper's method, the old default
was for Claude to reimplement it from the paper's text. That is how this
plugin's own reference vault lost an experiment: the reimplemented grokking
transformer had LayerNorm and a tied unembedding that the paper's code never
had, and the control could not reproduce the paper's result. `paper-to-tool`
extracts the method from the paper's own code instead, and proves the
extraction computes what that code computes. It is inspired by Paper2Agent
(Miao et al., *Nature* 2026), but deliberately narrow: one paper, one method,
one tool, shared across every project in the vault, never "agentify every
paper".

**It runs only when:**

- the researcher asks for it ("extract <method> from P-XXXX's code"), or
- `preregister-experiment` step 3f **offers** it (the design reproduces a
  paper's method, the paper has `code_repo:`, no tool exists yet), with a
  time/cost estimate, **and the researcher says yes**.

**It never runs:** at ingestion (`create-project` only *records* `code_repo:`),
in the background or on a schedule, for "the whole paper", or before the
researcher has approved the exact commands (a `crítico` gate: repo, pinned
commit, sandbox, isolation level, network use, exact argv).

**What preregistration does with it (step 3f):**

| Situation | What happens |
|---|---|
| `validated` tool in `Tools/` | used as is; path + `validation_hash` frozen in `environment.tools`; its exact spec copied into `## Variables`; an undeclared departure from it is `crítico` |
| `code_repo:` but no tool | `paper-to-tool` offered with an estimate; never run silently |
| no code / tool `rejected` / offer declined | reimplemented from the text as before, `method_provenance: reimplemented_from_text`, flagged `importante`: "método reimplementado desde el texto, no validado contra el código original" |

`run-experiment` re-verifies every tool hash in pre-flight, the same way it
checks dependency and dataset hashes.

**Isolation, honestly.** With Docker available, the paper's code runs in a
container with `--network none` and only the sandbox mounted. Without it,
`sandbox_guard.py` enforces location, approved-argv-only, no vault paths and
no credentials, but it is not an OS sandbox: the process could read your
files, and your approval is the real control. The sandbox defaults to
`~/.kairo-sandbox/` (`KAIRO_SANDBOX` overrides it); only the small frozen
result is copied into the vault. **No local GPU?** A GPU-only reference is
never faked on CPU: `paper-to-tool` looks for a CPU-sized reference, or builds
a Kaggle transfer bundle under `run-experiment`'s no-vault-remote rule.

---

## Full-trace index and pitfall audit

Every experiment run attempt — completed, crashed, aborted, retried, never
launched, exploratory rungs and pilots — is recorded by `run-experiment` in
`Projects/<slug>/Experimentos/trazas/index.jsonl`
(`scripts/traces/trace_index.py`). The index is append-only and hash-chained:
`verify` detects any edited, deleted or reordered line, and a correction is a
new entry that references the old one.

Before any evidence-based status change, `update-confidence` runs the
`pitfall-audit` skill (`scripts/audit/pitfall_audit.py`) on every adjudicating
experiment. It checks the four pitfalls of Luo, Kasirzadeh & Shah (NeurIPS 2025
AI4Science, arXiv:2509.08713) — benchmark, leakage, metric, post-hoc selection —
against the frozen preregistration and the trace. A `crítico` finding blocks the
transition and sets `needs_human_review: true` on the hypothesis; it never
changes `status` (`update-confidence` remains the only writer). Without
`--apply` it is a dry run, for auditing past experiments.

---

## What leaves your machine

Everything a skill reads goes to the Claude model you run it with. Beyond
that, the literature search, watch, ingestion and citation checks send their
**queries** to the public APIs (arXiv, Semantic Scholar, OpenAlex, Crossref,
OpenReview): the facet terms are written from your project's purpose, so they
say what you work on, though never a note's text. Paper identifiers (DOI,
arXiv id, title) go to the same services when a paper is ingested or
checked. `send: never` notes are never looked up. Two opt-in paths send more
to DeepInfra: the second critic (v2) sends a hypothesis's claim and test
sketch, and `cross_verify.py` sends a map section's verification packet — the
map's sentences **and the verbatim text and abstracts of the papers they
cite** — see its section below.

What stays on your machine but deserves knowing: session capture commits each
research session's transcript into the vault (see `session_capture.py`).
Secrets are replaced by «redactado» first — values of environment variables
named …KEY / TOKEN / SECRET / PASSWORD / PASS / AUTH / CREDENTIAL…, `sk-` /
`ghp_` / `github_pat_` / `AKIA` / `xox` tokens, Bearer tokens, `api_key=` /
`token=` values and PEM private keys — which is a heuristic, and the
transcript still holds the paper text subagents read: the vault is never
pushed, and `KAIRO_CAPTURE_TRANSCRIPTS=off` turns capture off. Smart
Connections search results are not filtered and can show the titles of
`send: never` notes; keep such notes out of its index if their titles are
private.

### Datos sensibles

A dataset registered `sensitive: true` in `Projects/<slug>/Datos/registro.json`,
and every project's `Avisos/` folder, are kept away from every agent by
`scripts/security/data_guard.py`, run by the pre-tool hook. Its limits:

- It acts only when the hook finds a vault (the session folder, its `vault/`
  subfolder or `$KAIRO_VAULT`). En las sesiones de Claude Code abiertas en el
  repositorio de código (fuera del vault), define KAIRO_VAULT con la ruta del
  vault para que el guardia de datos actúe.
- A git-tracked copy of a sensitive dataset inside the code repository is not
  covered: the guard protects the registered path, not copies of it. Keep
  sensitive data out of the code repository.
- It is best effort against the shell: a program can open a path that no
  command line shows.

### Measurement studies: tools for each phase

- **Start light.** A `medicion` project defaults to `sota_map: diferido`:
  create-project runs only a focused novelty check (`Novedad.md`, verified)
  and stops before the state-of-the-art map; «construye el estado del arte»
  runs it later. The project gets an ethics plan, `Etica.md`, from
  `templates/ethics-plan-template.md`.
- **Environment.** `python scripts/study/doctor.py --vault V --project P
  [--json]` checks, without reading any data, that registered datasets lie
  outside the vault, git trees and synced folders (OneDrive, Dropbox, Google
  Drive, iCloud), that their volume is encrypted, that the GitHub token file is
  out of reach and that `GITHUB_TOKEN` / `GH_TOKEN` are not set (agent sessions
  inherit them), that `KAIRO_VAULT` is set, and disk space. Exit 4 = something
  critical.
- **Collection.** `scripts/collect/` (`kairo_collect` + `collect.py`): a
  standard-library GitHub REST client for collection scripts run by the
  interface's Recolecciones runner. It honours primary and secondary rate
  limits, uses ETags, splits searches past the 1000-result cap by `size:`
  ranges and extensions, keeps every raw response with its sha256 (`replay`
  rebuilds results offline), resumes from `state.sqlite`, writes
  `progress.json` (`phase, done, total, unit, waiting_rate_limit_until, eta_s,
  updated_at, collection_id`) and a `manifest.json` (snapshot dates, API
  version, queries, shard plan). `collect.py count` gives pilot counts without
  downloading items. The token is read from `KAIRO_GITHUB_TOKEN_FILE` (default
  `~/.kairo/github-token`), refused inside a git tree, a vault or a synced
  folder, and never written anywhere. Raw API JSON is not redacted unless
  `--redact-raw`.
- **Parsers on invented data.** `python scripts/security/fixtures_corpus.py
  --out DIR --seed N` writes a corpus of entirely fake files for SOPS, age
  (including the `mlkem768x25519` post-quantum recipient), Sealed Secrets,
  agenix and dotenvx, private-material variants, plaintext twins and
  near-misses, plus `truth.jsonl` (tool, format, algorithms, recipients,
  private material, pq, where the public key could be recovered from). Write
  and test parsers against it; use `debug_sample.py` only to see real formats.
- **Annotation samples.** `python scripts/security/draw_sample.py --vault V
  --project P --dataset NAME --n N --seed S --out <abs .jsonl>
  [--stratify-by COL --per-stratum K] [--filter COL=VAL]` draws a reproducible,
  redacted random or stratified sample (with `_stratum` / `_weight`) of a
  registered dataset for the interface's annotation panel. Unlike
  `debug_sample.py`, repository identity stays readable (`--pseudonymise-repos`
  to hide it) so the annotator can open the public repository.

**Three labels, all citable.** A number in the paper is *confirmatory* (frozen
plan before the data), a *declared deviation* (a dated amendment with its
reason), or *exploratory* (decided after seeing the data). None can pass for
another:

- **Amendments.** `freeze_plan.py amend --vault V --plan M-XXXX --by WHO
  --motivo "…" --datos-vistos si|no --from <change.json | edited plan>` appends
  an entry to the plan's `## Enmiendas` (append-only, one commit each, checked
  in git by the gate: an edited or removed entry fails it, and so does
  `datos_vistos: no` recorded after the data were registered).
  `plan_blocks.py efectivo` shows the effective blocks. `estimate.py` uses them
  and marks each touched estimate `desviacion: [{enmienda, datos_vistos}]`.
- **Exploratory questions.** Design `exploratoria` (`QE-XXXX`, plan `ME-XXXX`,
  folder `Exploratorias/`): no freeze, its data may be registered before it,
  gate = reproducible + classifiers + verifier + notices. The manuscript binds
  it only to a section whose title says «exploratorio/exploratory», and refuses
  a body that does not say it.
- **Notices gate.** The plan's `## Intervalos` may set `"avisos": "enviados"`
  (every notice sent, embargo still running is fine) instead of the default
  `"cerrados"`. Justified only when the paper reports aggregates only. It is a
  frozen block, so it changes only by amendment.

**Plans and estimates.**

- An estimand may name its units table (`"units": "repos"`). The question then
  maps tables to datasets (`units_dataset: {default: a, repos: b}`), and
  `estimate.py --units A --units-for repos=B`.
- `"variants": [{"id", "filter"}]` adds sensitivity analyses.
- New types `tabla` (cross-tab), `interseccion` (A∧B∧C plus every
  combination), `tendencia` (Cochran–Armitage) and `cuantiles`. `supervivencia`
  takes `"curve": true` (Kaplan–Meier steps, any step with fewer than 5 at risk
  suppressed). Plan-level `"families"` adjust `diferencia` p-values and
  intervals (Holm or Bonferroni).
- `estimate.py tabla-latex --json F --id X` prints a booktabs table, so numbers
  are never retyped.
- An un-amended plan's output is byte-identical to before.

**Data lineage and pipeline.**

- `scripts/ledger/lineage.py register-derived | show | verify` records
  `derived_from`, `script`, `commit` and `params` on a registry entry. When the
  units table has lineage, the gate's data-before-freeze rule applies to its
  roots (the raw collection), so a table re-derived after fixing a parser
  stays valid.
- `scripts/study/pipeline.py run | status` runs the stages of a
  `pipeline.toml` in the code repository (clean tree only, argv, no shell).
  Each stage's output is registered with lineage and the run is logged in
  `Datos/pipeline-runs.jsonl`. A stage's `<output>.log` is guarded like its
  data.

**Collection and parsers.**

- `Collection.fetch_history(repo, paths, max_bytes_budget=…)` makes a partial
  bare clone and keeps every historical version of the given paths that looks
  encrypted. Plaintext versions are classified and recorded by metadata only
  (`keep_plaintext=True` to keep them). It is resumable and works within a
  disk budget. The token goes through environment-only git config, never argv
  or disk.
- `manifest.json` / `manifest.md` give snapshot dates, per-query times,
  coverage per shard and truncated shards, ready for a Methodology section.
- `kairo_collect.parsereport.ParseReport`: parsers report ok / fail (with a
  value-free structural skeleton) / unknown per file. `parse_summary.py` gives
  coverage by tool, format and error class.
  `debug_sample.py --from-report NAME --error-class C` samples only the files
  that failed that way. Register the parse report as a sensitive dataset: it
  holds real paths.
- `kairo_collect.sensitive`: HMAC fingerprints with a salt read from
  `KAIRO_FINGERPRINT_SALT_FILE`. Matching a found private key to a public one
  needs an explicit `DerivationOptIn(fn, decision=…)` that records the ethical
  decision; `scrub()` lets only fingerprints out.
- `repo_flags` / `demo_score` give fork, archived, template, owner type, and
  tutorial/demo signals as a score with reasons. It is never a decision:
  validate it as a classifier.

**Validation, figures and numbers.**

- `agreement.py validate … --weights-from <muestra.jsonl>` gives weighted
  precision and recall for stratified validation samples (rare positives):
  stratified ratio estimator with a Korn–Graubard effective-size Wilson
  interval. The study gate recomputes it with the same weights file.
  `score_buckets.py` adds a score bucket to stratify on.
- `scripts/manuscript/figures.py register | check | list | extract-json`:
  figures (pdf/png) tied to the sha256 of their question's `estimate-json`. A
  figure whose source changed is `obsoleta`.
- `numbers_check.py`: every number in a section bound to a question must come
  from its estimate-json or plan. Untraced numbers in a results section exit 4.
  Exceptions go in `Manuscritos/numeros-permitidos.txt` with a reason.

**Manuscript for security venues.**

- Paper-specific sections: `manuscript.py sections --from f.json` (or
  `init --sections`), with subsections, `placement: front | body | appendix`
  and `budget_pages`.
- `export` writes the abstract, registered figures (`[[figura F-001]]`,
  `[[ref F-001]]`), wide tables (`table*`), generated tables
  (`[[tabla-latex <file>]]` from `Manuscritos/tablas/`), and appendices after
  the bibliography. `--anonymous` gives acmart `review,anonymous` and no
  authors.
- `pages` reports pages per section.
- `export --to-latex-source` makes the LaTeX the source of truth: later
  exports refuse to overwrite it without `--force`. `sync-check` verifies that
  numbers, citations and figures in `main.tex` still match the vault.
- `check-venue` checks:
  - anonymity (hub `authors:` / `autores:`, `anonimato.txt`);
  - the page limit;
  - the appendices the venue requires;
  - the AI-use disclosure.
- Grey literature exports as `@misc` with an access date.
- USENIX needs `usenix-2020-09.sty` copied next to `main.tex`.

**Notices, ethics and open science.**

- `scripts/study/notices.py template | draft | vendor` drafts notices by
  mail-merge from a findings dataset, so no model sees recipients or findings.
  `draft` and `vendor` are the researcher's commands: they refuse inside agent
  sessions, write to a folder outside the vault, and add pending `AV-NNN`
  entries. Nothing is ever sent automatically. Templates live in
  `Plantillas-avisos/`, which an agent may help write; `Avisos/` stays
  guarded.
- `scripts/code_repo/no_decrypt_check.py --repo R` finds decryption calls
  (sops/age/kubeseal/dotenvx/agenix/git-crypt and libraries) in the code
  repository. repo-steward runs it when the hub says `no_descifrar: true`.
- `scripts/study/artifact.py build | check` packages the code, the plans with
  their amendments, the aggregates and the registered figures for the
  open-science artifact, then scans for leaks: dataset files, secrets,
  repository URLs and, with `--anonymous`, author names.

**Literature.**

- lit-watch also guards open study questions: the novelty-judge asks whether
  a new abstract measures the same quantity in an overlapping population.
- `ingest_paper.py add --url … --doc --tool NAME` and
  `docs_corpus.py refresh | list` keep a versioned corpus of tool
  documentation (`source_type: documentacion`). Old versions are kept in
  `Papers/_fuentes/<id>/historial/`.

---

## Optional companion: Smart Connections (semantic vault search)

`create-project` (related-project detection) and `hypothesis-cycle` (semantic
dedup of new claims against existing ones) can use a
[Smart Connections](https://github.com/brianpetro/obsidian-smart-connections)
MCP server for similarity search across notes already in your vault. This is
**optional**. When the MCP tools are not available, both skills fall back to a
manual read and say so in their output — they never silently skip the check.
Set up the MCP server separately and point it at your vault; it is not bundled
with this plugin.

**Most common reason it is "not available": the session's root directory.**
Claude Code reads a project's `.mcp.json` only from the directory it was started
in, so start vault work from the vault root (`cd <vault> && claude`). The
plugin's hooks (`send_guard` included) no longer depend on this: they find the
vault from the session folder, its `vault/` subfolder or `$KAIRO_VAULT`. To have
the MCP server from another root too, register it there at local scope (never
committed): `claude mcp add smart-connections --scope local -e VAULT_PATH=<vault>
-- node <path>/dist/index.js`. It takes effect in the next session; check with
`/mcp`.

---

## Optional companion: Zotero (reference manager)

`create-project` step 6 writes each `Papers/` note mechanically
(`ingest_paper.py`), then — when Zotero is running — adds the same fetched
metadata to your Zotero library and records its Better BibTeX key in the note
(`zotero_key`). This is **optional**: when Zotero is unreachable, ingestion
says so once and goes on, and `scripts/papers/export_bib.py` exports BibTeX /
CSL-JSON from the vault itself, so nothing depends on Zotero.

**Setup (one-time, in the Zotero desktop app — this plugin has no installer for
it):**

1. Install [Zotero](https://www.zotero.org/download/) (7 or later; write
   support needs **Zotero 10+** — check `Help → About Zotero`).
2. Install [Better BibTeX](https://retorque.re/zotero-better-bibtex/) (stable
   citation keys + a scriptable JSON-RPC endpoint): download the latest `.xpi`
   from its [releases page](https://github.com/retorquere/zotero-better-bibtex/releases),
   then in Zotero: `Tools → Plugins` → gear icon → *Install Plugin From File…*
   → pick the `.xpi` → restart if asked. Auto-updates itself after that.
3. Enable the local API: `Zotero → Settings → Advanced` → check **"Allow other
   applications on this computer to communicate with Zotero"**. This gates both
   the endpoints below; without it they 403.
4. Leave Zotero running while running Kairo skills that ingest papers.

**How the skill talks to Zotero** (no separate library/SDK — plain HTTP, all on
`localhost`, nothing installed by this plugin):

| Purpose | Call |
|---|---|
| Create the item | `POST http://127.0.0.1:23119/connector/saveItems` — the same unauthenticated endpoint the official browser connector uses; no API key needed locally. |
| Dedup / look up an existing item by DOI or arXiv id | Better BibTeX `item.search` via `POST http://127.0.0.1:23119/better-bibtex/json-rpc` |
| Stable citation key for the new item | Better BibTeX `item.citationkey` (same JSON-RPC endpoint) |
| Clean bibliographic fields for the note | Better BibTeX `item.export` with format `CSL-JSON` (same endpoint) |

The newer read/write `/api/...` local endpoint (Zotero 10+, needs a
`Zotero-API-Key` obtained via `POST /api/local/authorize`) exists but was
inconsistently available across recent Zotero point releases in testing — the
skill does not depend on it. If Better BibTeX itself is the piece that's down
(installed but its JSON-RPC unreachable), ingestion still creates the Zotero
item via `/connector/saveItems` and falls back to Zotero's own item fields for
the note, flagging that the citation key is Zotero's raw item key instead of a
Better BibTeX key.

The Obsidian-side [Zotero Integration](https://github.com/community-archive/obsidian-zotero-integration)
plugin (`obsidian-zotero-desktop-connector`) is installed alongside this for
*your* manual use inside Obsidian (insert citations, pull in PDF annotations,
etc.) — the skill automation above talks to Zotero directly and does not
depend on that plugin or drive it.

---

## Optional companion: DeepInfra (second critic, v2 dual-critic mode)

`hypothesis-cycle`'s v2 mode adds a second, independent critic — the
`second-critic` subagent — on Checks 3/4, by calling an open-weight model
hosted on [DeepInfra](https://deepinfra.com/). This is **entirely optional**.
v1 (default, single-critic) needs none of this. Without a key configured, v2
is simply unavailable and `hypothesis-cycle` runs v1.

This is the **one** paid, non-Anthropic dependency in this plugin. Set it up
only if you want the independence check; nothing else in Kairo needs it.

**Privacy: v2 sends unpublished work to a third party.** Each v2 check sends
the candidate hypothesis's claim and test sketch — unpublished research ideas —
to DeepInfra, outside Anthropic and outside your machine, under DeepInfra's own
terms and retention policy. A package that includes content from a
`send: never` note is never sent (v2 is skipped for it), but anything else in
the claim is. Keep v1 for ideas you would not show a third-party API.

**Setup:**

1. Create a [DeepInfra](https://deepinfra.com/) account and an API key.
2. Set it as an environment variable named **`DEEPINFRA_TOKEN`** — deliberately
   not `ANTHROPIC_*` anything; this key authenticates to a separate, small-cost
   service, for this one purpose only. Keep it out of the vault and out of git.
3. That's it — no local server, no install. `second-critic` calls DeepInfra's
   OpenAI-compatible endpoint directly over HTTPS.

**Models and pricing** (checked against deepinfra.com on 2026-09-14 — DeepInfra's
catalog and prices move; re-verify before trusting these for real spend):

| Tier | Model | Price / 1M tokens (in / out) | Used when |
|---|---|---|---|
| `default` | `deepseek-ai/DeepSeek-V4-Flash` | $0.09 / $0.18 | routine candidates |
| `high_stakes` | `deepseek-ai/DeepSeek-V4-Pro` | $1.30 / $2.60 | `linea_publicacion: true`, or manually flagged |

A typical Check-3/Check-4 comparison is a few hundred to low-thousands of
tokens each way — cents per candidate at the default tier, still cents (not
dollars) even at the high-stakes tier for a single check.

**Cost and independence tracking:** every comparison is logged via
`scripts/second_critic/agreement_log.py` (see "Templates & scripts" above) to
a file in *your vault*, not this plugin — run its `summary` subcommand any
time to see the running agreement rate and cumulative spend. Watch for the
high-agreement warning: if the second critic agrees with the primary almost
every time over a real sample, it likely isn't adding independent signal, and
that's worth investigating (prompt leakage, too weak a model, or a checklist
that leaves no real judgement call) rather than trusting the mode by default.

**The map, checked by another family too.** With the second critic on,
`scripts/second_critic/cross_verify.py` sends each state-of-the-art section's
verification packet — the same file the `fresh-verifier` read — to DeepSeek
with the fresh-verifier's error checklist, and reports its verdict, the cost
from the API's own token counts, and whether it agrees with the
fresh-verifier (`--dry-run` estimates the cost and sends nothing). It is
offered in `create-project` step 7, never run on its own; the packets (the
map's sentences and the cited papers' text, never a `send: never` paper)
leave your machine for DeepInfra.

**Not the same as `fresh-verifier`.** `second-critic` (this section) buys
*model-family* independence on test-design judgement, opt-in. `fresh-verifier`
buys *context* independence — a fresh Claude instance that sees only the
artifact — on concrete errors, always on, subscription only. They catch
different failures and both stay.

---

## Optional companion: OpenAlex API key (citation resolution)

`scripts/citations/resolve_refs.py` and `retraction_sweep.py` use
[OpenAlex](https://openalex.org/) as their primary source. OpenAlex has asked
for an API key on every request since 2026-02-13, but **keyless requests still
work on a small budget** (checked 2026-09-24): single-work lookups by DOI or id
are free either way; list/search calls (the title-search fallback) cost $0.001
each against a daily budget of **$0.10 keyless** vs **$1 with a free key**.
A handful of papers resolve fine without a key; for a whole vault, a sweep, or
a manuscript gate, set one up so a spent budget doesn't turn papers into
`unresolved` ("OpenAlex unreachable"). Without a key, `lit_search.py run`
reads only the top `per_query` of each OpenAlex query (with one, a query of
up to `max_per_query` results is read whole) and prints `openalex_list_calls`.

**Setup:**

1. Create a free account at [openalex.org](https://openalex.org/) and copy your
   key from **<https://openalex.org/settings/api>**.
2. Set it as an environment variable named **`OPENALEX_API_KEY`** in the
   environment that runs Claude Code (shell profile, or the `env` block of a
   settings file). The scripts send it as the `api_key` query parameter and
   never print it (it is redacted from every error message).
3. **Never commit it** — keep it out of the vault, out of this repo, and out of
   any note.

---

## Optional companion: Semantic Scholar API key (literature search)

`literature-search` (`lit_search.py`), `lit-watch`, `paper_card.py` and the
citation resolver's fallback query [Semantic Scholar](https://www.semanticscholar.org/).
Keyless requests share one public rate pool and often come back `HTTP 429`
even at one request per second (seen live on 2026-10-05); the run records
those queries as lost (degraded coverage). A free key removes most of those
failures.

**Setup:**

1. Request a free key with the form linked at
   <https://www.semanticscholar.org/product/api> (approval by email, usually a
   day or two).
2. Set it as an environment variable named **`SEMANTIC_SCHOLAR_API_KEY`** in
   the environment that starts Claude Code — so the scripts it runs inherit
   it. Pick one:
   - **Windows (recommended):** a user environment variable, outside any repo:
     `setx SEMANTIC_SCHOLAR_API_KEY "<your key>"` in a terminal, then close
     every terminal and start Claude Code again from a new one (`setx` does
     not change terminals that are already open). Check with
     `echo $env:SEMANTIC_SCHOLAR_API_KEY` (PowerShell) or
     `echo $SEMANTIC_SCHOLAR_API_KEY` (Git Bash).
   - **macOS / Linux:** `export SEMANTIC_SCHOLAR_API_KEY="<your key>"` in your
     shell profile (`~/.zshrc`, `~/.bashrc`), then open a new terminal.
   - **Claude Code user settings:** an `"env": {"SEMANTIC_SCHOLAR_API_KEY":
     "<your key>"}` block in `~/.claude/settings.json` (your user file, not a
     project's). Don't put it in a vault's or repo's `.claude/settings.json`.
3. **Never commit it** — keep it out of the vault, out of this repo, and out of
   any note. The scripts send it only as the `x-api-key` header and never
   print it.

---

## Local development

```
claude --plugin-dir .          # load this repo as a plugin for one session
claude plugin validate .       # check the manifest and component paths
/reload-plugins                # pick up edits without restarting
python -m pytest -q            # script tests (standard library + pytest; PyYAML for scripts/frontier)
python -m ruff check .         # lint (rules in ruff.toml)
KAIRO_LIVE_TESTS=1 python -m pytest scripts/quality/test_live_contracts.py   # the real APIs still parse
```

CI (`.github/workflows/ci.yml`) runs the same lint and tests on Linux and
Windows, on Python 3.11 (the oldest supported) and 3.13, and validates the plugin manifest, on every push to `main` and every
pull request. Every test there is offline, with invented records; the live
contract tests (off by default, free endpoints only, no identifier written in
the repo) are what tells you a source changed its answers — run them before a
release.

**Research content never goes in this repo.** This repository is public and
holds only the plugin: skills, agents, scripts, templates and their synthetic
test fixtures. Audits, evaluations, and any file that quotes a project's
claims, hypothesis text, experiment results, or paper text (abstracts,
excerpts, `## Texto completo`) live **in the vault only**, e.g.
`vault/Audits/`. That includes audits of the plugin's behaviour on a real
vault. Tests use invented ids and text, never content copied from a vault.

---

## Licensing

**Suggested license: MIT** (see [`LICENSE`](./LICENSE)). This is a suggested
default, not a considered legal decision — it is the common choice for Claude
Code plugins and the code here is small and utility-grade. If you would prefer
a license with an explicit patent grant (Apache-2.0), a copyleft license, or a
content license for the prose-heavy skill text (e.g. CC-BY-4.0), change
`LICENSE` and the `license` fields in `.claude-plugin/plugin.json` and
`.claude-plugin/marketplace.json` before relying on it.
