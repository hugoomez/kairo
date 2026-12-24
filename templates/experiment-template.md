---
id: E-XXXX
# hypothesis — PRIMARY: the single hypothesis whose verdict this experiment
# adjudicates. Drives `result.verdict` and the update-confidence `evidence result`
# edge. Exactly one.
hypothesis: <H-XXXX>
# secondary_hypotheses — optional: other hypotheses this design also bears on,
# producing collateral / non-confirmatory evidence only. Each needs a
# "## Evidencia colateral" entry (what it shows, why it cannot adjudicate that
# hypothesis). These are NEVER given a decision threshold and NEVER trigger
# update-confidence. Use for rival-pair designs where one sweep informs both sides.
secondary_hypotheses: []   # e.g. [H-0001]
# replicates — optional: the adjudicated experiment this one independently
# replicates (same prediction, thresholds and analysis plan; different seed and,
# where avoidable, data snapshot). Omit for a first experiment.
# replicates: E-XXXX
project: <PROJ-XXX>
# role / rung — docs/v3-interfaces.md §1d. Set by preregister-experiment and
# frozen with the rest of the preregistration.
#   role: confirmatory — adjudicates `hypothesis:`; the only kind update-confidence counts
#   role: exploratory  — a simplification-ladder rung (B1): informs the confirmatory
#                        design, NEVER counts as evidence; update-confidence refuses
#                        every status transition on it (scripts/analysis/evidence_gate.py)
#   rung: 0 toy/smoke (minutes, CPU: does the instrument / control work at all?)
#         1 reduced scale (smaller n / modulus / model, shorter training: direction of effect)
#         2 near-full pilot at reduced power
#         3 the claim's own conditions — every confirmatory experiment is rung 3
# Absent role (v2 notes) is read as confirmatory; absent rung = unknown.
role: <confirmatory | exploratory>
rung: <0 | 1 | 2 | 3>
# informed_by_rungs — confirmatory only: the exploratory rung experiments whose
# results informed this design (each mapped to the decision it informed in
# ## Escalera de simplificación). [] when no ladder ran. Exploratory: omit.
informed_by_rungs: []   # e.g. [E-0003, E-0004]
tier: <ligero | completo>
# analysis_plan — chosen at preregistration time, independent of tier.
# frequentist -> scripts/analysis/two_proportion_test.py (run-experiment step 5)
# bayesian    -> scripts/analysis/bayes_factor_proportions.py (run-experiment step 5)
analysis_plan: <frequentist | bayesian>
# metric_kind — what the primary metric is (absent = proportion):
#   proportion  successes / trials        -> the two scripts above
#   one_proportion  successes / trials in ONE sample against a rate p0 frozen
#               in the plan (no control group) -> frequentist only:
#               scripts/analysis/one_proportion_test.py (exact binomial,
#               thresholds on p_hat - p0). No bayesian script exists for it.
#   continuous  a value per seed or run (accuracy, loss, throughput, time,
#               speedup)                  -> frequentist only:
#               scripts/analysis/mean_difference.py (Welch or --paired t; --log
#               for ratios such as a speedup). No bayesian script exists for it.
#   logistic_contrast  a 0/1 outcome per run, and the claim compares how far two
#               factors move its log-odds ("A matters more than B") -> frequentist
#               only: scripts/analysis/logistic_contrast.py (bootstrap CI of
#               D = |move A| - |move B|). No bayesian script exists for it.
metric_kind: <proportion | one_proportion | continuous | logistic_contrast>
status: <preregistered | running | completed>
# frozen_at — timestamp when the preregistration was frozen (before any code ran)
frozen_at: <YYYY-MM-DDTHH:MM:SSZ>
# frozen_commit — git sha of the experiment code at freeze time
frozen_commit: <git-sha>
# runtime — where it runs, frozen with the rest: local | kaggle | slurm.
# Running anywhere else is an amendment (run-experiment, "Where it runs").
runtime: <local | kaggle | slurm>
environment:
  seed: <int>
  dependencies_lockfile: <path to the saved pip-freeze / npm-ls snapshot, e.g. E-XXXX.deps.txt>
  dependencies_hash: <sha256 of that snapshot file>
  dataset_hash: <sha256 of the dataset snapshot, or n/a>
  hardware: <e.g. 1x A100 80GB>
  # tools — validated paper-to-tool tools this design uses (preregister-experiment
  # step 3f); run-experiment pre-flight re-verifies each hash with tool_hash.py.
  tools: []   # e.g. [{path: Tools/P-0002/modular-addition-training, validation_hash: <sha256>}]
  # code — applied projects only: the project's own code repository at an exact
  # commit (outside the vault). run-experiment checks the repo is at this commit
  # with no uncommitted changes; a transfer bundle is built from this commit.
  code: {}    # e.g. {repo: C:/Users/me/code/proyecto, commit: <40-hex sha>}
# method_provenance — where the code of a reproduced paper's method comes from.
# reimplemented_from_text carries an `importante` flag: "método reimplementado
# desde el texto, no validado contra el código original" (see ## Manifiesto de entorno).
method_provenance: <n/a | validated_tool | reimplemented_from_text>
experiment_validity: <valid | invalid>
sanity_checks:
  baseline_reproduces: <true | false>
  loss_decreases: <true | false>
  no_data_leakage: <true | false>
  seed_controls_variance: <true | false>
cost_estimated: <value>
cost_actual: <value>
result:
  effect: <point estimate + interval, or null until completed>
  # use the field that matches the analysis plan:
  p_value: <value>       # frequentist plan
  bayes_factor: <value>  # bayesian plan
  verdict: <apoyada | refutada | inconclusa | evidencia_mixta>
