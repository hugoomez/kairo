---
name: update-confidence
description: Use when a hypothesis's status must change — a prereg was frozen, a run started, or a valid experiment produced a verdict — and the change plus its bookkeeping (history entry, _digest.md, Estado-del-arte.md) must be applied consistently. The single writer of hypothesis `status` after `propuesta`.
---

# Update Confidence

> **Profile.** Before anything else run `python "${CLAUDE_PLUGIN_ROOT}/scripts/models/kairo_profile.py" check update-confidence`; exit 3 means the `literatura` profile is active (`KAIRO_PROFILE`): give the researcher its one-line message and stop.

## Overview

This skill owns every hypothesis `status` transition after a hypothesis is first
proposed. It implements **exactly** the state machine below — **no other states,
no other transitions**. Other skills (`preregister-experiment`, `run-experiment`,
`hypothesis-cycle`) reach it through the triggers in **Callers** below; they never
edit hypothesis `status` themselves. (Initial creation of a note at
`status: propuesta` — by `hypothesis-cycle`, `create-project`, or
`spawn-hypothesis` — is not a transition and is not owned here.)

Encoded rules:

- Kairo principle 2 — a hypothesis reaches **`apoyada` only after a second
  independent valid experiment** also supports the threshold.
- **Never average two disagreeing experiments into a forced clean verdict.**
  Disagreement → `evidencia_mixta`.
- Evidence is **combined by a versioned script**, never by eyeballing.
- **No transition to `apoyada` without a fresh verification** that found no
  errors — see "Fresh-verification gate before `apoyada`". The verifier can
  only block; it never moves `status` anywhere.
- **No evidence transition before the pitfall audit** (benchmark, leakage,
  metric, selection) has run on every adjudicating experiment. A `crítico`
  finding blocks the transition and sets `needs_human_review: true`. Like the
  verifier, the audit only blocks and never moves `status`. See "Pitfall audit
  before any evidence edge".

## When to use

Always invoked by a **Caller** (see that section for the exact trigger + payload):

- `preregister-experiment` froze a prereg (trigger `prereg frozen`) →
  `propuesta → preregistrada`.
- `run-experiment` started a run (trigger `preregistrada → en_experimento`) →
  `preregistrada → en_experimento`.
- `run-experiment` recorded a **valid** verdict (trigger `evidence result`) →
  resolve the `en_experimento` edges.
- `hypothesis-cycle` overflowed / a queue was drained (triggers `budget
  overflow` / `budget freed`) → `propuesta ↔ en_cola`.

**Every status write goes through this skill's writer,
`scripts/ledger/hypothesis_status.py`. It is the only code that changes a
hypothesis's `status`; never edit `status` or `history` by hand.**
- `propose --vault <v> --hypothesis H-XXXX` computes, read-only, the edge the
  state table below allows now:
  - the adjudicating experiments come from `evidence_gate.py gather`;
  - two experiments are combined with `combine_effects.py`;
  - a `needs_verifier: true` proposal (into `apoyada`) still needs the
    fresh-verification gate further down;
  - it runs the pitfall audit (dry run) on every experiment about to be
    adjudicated. A crítico finding means no edge, with the findings in
    `reason` / `audit`. Still run the audit with `--apply` as the
    pitfall-audit section says, so `needs_human_review` is recorded.
  Start every evidence trigger with it, and apply exactly the edge it
  proposes. If it proposes none, change nothing and report its `reason`.
- `apply --to <status> --by <you> --evidence "<why>" [--experiments …]
  [--combination "<line>"]` writes the edge. It refuses any pair not in the
  table, and `apoyada` unless the governing verification is `no_errors_found`.
- `descartada` (from `propuesta` / `en_cola`) is a **terminal** state set only
  by an explicit discard from the researcher, through the writer's `discard`:
  the interface or `review.py discard`. Both refuse inside agent sessions and
  need a reason. Never propose or write `descartada` from this skill.

**When not to use:** changing a terminal verdict (`apoyada` / `refutada` /
`inconclusa` / `evidencia_mixta` / `descartada` have no outgoing edges — pursue the question with
a new child hypothesis instead); anything an invalid experiment produced (invalid
experiments never move the state).

