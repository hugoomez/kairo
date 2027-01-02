---
name: line
description: Use when the researcher works on a research direction rather than a single hypothesis or paper in a Kairo vault — "abre una línea de investigación sobre X", "¿qué hemos aprendido en esta línea?", "¿qué sigue en L-0001?", "recoge los hallazgos", "enlaza PROJ-004 a la línea". A line (Lineas/L-XXXX.md) sits above projects, has no deadline or venue, and keeps a findings ledger written only by scripts/lines/line.py from settled hypotheses, measurements and claims (inconclusive and negative results included). «¿Qué sigue?» proposes the next steps judged against the frontier and has the devil's advocate attack each. Never moves any status; writing a paper from a line's findings is a separate, optional step.
---

# line — a research direction and what it has found

> **Profile.** Before anything else run `python "${CLAUDE_PLUGIN_ROOT}/scripts/models/kairo_profile.py" check line`; exit 3 means the `literatura` profile is active (`KAIRO_PROFILE`): give the researcher its one-line message and stop.

A line is a direction («la migración PQC en software desplegado»), not a paper.
It is fed by one or more projects and lasts longer than any of them. Two rules:

- **Findings are generated, never typed.** Only `line.py harvest` writes the
  ledger, from objects that are already settled: a hypothesis in a terminal
  status (with the figures of its analysis record), a measurement in its
  publishable state (with its `estimate-json`), a claim probado / refutado /
  fallido, an exploration with `status: cerrada` (always solidity 1,
  labelled «exploratorio»). An inconclusive or negative result is a finding. Solidity (1–4) is
  computed by the script's rules; never edit the ledger or the generated block.
- **«¿Qué sigue?» is judged against the frontier, not a venue.** What would we
  learn that is not known, what would each possible result decide, and what
  it costs. It is a model's judgement, labelled as such, never evidence.

## Open a line

```
python "${CLAUDE_PLUGIN_ROOT}/scripts/lines/line.py" new --vault <vault> --title "<the direction>" \
    [--project PROJ-XXX ...] [--direction "<what we want to understand>"] [--why "<what knowing it would change>"]
python "${CLAUDE_PLUGIN_ROOT}/scripts/lines/line.py" link --vault <vault> --line L-XXXX --project PROJ-XXX
```

Title, direction and why come from the researcher's words. If they gave no
direction or why, leave the placeholders and say so; never invent them.
Commit `Lineas/L-XXXX.md`: `Open line L-XXXX: <title>`.

## Harvest findings

Run after any status change in a linked project (an `update-confidence`
transition, a measurement reaching its publishable state, a claim settled), or
when the researcher asks what the line has found:

```
python "${CLAUDE_PLUGIN_ROOT}/scripts/lines/line.py" harvest --vault <vault> --line L-XXXX
python "${CLAUDE_PLUGIN_ROOT}/scripts/lines/line.py" show --vault <vault> --line L-XXXX
```

It is idempotent. A source whose state or record changed adds a new entry that
supersedes the old one; the old entry stays in the file. Report the ids added
and superseded and the `show` lines. Commit the note and the ledger:
`Harvest L-XXXX: <n> hallazgos nuevos`.

## Explorations — a step answered by reading

A cheap step that is answered by reading rather than measuring (where a value
comes from in the code, what upstream has changed since, what the trackers
say, a second look at data already seen) is an **exploration**, never a loose
note:

```
python "${CLAUDE_PLUGIN_ROOT}/scripts/lines/line.py" explore --vault <vault> --project PROJ-XXX \
    --line L-XXXX --title "<the question>"
```

It writes `Projects/<slug>/Exploraciones/X-XXXX <slug>.md` from
`templates/exploration-template.md` (vault-wide ids). Fill `## Pregunta`,
`## Método`, `## Evidencia` (every statement with a source pinned to a version)
and `## Límites`; readers can be parallel subagents, each given a slice and the
rules (read only, no downloads, no posting, «no encontrado» instead of a
guess). Write `## Hallazgo` last, one or two sentences with the counts, then
set `status: cerrada`, commit (`Exploration X-XXXX: <title>`) and harvest: it
enters the ledger as solidity 1. It never moves any status, and a later
hypothesis or measurement that rests on it must test it, not cite it as
established.

## «¿Qué sigue?»

1. **Packet (mechanical):**
   `line.py packet --vault <vault> --line L-XXXX --out <tmp>/linea-packet.md`.
   It holds the direction, the current findings with their solidity, the
   frontier huecos and best known result per aspect of each linked project (or
   a note that a project has no frontier map), and the open hypotheses. Read
   it; it holds no paper text.