# generated_by — who drafted the preregistration design text. Written by
# preregister-experiment at freeze and frozen with the rest of the prereg.
# Read by assemble-manuscript's AI-use disclosure (preregistro stage).
generated_by:
  origin: <agent | human>
  model: <model id — omit if origin is human or the id is unknown>
  skill_version: <e.g. preregister-experiment@<plugin version>>
# code_generated_by — who wrote the experiment code. Set by run-experiment
# step 0 when the code commit is recorded. NOT part of the frozen prereg: it
# describes the implementation, which happens after the freeze. Read by the
# AI-use disclosure (código stage).
code_generated_by:
  origin: <agent | human | mixed>
  model: <model id — omit if unknown or origin is human>
# send — optional. `send: never` keeps this note's content from ever reaching
# the model or an external API: skills skip it and the vault's send_guard
# PreToolUse hook blocks reading it. Omit the field for normal notes.
# send: never
---

## Trabajo previo

<Obligatoria, escrita por preregister-experiment antes de diseñar (paso
«Trabajo previo»): la salida de `scripts/ledger/similar_work.py` — experimentos,
hipótesis y descartes del digest que se solapan con este plan (similitud léxica
y por casillas de la frontera, no semántica). Para cada solapamiento, una de
dos: **se reutiliza** (el experimento previo entra en `collateral_evidence` de la
hipótesis, o en `informed_by_rungs` si es un rung) o **se justifica un
experimento nuevo** (qué cambia: condición, escala, métrica, réplica
independiente). Sin solapamientos: «similar_work.py no encontró trabajo previo
solapado» con la fecha.>

## Predicción

<Qué se espera observar si la hipótesis es cierta, en términos cuantitativos.>

## Variables

- **Independiente(s)**: <...>
- **Dependiente(s)**: <...>
- **Controladas**: <...>

**Registradas — obligatorio, dividido en dos listas:**

- **Primarias (deciden el veredicto)**: <la(s) métrica(s) del `## Plan de
  análisis`. Nada más puede promoverse a insumo del veredicto después.>
- **Secundarias / exploratorias**: <todo lo demás que se registra —
  diagnósticos, ablaciones, cortes por subgrupo. Nunca deciden este veredicto;
  un hallazgo que solo aparece aquí es una hipótesis nueva.>

## Diseño

<Estructura del experimento: condiciones, brazos, réplicas, aleatorización.>

## Evidencia colateral

<Una entrada por hipótesis en `secondary_hypotheses`. Para cada una: qué
observación (secundaria / exploratoria, nunca la métrica primaria) del diseño la
toca, qué sugeriría, y **por qué no puede adjudicarla** (sin umbral, sin
veredicto, sin réplica dedicada). run-experiment añade el resultado colateral
observado a `## Resultado`; no dispara update-confidence para estas hipótesis.
Omitir la sección si `secondary_hypotheses` está vacío.>

## Escalera de simplificación

<Solo si corrió una escalera (preregister-experiment paso 0). En el
preregistro **confirmatorio**: una fila por rung — `E-XXXX` (rung N, claim
`C-XXXX`, estado `probado | refutado | fallido`) → qué decisión de este diseño
informó (p. ej. "rung 0 mostró que el control con LayerNorm no grokea a P = 31 →
modelo sin LayerNorm"). Los rungs fallidos se listan igual. Frase obligatoria:
"Los rungs son exploratorios: informaron el diseño y no cuentan como evidencia
para <H-XXXX>." En un preregistro **exploratorio** (un rung): qué versión relajada
del diseño objetivo es (qué se relajó y cuánto) y qué pregunta de diseño responde.
Omitir si no hubo escalera.>

## Plan de análisis

<Test o modelo exacto, estadístico de decisión, umbral (α o Bayes factor),
correcciones por comparaciones múltiples. Congelado en `frozen_at`.
Tier `completo`: incluir el tamaño de efecto mínimo de interés (SESOI), α,
potencia objetivo, y el N resultante de `sample_size.py`. `analysis_plan:
bayesian`: incluir el prior (Beta(a, b)) y el umbral de Bayes factor.>

**Regla de parada (obligatoria):** <la condición exacta que termina la
recolección / la corrida, fijada ahora — p. ej. `N fijo = 2000 por brazo`,
`5 semillas fijas`, `hasta agotar 6 GPU-h`, `una pasada sobre el dataset
congelado`. "Hasta que se vea claro" no es una regla de parada.>

## Umbral de invalidez

<Condiciones que marcan `experiment_validity: invalid` (p. ej. sanity check
fallido, fuga de datos, divergencia de entrenamiento, hardware distinto al
preregistrado).>

## Manifiesto de entorno

<Comandos exactos y cuándo se corrieron, hashes por archivo de dataset, rutas de
los snapshots, y a qué repo apunta `frozen_commit`.>

**Procedencia del método:** <solo si el diseño reproduce el método de un paper:
`Tools/P-XXXX/<method>` + `validation_hash`, o — `importante` — "método
reimplementado desde el texto, no validado contra el código original" + motivo
(sin código público / herramienta rechazada: <motivo> / ofrecida y declinada).
Omitir si `method_provenance: n/a`.>

## Resultado

<Sección nueva, escrita por run-experiment tras la corrida (no es edición de una
sección congelada): comando exacto, salida completa del script de análisis,
veredicto mapeado, y `estimado X → real Y` de coste/tiempo.>

## Enmiendas

<Append-only. Cualquier cambio posterior al freeze va aquí, nunca editando una
sección congelada. Una entrada por enmienda: fecha, qué cambió, motivo, sección
afectada, antes → después.>