## The state machine — exact

| From | To | Trigger |
|---|---|---|
| `propuesta` | `en_cola` | parked for budget (generation-order queue) |
| `en_cola` | `propuesta` | dequeued when budget frees |
| `propuesta` / `en_cola` | `descartada` | **the researcher's explicit discard** (terminal), via `hypothesis_status.py discard`; never an evidence edge, never written by an agent |
| `propuesta` | `preregistrada` | a prereg `E-XXXX` was frozen for it |
| `preregistrada` | `en_experimento` | its experiment run started |
| `en_experimento` | `refutada` | **one** valid experiment's verdict is `refutada`. **If `linea_publicacion: true`**, a refutation also needs replication — the first refuting run stays `en_experimento` (pending), a second independent valid refuting run makes it `refutada`. |
| `en_experimento` | `en_experimento` | **first** valid experiment's verdict is `apoyada` — stays here, replication pending; add a `history` entry noting the first support |
| `en_experimento` | `en_experimento` | **replication frozen** (trigger `prereg frozen` for a hypothesis already `en_experimento`). Write it only as `hypothesis_status.py apply --to en_experimento --replication-frozen E-XXXX`. That links the experiment and records `replication_frozen: [E-XXXX]`; **never `experiments:`**, which names adjudicated evidence. A replication listed there would be skipped when its result arrives. No status change. |
| `en_experimento` | `apoyada` | a **second independent** valid experiment's verdict is also `apoyada` and the combination is consistent |
| `en_experimento` | `evidencia_mixta` | two valid experiments disagree — opposing verdicts, or the combination script flags `conflicting` / `heterogeneous` / `borderline` (see the k = 2 heterogeneity caution) |
| `en_experimento` | `inconclusa` | the available valid experiments neither clearly support nor refute |

No transition fires more than once per invocation. Refuse any pair not in this
table.

## Inputs

- The hypothesis note (`Projects/<slug>/Hipotesis/H-XXXX.md`) — its `status`,
  `linea_publicacion`, `linked_experiment(s)` (adjudicating experiments only;
  `collateral_evidence` is not an evidence input).
- The triggering event, and for evidence edges the relevant `E-XXXX` note(s) with
  `experiment_validity` and, from `## Resultado`, each verdict + effect estimate +
  CI (or SE).

If the target note has `send: never`, stop and tell the researcher: this skill
must read the note to act on it, and the note is marked not-to-send. Don't work
around the `send_guard` hook.

## Exploratory experiments never move status — enforced by script

Contract `docs/v3-interfaces.md` §1d: an experiment is `role: confirmatory` or
`role: exploratory` (simplification-ladder rungs, `rung: 0–2`; program
evolution). **This skill never moves a hypothesis's status on an exploratory
experiment** — and that is checked mechanically, not by reading prose:

1. **Every trigger that carries an experiment id** (`prereg frozen`,
   `preregistrada → en_experimento`, `evidence result`) starts with
   ```
   python ${CLAUDE_PLUGIN_ROOT}/scripts/analysis/evidence_gate.py check --experiment <E-XXXX.md>
   ```
   **Any exit other than `0` → refuse the trigger** (`3` = refused, `1` = the
   note could not be read — never "continue anyway"): no status change, no
   `linked_experiment` append, no `history`, no digest. Tell the caller the
   printed reason (`exploratory (rung N) …`; a `crítico` malformed `role` /
   `rung`; a rung 0–2 with no `role`; a `confirmatory` note with `rung` ≠ 3;
   `role` / `rung` differing from the version first committed at freeze; a
   preregistration never committed to git). A rung's outcome belongs to its
   `Claims/` node (`claim_status.py`), not here. Exit `0` → continue. An absent
   `role` with no ladder `rung` (every v2 note) reads as confirmatory and passes.