2. **Draft 2–4 candidates** from the packet only. For each:
   - **Qué es**, one sentence.
   - **Qué aprenderíamos que no se sepa ya**, against the huecos and the best
     known results in the packet. If the packet gives nothing to compare with
     (no frontier map), say so: the judgement is then weaker.
   - **Qué decidiría cada resultado**: what we would do if it comes out one way
     and the other. A step whose every outcome leads to the same next move is
     not worth its cost; say it and drop it.
   - **Coste aproximado** (time and compute), and **qué lo motiva**: the
     finding ids (F-XXXX) or huecos it starts from.
   Prefer steps that extend a finding the line already has (a wider sample, a
   second population, a fix and whether upstream accepts it) over new
   unrelated ones, unless a hueco is clearly more valuable.
3. **Devil's advocate on each.** Write each candidate to a file, followed by
   a `## Otros candidatos de esta ronda` list (one line each: what it is), then
   **the whole line packet from step 1**. The packet carries each finding's
   source sections (the hypothesis claim, the experiment's `## Resultado` and
   `## Enmiendas`, the exploration's sections), the huecos and the open
   hypotheses; without them most of the critic's answer is `cannot_assess`.
   Each candidate states its decision rule **before** the critique: mutually
   exclusive branches covering every outcome, denominators and exclusions
   fixed, predictions by name when a finding already predicts them.
   **Tabulate the rule before the critique:** write it as branches over the
   counts it will observe and run
   `python "${CLAUDE_PLUGIN_ROOT}/scripts/analysis/decision_rules.py" check --rules <file>.json`
   with the ranges still possible (`restricciones`: what the line's findings
   already fix, e.g. counts already measured), the interval the rule names, the
   predicted outcome and the branch it should land in (`espera`). Exit 4 lists
   outcomes no branch covers, outcomes two branches cover, branches no possible
   outcome reaches, and a prediction that lands somewhere else: fix the rule
   until it exits 0, and append its text report to the candidate. A rule whose
   expected outcome falls in its residual branch, or whose deciding branch is
   already ruled out, is the commonest flaw a critic finds. Run the `critique` skill on it as a decision
   (`critique_note.py packet --target decision --text-file <file>`), all the
   candidates in the same turn, and file each note with `critique_note.py write
   --project <slug>` and the critic's model from `config/models.toml`
   (`tasks.devils_advocate`). Keep the strongest objection per candidate. When
   the critiques point to a cheaper step that answers the question the
   candidates depend on, add it as a candidate of its own and say where it came
   from.
4. **Write the section:** put the candidates, each with its strongest
   objection and your recommendation (one, with why), in a markdown file and run
   `line.py set-next --vault <vault> --line L-XXXX --file <file> --model <your model id>`.
   The script labels it as a model's judgement. Commit:
   `Next steps L-XXXX`.
5. Tell the researcher the recommended step in two or three sentences, and
   that starting it is their call: a hypothesis goes through
   `hypothesis-cycle`, a measurement through `plan-study`, a step answered by
   reading through `line.py explore` (above).

## Paper mode — optional, only when the researcher asks

A line never needs a paper. When the researcher wants one («escribe un paper
con lo de L-0001», «saca un paper para <venue>»), ask which project holds it
(one of the line's `proyectos`), the working title, a short thread slug, and
the venue if there is one. Then:

```
python "${CLAUDE_PLUGIN_ROOT}/scripts/lines/line.py" paper --vault <vault> --line L-XXXX \
  --project PROJ-XXX --thread <slug> --title "<working title>" [--venue <v>] [--design <d>] [--lang es|en]
```

It opens `Manuscritos/outline-<slug>.md` and the manuscript skeleton
(`manuscript.py init`) and binds every **citable** current finding of the
line in that project to its results section: solidity 3 or 4, never a pilot
(not citable) or an exploration (model-written). An exploratory question
(`QE-`) goes only to a section titled «Resultados exploratorios». `fuera`
lists every finding left out, with the reason. Show it to the researcher: a
pilot may still be described in the methodology, but no number rests on it.
Exit 3 means there is no citable finding yet, the project does not feed the
line, or the manuscript already exists (never overwritten; bind more ids with
`manuscript.py bind`).

Then say what is missing: `manuscript.py coverage --vault <vault>
--project-dir Projects/<slug> --thread <slug>` (which section is backed), and
with a venue `manuscript.py check-venue` (the venue's requirements).

It writes no prose. Drafting is `assemble-manuscript` (progressive mode),
under its own gates, and the researcher writes the `## Contribución`.

## Not here

- Status changes of any object (`update-confidence`, `study_status.py`,
  `claim_status.py` do that).
- Writing the paper's prose (`assemble-manuscript`).