2. **The evidence set for an evidence edge comes only from**
   ```
   python ${CLAUDE_PLUGIN_ROOT}/scripts/analysis/evidence_gate.py gather --hypothesis <H-XXXX.md> --json
   ```
   Its `eligible` list is exactly: in `linked_experiment`, primary `hypothesis:`
   is this one, `experiment_validity: valid`, and not exploratory. Only those
   ids enter step 1 below and `combine_effects.py`. Its `excluded` list (with
   reasons — exploratory rungs appear there even when nobody linked them) goes
   into the output so the researcher sees what did **not** count. Never add an
   experiment to the evidence set by hand.

## Pitfall audit before any evidence edge — blocking

Run the `pitfall-audit` skill on **every** experiment in `gather`'s `eligible`
list before any evidence-based transition is decided. That covers the
`evidence result` trigger and any other edge whose input is an experiment result
(first support or refutation, second replication, `evidencia_mixta`,
`inconclusa`). Run it after `evidence_gate.py check` / `gather` and **before**
`combine_effects.py` or the tables below. Queue, prereg and run-start edges
carry no result and are not audited.

```
python ${CLAUDE_PLUGIN_ROOT}/scripts/audit/pitfall_audit.py audit \
    --experiment <E-XXXX.md> --hypothesis <H-XXXX.md> \
    --claim-setup <tmp>/claim.json --design-setup <tmp>/design.json \
    --judgement <tmp>/judgement.json [--splits <tmp>/splits.json] [--plan <E-XXXX.data.json>] \
    --apply --json --out <tmp>/pitfall-E-XXXX.json
```

The skill writes the setup and judgement files, which stay outside the vault.
The script reads the trace index `Experimentos/trazas/index.jsonl` and the
analysis record `Experimentos/trazas/E-XXXX.analysis.json`, both written by
`run-experiment`. It checks (a) benchmark, (b) leakage, (c) metric and
(d) selection, as defined in `skills/pitfall-audit/SKILL.md`.

| Exit | Result |
|---|---|
| `0` | continue. List every `importante` / `menor` finding in the output, and add `pitfall-audit: 0 crítico, N importante (E-XXXX, …)` to the `history` `evidence` line. |
| `3` | **blocked, no transition**: no `history`, no `linked_experiment` change, no digest / SOTA refresh. `--apply` has set `needs_human_review: true` on the hypothesis (that one field, via `set_needs_human_review`; the script never touches `status`). Report every crítico finding (check, location, message) as the outcome of this invocation. |
| `1` | an input could not be read. Treat it as blocked without writing the flag. Fix the input and re-invoke. Never continue anyway. |

**The audit never moves status.** A crítico is not evidence about the claim, so
never go to `refutada`, `inconclusa` or anywhere else because of it. The
hypothesis stays where it was until the cause is fixed and the trigger is
re-invoked. The only other way through is a researcher override, recorded in
`history` as `override humano de pitfall-audit (<fecha>): <motivo>`. Only the
researcher clears `needs_human_review`.

## Deciding an evidence transition

1. Confirm the hypothesis is `en_experimento`. The adjudicating experiments are
   **exactly** `evidence_gate.py gather`'s `eligible` list (previous section):
   `experiment_validity: valid`, confirmatory, in its `linked_experiment` list
   with this hypothesis as the experiment's primary `hypothesis:`. An
   experiment that lists this hypothesis only under `secondary_hypotheses:`
   (tracked in `collateral_evidence:`) or that is `role: exploratory` is
   **never** gathered here and never enters `combine_effects.py`. Take each
   adjudicating experiment's mechanical verdict (`apoyada` / `refutada` /
   `inconclusa`) and effect + CI/SE from `run-experiment`.
2. **"Independent" replication** = a distinct `E-XXXX`, a **different seed**, and
   not reusing the identical dataset snapshot where that is avoidable. A byte-for-
   byte re-run is *not* independent — stop and ask.
3. Apply:

**First valid experiment** (hypothesis at `en_experimento`):

| Verdict | Result |
|---|---|
| `refutada` | `refutada` — unless `linea_publicacion: true`: stay `en_experimento`, history "primera refutación, replicación pendiente" |
| `apoyada` | stay `en_experimento` (self-loop), history "primer apoyo, replicación pendiente" |
| `inconclusa` | `inconclusa` |

**Second independent valid experiment** (after a self-loop):

Run the combination script (next section), then:

| First + second verdicts | Combination | Result |
|---|---|---|
| `apoyada` + `apoyada` | `consistent` | `apoyada` — **only after the fresh-verification gate below returns `no_errors_found`**; otherwise stay `en_experimento` |
| `apoyada` + `apoyada` | `borderline` / `heterogeneous` / `conflicting` | `evidencia_mixta` |
| `apoyada` + `refutada` (either order) | any | `evidencia_mixta` |
| `refutada` + `refutada` (only reachable under `linea_publicacion`) | `consistent` | `refutada` |
| `refutada` + `refutada` | `borderline` / `heterogeneous` / `conflicting` | `evidencia_mixta` |
| anything + `inconclusa` | any | `inconclusa` |

`borderline` is a real disagreement signal here, not a rounding of `consistent` —
see the heterogeneity caution in the next section. When two same-verdict
experiments come back `borderline`, `evidencia_mixta` is the default; requesting a
**third replication** instead is a legitimate alternative and a human decision.

A third valid experiment is a human decision, not automated here.

## Fresh-verification gate before `apoyada`

Runs **every** time the tables above would move a hypothesis to `apoyada` — the
second-independent-support edge, the only edge into `apoyada` — **before** any
write. No other edge is gated.

0. **Cited papers still citable (contract §3b).** For every `P-XXXX` in the
   hypothesis's `linked_papers` and `## Justificación`, read the paper note's
   `resolution_status` with `python "${CLAUDE_PLUGIN_ROOT}/scripts/papers/paper_meta.py" --vault <vault> P-XXXX …` `--fields resolution_status`
   (never `resolved` alone; this session never opens the paper note itself). `retracted`, `withdrawn` or
   `mismatch` → **stop, no transition**: name the paper and status, and tell the
   researcher the claim must be re-argued without it (or the note fixed, for a
   `mismatch`). `unresolved` or absent → proceed, but list it as `importante`
   (the manuscript's live citation gate will refuse it later).

1. Save the `combine_effects.py` output you just ran to a temp file outside the
   vault (e.g. `... --json | tee <tmp>/combine.txt`).
2. **Build the packet** from the hypothesis note, **both** adjudicating
   experiments, and that output:
   ```
   python ${CLAUDE_PLUGIN_ROOT}/scripts/ledger/verifier_packet.py \
     --vault <vault root> --note <H-XXXX.md> \
     --experiment <E-first.md> --experiment <E-second.md> \
     --analysis-output <tmp>/combine.txt \
     --out <tmp>/packet.md --store --manifest <tmp>/manifest.json
   ```
   By allow-list it carries the claim, the cited evidence with its source text,
   each experiment's frozen `## Predicción` / `## Variables` / `## Diseño` /
   `## Plan de análisis` / `## Umbral de invalidez`, its `## Resultado`, its
   `## Enmiendas` (labelled), and the combination output — nothing else (no
   `history`, `confidence`, `status`, `## Revisión del ciclo`, prior
   verifications, or this session's reasoning).
   If it exits `2` because the hypothesis or an adjudicating experiment is
   `send: never`, **stop — no transition to `apoyada`**. The artifact cannot be
   verified without sending it to a model; tell the researcher, who either unmarks
   the note or records a human override in `history` by hand. Never drop the
   flagged experiment from the packet to make it build.
3. **Dispatch `fresh-verifier`** with the packet's **store path** (`packet` in the JSON `--store` prints) as the
   **entire** prompt — never the packet's text, nothing added. Its only tool is
   `Read`, which the vault hook holds to that file; the read leaves a receipt,
   and `verifications.py append` refuses the verdict without it.
4. **Record it** on the hypothesis note, whatever the verdict (agent output
   saved to `<tmp>/report.txt`):
   ```
   python ${CLAUDE_PLUGIN_ROOT}/scripts/ledger/verifications.py append \
     --note <H-XXXX.md> --verifier kairo/fresh-verifier@1.1.0 \
     --model <model id the agent reported> --verdict <verdict> --scope note \
     --report <tmp>/report.txt --packet-sha256 <sha256 --store printed>
   ```
   Any verdict other than `no_errors_found` also sets `verification_reviewed:
   false`. The script does it, never through `needs_human_review`, which is for
   other causes.

| Verdict | Result |
|---|---|
| `no_errors_found` | Proceed: `en_experimento → apoyada`, with the usual bookkeeping. The `history` `evidence` line adds `fresh-verifier: no_errors_found (paquete <first 12 chars of sha256>)`. |
| `errors_found` | **Do not transition.** The hypothesis stays `en_experimento` — no `history` entry, no `_digest.md` / SOTA refresh (nothing changed state). `verification_reviewed: false` and the findings (severity + location) go in the note via the command above. Report the findings to the user as the outcome of this invocation. |
| `cannot_assess` | Same as `errors_found`: no transition, `verification_reviewed: false`, the reason recorded and reported. |

**The verifier never refutes.** An error in the analysis or a citation is not
evidence about the claim: never move the hypothesis to `refutada`,
`inconclusa`, `evidencia_mixta`, or anything else because of a verification
finding, and never treat its findings as an experiment verdict. Only the
experiments decide status, through the tables above.

**After review.** Once a human has looked: if the artifact was wrong, the fix
goes where the rules put it (a correction to the hypothesis note, an
`## Enmiendas` entry on the experiment — never an edit to a frozen section),
then re-invoke this skill with the same trigger; the gate runs again on a fresh
packet and appends a new entry (the latest `scope: note` entry governs). If the
human judges the findings are **not** errors, they may authorise the
transition explicitly — a human decision on the record, never an agent's
choice: proceed to `apoyada` and write the `history` `evidence` line as
`override humano de la verificación independiente (<fecha>): <motivo>`. The
`errors_found` entry stays in `verifications:`; nothing is edited.

If the dispatch fails, say so and do not transition — an unverified `apoyada`
is exactly what this gate exists to prevent.

## Combining evidence — versioned script

Never combine by inspection. Use:

```
python ${CLAUDE_PLUGIN_ROOT}/scripts/analysis/combine_effects.py \
    --e1 <effect exp1> --se1 <se exp1>   (or --ci1 LO HI) \
    --e2 <effect exp2> --se2 <se exp2>   (or --ci2 LO HI) \
    --alpha <shared alpha> --json
```

**Random-effects (DerSimonian–Laird) pooling** is the default. Rationale: with
only two studies the true between-study heterogeneity is unknown and unmeasurable
with any power; random-effects converges to the fixed-effect result under true
homogeneity anyway, so it is the safer default and never the riskier one.
Fixed-effect IV is available via `--method fixed` for a homogeneity-assumed
sensitivity check, not as the primary result.

The script reports the pooled effect + CI, τ², Cochran's Q / I², and a
`consistency` flag (`consistent` | `borderline` | `heterogeneous` | `conflicting`)
that feeds the table above. Record `combine_effects.py@<version>` and the method
string in the history entry (`--version` prints both).

**Heterogeneity caution — k = 2.** Cochran's Q has very low power with two
studies: a non-significant Q is **not** evidence of consistency. The script
therefore flags a `borderline` band (wider than "clearly significant") and
`update-confidence` treats `borderline` the same as `heterogeneous` for the
verdict — routing to `evidencia_mixta`, or to a human decision to seek a third
replication. The exact Q p-value / I² cut-points for each band are documented in
the script's `--help`; do not re-derive or loosen them here.

For a single-experiment edge, the "combination method" is the experiment's own
mechanical test (e.g. `two_proportion_test.py@1.0.0`, or `mean_difference.py@1.0.0`
for a continuous metric), no pooling. Two continuous-metric replications are
pooled from each one's `effect` and `se` (its RESULT_JSON) — on the log scale
when both were frozen with `--log`; never pool a log-scale effect with a
raw-scale one.

## `evidencia_mixta` → spawn a moderator hypothesis

On any transition to `evidencia_mixta`, also draft a follow-up hypothesis about
the **likely moderating variable** that could explain why the two experiments
diverged (different data regime, population, scale, implementation detail…):

- via `hypothesis-cycle` if available (entry = the moderator claim), else a plain
  `${CLAUDE_PLUGIN_ROOT}/templates/hypothesis-template.md` note at `status: propuesta`;
- `spawned_from: H-XXXX` (the `evidencia_mixta` hypothesis);
- `Justificación` cites **both** conflicting experiments (`E-XXXX`, `E-YYYY`) and
  their diverging effects.

## After any status change

1. **`history`** — append one entry to the hypothesis note (append-only, never
   edit past entries):

   ```yaml
   - date: <YYYY-MM-DD>
     status: <new status>
     by: <agent id | human name>
     experiments: [<E-XXXX>, ...]        # which experiment(s) drove this ([] for queue/prereg edges)
     combination: <script@version (method)> | n/a
     evidence: <one line: pooled effect + CI, Q p-value, or the single verdict>
   ```

   (`experiments` / `combination` extend the template's history entry.)

2. **Regenerate `Projects/<slug>/_digest.md`** — a **merge**, not a wholesale
   rewrite:
   - **Hypothesis rows** (rows whose `id` cell is a real `H-XXXX`): rebuild these
     from the project's `Hipotesis/*.md` — one row per note, `| id | claim |
     estado | lección |` (claim = first line of `## Claim`; `estado` = current
     `status`; `lección` = `## Lección` text if resolved, else blank). Notes are
     the source of truth for this half.
   - **Discard / ledger rows** (rows with no `H-XXXX` id — `id` cell is
     `(sin nota)` or blank, `estado` = `descartada`): these are an **append-only
     ledger** written by `hypothesis-cycle` for candidates that clear-failed
     before any note existed. **Preserve them verbatim** across every
     regeneration — never drop a discard row just because no note backs it.
   - Write the merged table: hypothesis rows (sorted by `id`) first, then the
     preserved discard rows in their existing order.
   - **`## Meta-revisión` section** (below the table, if present — written by
     `hypothesis-cycle`'s end-of-cycle meta-review step): **preserve verbatim,
     unchanged, in its existing order.** This regeneration only rebuilds the
     table above it; it never touches this section.

   Losing a discard row would let a rejected candidate be re-proposed — the exact
   failure the ledger exists to prevent. Losing the meta-review section would
   silently erase the cross-cycle context `hypothesis-cycle` reads at the start
   of its next run.

3. **Update `Projects/<slug>/Estado-del-arte.md`** — only for evidence edges (skip
   for queue / prereg / run-start edges):

   | New status | "Lo establecido vs. lo debatido" | "Huecos identificados" |
   |---|---|---|
   | `apoyada` | add to *establecido*, cite `H-XXXX (E-…, E-…; pooled effect + CI)` | mark the originating gap `cerrado por H-XXXX` |
   | `refutada` | move the claim to *debatido* / mark refuted, cite `H-XXXX (E-…)` | mark the gap `cerrado (refutado) por H-XXXX` |
   | `evidencia_mixta` | add to *debatido* with both experiments cited | add a **new** gap — the moderator question — referencing the spawned `H-YYYY` |
   | `inconclusa` | note under *debatido* as unresolved | leave the gap open, annotate `intentado, sin resolver (H-XXXX, E-…)` |

   Annotate, don't delete. Keep the citation rule: paper id + section/table where
   possible, plus experiment ids. After editing, set the file's `last_updated:`
   frontmatter to today and refresh the affected section's "as of <date>, N
   papers" line (the fields `create-project` step 7 established).

4. **Regenerate the state ledger** —
   `python ${CLAUDE_PLUGIN_ROOT}/scripts/ledger/build_graph.py --vault <vault> --write`
   (all projects: a dependent may live in another project).
   A new `refutada` propagates as an `importante` "premisa caída" flag to every
   hypothesis / claim whose `depends_on` chain reaches this one — **flags in
   `_ledger.md` only**: this skill never changes a dependent's `status` because
   its premise fell (a dependent moves only on its own experiments). Report any
   newly flagged dependents to the user by id. (Once the PostToolUse ledger hook
   is installed it also fires on the note edit; running it here is what makes
   the ledger current when the edit came from a script.)

5. **Rebuild the frontier map, if the project has one** — the map's «nuestro»
   layer (each cell's `nuestros`, each hueco's `atacado_por`) is computed from
   hypothesis `status` and `frontier_cells`, so it is stale after any change.
   Only if both `Projects/<slug>/Frontera/mapa.yaml` and
   `${CLAUDE_PLUGIN_ROOT}/scripts/frontier/frontier.py` exist:

   ```
   python ${CLAUDE_PLUGIN_ROOT}/scripts/frontier/frontier.py build --vault <vault> --project <slug>
   ```

   No frontier → skip silently. A failing build is reported, never a reason to
   undo the transition.
5b. **Harvest the research lines that hold this project** — for every
   `Lineas/L-*.md` whose `proyectos:` lists this project (none → skip):
   `python ${CLAUDE_PLUGIN_ROOT}/scripts/lines/line.py harvest --vault <vault> --line L-XXXX`.
   A terminal verdict (inconclusa and refutada included) becomes a finding with
   the figures of the analysis record; commit the line note and its
   `.hallazgos.jsonl` with the transition.
6. **Mention what is still pending** —
   `python ${CLAUDE_PLUGIN_ROOT}/scripts/ledger/next_steps.py --vault <vault> --project <slug>`
   and give the researcher its `importante` / `crítico` lines in one or two
   sentences (e.g. another completed experiment still unadjudicated, a hueco
   this result leaves without a hypothesis). Report only; act on none of them
   here.
7. **Commit** — `Update H-XXXX: <new status>` (with `_ledger.md`, and
   `Frontera/mapa.json` + views if step 5 rebuilt them).

## Callers

Every post-creation `status` change enters through one of these. The caller does
**no** inline `status` edit, no `history` write, no `_digest.md` / SOTA edit —
this skill does all of it.

| Caller | When | Trigger passed | Payload | This skill then does |
|---|---|---|---|---|
| `preregister-experiment` | after the prereg note is frozen (its old step 3b) | `prereg frozen` | **primary** hypothesis id, experiment id | `propuesta → preregistrada`; append `E-XXXX` to `linked_experiment`; `history`; digest. (Secondary hypotheses don't transition — `preregister-experiment` writes their `collateral_evidence` itself.) |
| `run-experiment` | after pre-flight passes and the run starts (its step 1) | `preregistrada → en_experimento` | hypothesis id, experiment id | `preregistrada → en_experimento`; `history`; digest |
| `run-experiment` | after a **valid** mechanical analysis (its step 5) | `evidence result` | hypothesis id, experiment id, mechanical verdict (`apoyada`/`refutada`/`inconclusa`), effect + CI/SE | gather **all** `experiment_validity: valid` linked experiments, **run the pitfall audit on each (a crítico blocks, sets `needs_human_review`, and ends the invocation)**, check `linea_publicacion`, run `combine_effects.py`, decide `apoyada`/`refutada`/`inconclusa`/`evidencia_mixta` per the tables above; **before `apoyada`, run the fresh-verification gate** (a non-`no_errors_found` verdict leaves it `en_experimento` + `needs_human_review`); on `evidencia_mixta` spawn the moderator hypothesis; `history`; digest; SOTA |
| `hypothesis-cycle` | budget overflow — more candidates passed than the per-cycle budget | `budget overflow` | ordered list of the overflow candidate `H-XXXX` ids (already created at `propuesta`) | `propuesta → en_cola` for each, in the given order; `history`; digest |
| `hypothesis-cycle` / human | a queued candidate is picked up | `budget freed` | `H-XXXX` id(s) | `en_cola → propuesta`; `history`; digest |

A caller that fires `prereg frozen`, `preregistrada → en_experimento` or
`evidence result` for a `role: exploratory` experiment is **refused**
(`evidence_gate.py check` exit 3) — callers should not fire them for rungs at
all (`preregister-experiment` step 0 and `run-experiment` skip them for
rungs), but the refusal here is what makes the rule hold regardless.

`run-experiment`'s invalid / flagged case passes **no** trigger — an invalid
experiment never moves the state (the hypothesis stays `en_experimento`;
`run-experiment` records its own `needs_human_review` flag on the experiment
note).

## Common mistakes

- **Editing hypothesis `status` from another skill.** Route every transition
  through a **Callers** trigger. (Setting an *experiment* note's
  `status: preregistered | running | completed` is a different enum and stays
  with `preregister-experiment` / `run-experiment`.)
- **Counting an invalid experiment.** Only `experiment_validity: valid` moves the
  state.
- **Counting an exploratory experiment (a ladder rung, an evolution run), or
  building the evidence set by hand.** Run `evidence_gate.py check` on every
  trigger's experiment and take the evidence set only from `gather`'s
  `eligible` list; exit 3 means refuse, even if the rung "clearly" supports.
- **Counting a collateral-evidence experiment.** Only experiments where the
  hypothesis is the primary `hypothesis:` (its `linked_experiment`) are gathered;
  `secondary_hypotheses` / `collateral_evidence` links never enter the combine.
- **Reaching `apoyada` from one supporting experiment.** Needs a second
  independent valid support (principle 2).
- **Forcing `apoyada`/`refutada` when the two disagree.** That is
  `evidencia_mixta` — and it spawns a moderator hypothesis.
- **Combining effects in prose.** Call `combine_effects.py`; cite its version.
- **Treating a same-seed re-run as a replication.** Not independent — ask.
- **Trying to move a terminal verdict.** No outgoing edges; use a child
  hypothesis.
- **Skipping the `_digest.md` / `Estado-del-arte.md` refresh.** The transition
  isn't done until the derived views match.
- **Reaching `apoyada` without the fresh-verification gate, or through an
  `errors_found` / `cannot_assess` verdict.** Stay `en_experimento`; the
  script records the findings and sets `verification_reviewed: false`. Only a
  fresh `no_errors_found`, or an explicit human override (the researcher sets
  `verification_reviewed: true` and it is logged in `history`), lets it
  through.
- **Letting a verification finding move status.** The verifier only blocks
  `apoyada`; it never makes a hypothesis `refutada` (or anything else) —
  experiments decide status, not the verifier.
- **Giving `fresh-verifier` more than the packet path.** The stored packet's path,
  verbatim, is its whole prompt — no history, no reasoning, no hints.
- **Deciding an evidence edge without the pitfall audit, or through a crítico.**
  Every eligible experiment is audited first. Exit 3 or exit 1 means no
  transition. A crítico sets `needs_human_review` and never changes `status`.
- **Treating a missing trace or analysis record as "nothing to audit".** Both
  are crítico. `run-experiment` writes them for every run.

## Related

- `${CLAUDE_PLUGIN_ROOT}/scripts/analysis/combine_effects.py` — replication combiner (random-effects
  DerSimonian–Laird; `--help` documents the `consistency` band cut-points).
- `${CLAUDE_PLUGIN_ROOT}/scripts/analysis/two_proportion_test.py` / `mean_difference.py` — single-experiment mechanical tests (proportion / continuous metric).
- `${CLAUDE_PLUGIN_ROOT}/scripts/analysis/evidence_gate.py` — exploratory experiments never count (`check`, `gather`).
- `pitfall-audit` skill + `${CLAUDE_PLUGIN_ROOT}/scripts/audit/pitfall_audit.py`: the blocking
  audit before every evidence edge. `${CLAUDE_PLUGIN_ROOT}/scripts/traces/trace_index.py`
  is the full-trace index it checks selection against.
- `${CLAUDE_PLUGIN_ROOT}/agents/fresh-verifier.md`,
  `${CLAUDE_PLUGIN_ROOT}/scripts/ledger/verifier_packet.py`,
  `${CLAUDE_PLUGIN_ROOT}/scripts/ledger/verifications.py` — the `apoyada` gate.
- **Callers** (above): `preregister-experiment`, `run-experiment`,
  `hypothesis-cycle` — the trigger vocabulary is the contract; keep both sides in
  sync.
