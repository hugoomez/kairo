---
name: run-experiment
description: Use when a frozen `preregistered` experiment note is ready to execute — runs the real experiment code, checks the environment against the frozen manifest, applies the frozen analysis plan mechanically, and records the verdict. Reports validity + result + verdict only; the full log goes to a file.
---

# Run Experiment

> **Profile.** Before anything else run `python "${CLAUDE_PLUGIN_ROOT}/scripts/models/kairo_profile.py" check run-experiment`; exit 3 means the `literatura` profile is active (`KAIRO_PROFILE`): give the researcher its one-line message and stop.

## Overview

Executes one frozen preregistration and records its outcome. The analysis is
**mechanical**: apply exactly the frozen `## Plan de análisis` — the specific test
and threshold — via a script. **Never** judge in prose whether the result "seems"
to support the hypothesis.

Binding rules:

- Kairo principle 3: the preregistration froze before code ran and is
  immutable. Any deviation forced by the run goes in the note's `## Enmiendas`,
  never as an edit to a frozen section.
- Kairo principle 2: a single supporting run does **not** promote the
  hypothesis to `apoyada` — that needs an independent replication.

## When to use

- An experiment note has `status: preregistered` and the team approved the run.

**When not to use:** the note isn't frozen (`status` ≠ `preregistered`); re-running
a `completed` experiment (needs a human decision + `## Enmiendas`); designing or
preregistering (use `preregister-experiment`).

## Inputs

A frozen `Projects/<slug>/Experimentos/E-XXXX.md` (`status: preregistered`,
`frozen_at` / `frozen_commit` set, full `environment:` manifest). Refuse otherwise.

## Procedure

### 0. Implement the frozen design — literally

If the experiment code (`Scripts/experiments/E-XXXX/`) isn't written yet, write it
now — *after* the prereg is frozen, *before* pre-flight. Two non-negotiable rules:

**Transcribe the frozen formulas verbatim.** `## Diseño`, `## Plan de análisis`,
`## Variables`, `## Umbral de invalidez` and every constant in them — plateau
detection, stop point, Δ, the decision thresholds, the stopping rule, seed
handling — go into code exactly as frozen. No "the paper probably meant…", no
rounding "to be clean", no quiet tuning, no "this variant is better". A `spec.py`
(or equivalent) is a transcription of the frozen note, **not** a fresh judgement:
if a value there disagrees with the note, the note wins and the code is wrong.
This holds under deadline pressure too — a queued run is not a licence to
interpret.

**Genuine ambiguity → `## Enmiendas` + a direct question, never a silent
default.** If the frozen text truly admits two defensible readings:

1. write a dated `## Enmiendas` entry — what is ambiguous, the candidate
   readings, the one you propose and why, marked unresolved;
2. ask the researcher directly, with a severity tag (below);
3. proceed on that point only once they answer. If they can't answer in time,
   the run waits. A silent default on a frozen-design ambiguity is the exact
   failure preregistration exists to prevent.

**Severity tags — same vocabulary as `preregister-experiment` ("Flagging risks
and ambiguities"):**

| Tag | Meaning | What it forces |
|---|---|---|
| **`crítico`** | can invalidate the whole experiment or spend the full compute budget with no readable result (a control that won't reproduce the cited result, a model detail that could suppress the effect, an ambiguous stopping rule, a metric that doesn't measure the claim) | **Stop. Do not run.** Its **own callout at the top** of what you show the researcher — never a bullet beside minor items. Explicit decision required, recorded in `## Enmiendas`. |
| **`importante`** | plausibly shifts the result or its reading, but the run stays readable either way (a contested hyperparameter, an estimator choice) | Flag prominently with a proposed default + rationale; get a decision if the researcher is reachable, else proceed on the stated default and log it in `## Enmiendas`. |
| **`menor`** | implementation detail, low impact either way (activation function where the design doesn't turn on it, logging cadence, naming) | State the choice in one line. No decision needed. |

"This control may not reproduce the cited baseline result and the run comes back invalid" is a
`crítico` sentence — it must never be presented with the same weight as
"ReLU or GELU?".

**Use validated tools as they are.** If the prereg lists `environment.tools`
(`method_provenance: validated_tool`), the experiment code **calls** each
tool's `tool/<method>.py` (import it, or run its CLI) with the parameters the
frozen design declares. Never re-transcribe, "simplify", or copy-and-edit a
tool's code — a changed copy is a from-text reimplementation again, and its
hash no longer proves anything. A tool that can't express the frozen design
is a `crítico` ambiguity (above), not a licence to patch it.

**Record the code commit.** The frozen prereg predates the code, so
`frozen_commit` (often the vault HEAD at freeze) does not by itself pin the
implementation. Once the code is written and committed, add a dated `## Enmiendas`
entry — `implementación de E-XXXX, code sha <sha>, escrito por <agent <model id> | researcher | mixto>` — plus any `importante` /
`menor` choices made while coding. Pre-flight (step 1) checks the code against
*this* sha.

Also set `code_generated_by: {origin: agent | human | mixed, model: <id, omit if unknown>}`
in the experiment note's frontmatter. It is not part of the frozen preregistration: it
describes the implementation, which happens after the freeze. The AI-use disclosure
reads it.

### 1. Pre-flight — environment matches the frozen manifest

Recompute, **the same way `preregister-experiment` did**:

- **Dependency hash:** re-run `pip freeze` (or `npm ls --json`), `sha256` the
  output, compare to `environment.dependencies_hash`.
- **Dataset hash(es):** `sha256` each dataset file, rebuild the manifest hash,
  compare to `environment.dataset_hash`.
- **Tool hash(es):** for every `environment.tools` entry, check that
  `TOOL.md` says `status: validated`, then
  `python ${CLAUDE_PLUGIN_ROOT}/scripts/paper_to_tool/tool_hash.py verify
  <vault>/<path> --expected <validation_hash> --json`. Exit 1 (any changed,
  added, or missing file under the tool) is a mismatch, exactly like a
  dependency or dataset hash mismatch.
- **Code commit:** verify the working tree is at the experiment-code sha — the
  one recorded in `## Enmiendas` (step 0), or `frozen_commit` itself if that
  already points at the code repo. If it isn't and can't be checked out, that is
  a mismatch. *(On an external runtime the code is a transfer bundle, not a git
  tree — instead verify `MANIFEST.sha256` inside the bundle and that those files
  are byte-identical to `Scripts/experiments/E-XXXX/` at that sha. See step 2.)*
- **Applied projects — `environment.code: {repo: <code_repo path>, commit: <sha>}`.**
  When the experiment runs the project's own code repository, the frozen
  manifest (or the implementation `## Enmiendas` entry) names that repository
  and commit. The clone's branch and changes are not touched:
  - Check `python "${CLAUDE_PLUGIN_ROOT}/scripts/code_repo/repo_sync.py" commit-status --repo <repo> --commit <sha>`.
    `on_remote: false` on a `role: confirmatory` experiment is a mismatch: stop.
  - Run from a worktree of that commit: `... repo_sync.py worktree add --repo <repo> --commit <sha> --name <E-id>`
    (returns `{"path": ...}`). Record the path in the run log, and remove it
    with `... worktree remove --repo <repo> --path <path>` once the outputs
    are archived.
  - If `environment.code.repo` is not the hub's current `code_repo`, the
    experiment predates the link: keep its own repository and its own check.
  - A standalone script does not support a confirmatory verdict.
  - A transfer bundle still takes the repository's files from that commit
    (`git -C <repo> archive <sha>`), never from the working tree.

**Any mismatch → stop. Do not run.** Report: which check failed, expected vs
actual value, and that no code was executed. A hardware string that differs from
`environment.hardware` does **not** stop the run here, but record it — it feeds
the validity check (step 4) via the note's `## Umbral de invalidez`.

On success: set the **experiment note's** `status: running`, record the start
timestamp, then **invoke `update-confidence`** — trigger
`preregistrada → en_experimento`, payload = the hypothesis id + this experiment
id. `update-confidence` moves the hypothesis and writes its `history`; this skill
never edits hypothesis `status`.

**Exploratory rung (`role: exploratory`):** skip the `update-confidence`
trigger — a rung never moves hypothesis status (contract §1d; enforced by
`update-confidence` via `scripts/analysis/evidence_gate.py`). The hypothesis can
be `propuesta`, `preregistrada` or `en_experimento` while its rungs run; leave it
where it is. Everything else in this skill — literal implementation, pre-flight,
sanity checks, validity, the frozen mechanical analysis, the log — applies to a
rung exactly as to a confirmatory run. A rung is cheap, not sloppy.

### 1b. Full-trace index: every attempt, at start and at end

Every run attempt gets two entries in
`Projects/<slug>/Experimentos/trazas/index.jsonl`: one when it starts and one
when it ends. That covers confirmatory runs, exploratory rungs, pilots,
retries, runs that crash or are aborted, and runs that come back invalid. The
index is append-only and hash-chained. `pitfall-audit` compares the analysis
against it: a run that was executed but is missing from the analysis without a
preregistered reason is `crítico`.

At launch, before the process starts, write:

```
python ${CLAUDE_PLUGIN_ROOT}/scripts/traces/trace_index.py start \
    --index <Projects/<slug>/Experimentos/trazas/index.jsonl> \
    --experiment E-XXXX --run-id <E-XXXX-runNN[-retryK]> --role <confirmatory|exploratory> \
    [--rung N] --attempt <1|2|3> [--retry-of <failed run id>] --seeds <s1,s2> \
    --cell <condition label, as the analysis names it> --plan-index <run_index in the frozen plan> \
    --config-hash <trace_index.py config-hash --file <run config json>> --by <agent id | researcher>
```

When the run ends, however it ends, write:

```
python ${CLAUDE_PLUGIN_ROOT}/scripts/traces/trace_index.py end \
    --index <…/trazas/index.jsonl> --run-id <same id> \
    --outcome <completed|aborted|crashed|invalid> --entered-analysis <true|false> \
    [--exclusion-reason "<why>" --exclusion-rule-source "E-XXXX.md ## <frozen section>"] \
    --artifact <results path>=<sha256> --by <…>
```

- **A retry is a new run id** (`--attempt 2 --retry-of <id>`). The failed
  attempt keeps its own `end` entry (`crashed` / `invalid`). Never reuse or
  overwrite the failed attempt's entries.
- **Runs the frozen stopping rule never launched** (for example when a
  backstop is reached) get one `end` entry each: `--outcome not_launched
  --entered-analysis false`, with the stopping rule as the source. Write it
  through `append` with a full entry, because there is no start.
- **`--entered-analysis false` needs a preregistered reason.** Give the frozen
  section that allows the exclusion (a stopping rule or a validity threshold)
  in `--exclusion-rule-source`. If no frozen rule allows the exclusion, the run
  goes **into** the analysis, or you ask the researcher. The pitfall audit
  treats an unsourced exclusion as `crítico`.
- **Archive every output you analyse.** Copy it into the vault (for example
  `Experimentos/resultados/E-XXXX/`) and give its path and sha256 in
  `--artifact`. An output that stays on the remote runtime is `importante` in
  the audit, because the analysis cannot be re-derived.
- **External runtimes.** When the runtime cannot reach the vault, record
  `start` / `end` with the real UTC times from the runtime's log as soon as the
  log comes back, before the analysis. Never estimate a time. If you do not
  know it, write `unknown`.
- **Never edit the file.** A wrong entry is fixed with `trace_index.py correct
  --seq N --reason … --set key=<json>`. `trace_index.py verify --git` before the
  commit catches edits, deletions and reorders.

### 2. Execution

Run the experiment command from the note's `## Diseño` / documented entrypoint
via the Bash tool. If there is no unambiguous command, stop and ask — do not
guess. When `environment.code` is set, the command's working directory is the
worktree path recorded in the pre-flight, never the clone itself.

**Where the code lives.** The experiment code is a self-contained directory,
`Scripts/experiments/E-XXXX/` — the scripts plus the frozen `E-XXXX.data.json`
manifest and `E-XXXX.deps.txt` lockfile. Every script must resolve its inputs
**relative to its own location** (`Path(__file__).resolve().parent`), never by
walking up to a vault path or hard-coding `Projects/<slug>/…`. A script that only
runs inside the full vault tree is a bug — fix it before running. A guarded
local-first fallback (`use the file next to me; only if absent, look in the vault
tree`) is acceptable for local dev, but the bundle copy must always be the one
used on an external runtime.

**External runtime (GPU/TPU the local box lacks).** When the run needs hardware
this machine doesn't have — Kaggle, Colab, a rented box:

- **Never clone, push, or create a git remote for `vault/` to run an
  experiment.** The vault is local-only by design (Fase 0: all local, no remote
  repo) and that principle is not negotiable for a run. `frozen_commit` is
  already the provenance link; nothing about the run requires the vault to be
  reachable from the runtime.
- Identify the **minimal fileset the experiment actually needs** and flatten it
  into one self-contained transfer bundle: `Scripts/experiments/E-XXXX/*` (all
  scripts), `E-XXXX.data.json` (frozen data manifest), `E-XXXX.deps.txt`
  (lockfile), and a `MANIFEST.sha256` covering every file in the bundle. Nothing
  from the wider vault tree — no `Projects/…` notes, no other experiments.
  Tools listed in `environment.tools` are the one addition: copy each
  `Tools/P-XXXX/<method>/` folder (its `tool/`, `env/`, and its own
  `MANIFEST.sha256`) into the bundle, and in the runtime also run
  `sha256sum -c MANIFEST.sha256` inside each tool folder — the same file
  `tool_hash.py` hashed, so a byte-identical tool is proven on the runtime too.
- **Isolation check — `crítico`, before any transfer.** Once the bundle and its
  `MANIFEST.sha256` are built, run
  `python "${CLAUDE_PLUGIN_ROOT}/scripts/security/check_bundle.py" <bundle_dir>`.
  It prints one JSON object (`status` + `findings`, each finding a `path`,
  `kind`, `severity`) and never prints a secret's value.
  - **exit 0** (`clean`) → transfer may proceed. `warn` findings (e.g.
    `vault_path_reference` from provenance prose or a guarded local-first
    fallback) don't stop it, but list them for the researcher.
  - **exit 2** (`contaminated`) → **`crítico`: do not transfer.** Report every
    `block` finding (path + kind), fix the bundle — delete the file (`.env`,
    key, `.git/`, a copied `Papers/`/`Projects/` note), or move the secret to
    the runtime's own secret store (Kaggle Secrets, Colab `userdata`) and read
    it from the environment — rebuild `MANIFEST.sha256`, and re-run the check
    until it exits 0.
  - **exit 1** (`error`) → the check did not complete; treat it as **not
    clean** and do not transfer. Fix the cause (bad path, unreadable file) and
    re-run.
- Transfer the bundle by whatever the runtime supports — dataset upload, file
  copy, or a throwaway scratch repo that is **not** the vault. In the runtime,
  run `sha256sum -c MANIFEST.sha256` and re-check the `dependencies_hash` before
  any training starts.
- Record in `## Resultado` which files were transferred, the bundle's
  manifest hash, and that `check_bundle.py` ran on that exact bundle with its
  final `status` (plus any `warn` findings, path + kind). If the bundle layout had to differ from anything stated in the
  frozen `## Manifiesto de entorno`, that difference is a `## Enmiendas` entry,
  not a silent adjustment.

**Where it runs: `runtime: local | kaggle | slurm`.** The preregistration
fixes the compute target in the experiment note's frontmatter (`runtime:`,
or `environment.runtime:`), frozen with everything else:

- `local` — this machine, in this session, after the researcher's approval.
- `kaggle` — Kaggle GPU through the Kairo backend (below).
- `slurm` — the researcher's HPC cluster through the Kairo backend: the
  backend uploads the bundle by SSH, submits it with `sbatch`, polls
  `squeue` / `sacct`, downloads, verifies and archives. Same two modes as
  Kaggle, same bundle, same `bundle_contract.py check`; set `accelerator` to
  `none` unless the frozen manifest names one of the listed accelerators.
  You never run `ssh`, `scp`, `sbatch` or `scancel`, and cluster credentials
  are not available to you.

Running on a target other than the declared one is not a switch: it changes
the environment manifest, so it is a `## Enmiendas` entry decided by the
researcher. When an older preregistration declares no runtime, record in
`## Resultado` where it ran (**importante** if missing). Compute targets and
how to add one: `docs/compute-targets.md`.

**Kaggle through the Kairo backend (two modes).** When the Kairo interface
drives a Kaggle run, this skill is invoked twice, and the backend does the
part in between: upload, push, polling, download. Credentials never enter
your session. The backend holds the Kaggle token and strips every `KAGGLE_*`
variable from agent sessions.

- **Prepare mode** — the prompt names a run directory `<run_dir>` outside the
  vault. Do step 0 and the step 1 pre-flight checks, then build the transfer
  bundle above in `<run_dir>/bundle/` with its `MANIFEST.sha256`. Write
  `<run_dir>/bundle.json` (`kairo/kaggle-bundle@1`, the fields
  `scripts/kaggle/bundle_contract.py` validates):
  - the run's trace fields: `experiment`, `hypothesis`, `run_id`, `role`,
    `rung`, `attempt`, `retry_of`, `seeds`, `cell`, `plan_index`,
    `config_hash`;
  - `entry`: the frozen command as an argv, run from the bundle root;
  - `accelerator`, `enable_internet` and `max_wallclock_s`, from the frozen
    manifest and stopping rule. Internet is `false` unless the preregistration
    says otherwise;
  - `estimated_gpu_h`, from `cost_estimated`;
  - `outputs`: globs of the result files the analysis needs.

  Then run
  `python "${CLAUDE_PLUGIN_ROOT}/scripts/kaggle/bundle_contract.py" check --run-dir <run_dir>`.
  It must print `"ok": true`. Anything else, you fix it or you report it; you
  never hand over a bundle that does not check. **Do not** write trace-index
  entries, upload anything, or run the experiment in this mode. Stop and
  report the run directory.
- **Analyze mode** — the prompt names the run and the vault folder where the
  backend archived its outputs, `Experimentos/resultados/E-XXXX/<run_id>/`,
  with `result.json` and `run.log`. The backend has already written the run's
  trace-index record through the backfill path: one `end` entry with
  `provenance.backfilled: true` and its sources (the kernel, the sha256 of its
  `result.json`, the bundle manifest). It carries the kernel's own times, or
  `unknown`, bracketed by `started_after` / `ended_before` as the backend
  observed them. It also carries `entered_analysis: null` and the archived
  artifacts. Run steps 3–7 on those outputs:
  - sanity checks;
  - validity;
  - the frozen analysis, applied mechanically;
  - `E-XXXX.analysis.json`;
  - cost calibration with the GPU-h the backend recorded;
  - the log.

  Settle whether the run entered the analysis with
  `trace_index.py correct --seq <end seq> --set entered_analysis=<true|false>`,
  plus the exclusion reason and source when false, exactly as step 1b
  requires. Never edit the index. Then commit and hand off (step 8) as usual.

Capture:

- **stdout + stderr** — streamed to the log file (step 7).
- **wall-clock time** — always.
- **resources** — peak memory / CPU where the platform provides it
  (`/usr/bin/time -v` on Linux/macOS; a sampling loop on Windows); otherwise
  wall-clock only, and note the limitation in the log.

### 3. Sanity checks

| Check | Passes when |
|---|---|
| Completed cleanly | process exited 0, no errors/exceptions in stderr |
| Control reproduced | the control condition matched the cited known result within the tolerance stated in `## Diseño` / `## Umbral de invalidez` |
| Result plausible | the primary metric landed inside the plausible range from `## Predicción` / `## Umbral de invalidez` |
| No data leakage | **(a)** train / test / validation split files share no IDs — hash-compare the ID sets, zero intersection; **(b)** for time-series or temporally-ordered data, every test timestamp is strictly after every training timestamp; **(c)** a near-duplicate scan between splits (row hash, or embedding cosine above a stated threshold) finds no matches |

Fill the note's `sanity_checks:` fields from these — `baseline_reproduces`,
`loss_decreases`, `no_data_leakage`, `seed_controls_variance`; leave any check the
experiment gives no signal for at its placeholder.

A **failed leakage check is infrastructure-type invalidity** — handle it exactly
like the other sanity checks in step 4 (retry up to 2×, then
`experiment_validity: invalid` + `needs_human_review: true`). Never continue to
analysis with a leak present.

### 4. Validity

- **Any sanity check fails as an infrastructure / data-integrity failure** (crash,
  OOM, missing file, network error, non-deterministic blow-up, **data leakage
  detected**) → `experiment_validity: invalid`; **auto-retry the run up to 2 more
  times** (3 attempts total). Each attempt is traced (step 1b): the failed one
  ends `crashed` / `invalid`, and each retry starts under a new run id with
  `--retry-of`. Still failing →
  **stop**, set `status: completed`, `experiment_validity: invalid`,
  `needs_human_review: true`, and flag for human review. Do **not** run analysis.
  If all 3 attempts failed identically and deterministically, say so in the flag —
  it looks like a real result, not infrastructure.
- **All sanity checks pass** → `experiment_validity: valid`; continue.

### 5. Mechanical analysis

Apply **exactly** the frozen `## Plan de análisis`. Branch on the frozen
`analysis_plan` — do not compute or reason about significance yourself:

**`analysis_plan: frequentist`** — the two-proportion z-test:

```
python ${CLAUDE_PLUGIN_ROOT}/scripts/analysis/two_proportion_test.py X1 N1 X2 N2 \
    --alpha <frozen alpha> \
    --direction <increase|decrease from the frozen prediction> \
    --min-effect <frozen T_apoyo> --floor-effect <frozen T_refuta> --json
```

Take `risk_difference` / `cohens_h`, `p_value`, and `verdict` verbatim.

**`analysis_plan: frequentist`, `metric_kind: one_proportion`** — one rate
against the frozen p0 (no control group):

```
python ${CLAUDE_PLUGIN_ROOT}/scripts/analysis/one_proportion_test.py X N \
    --p0 <frozen p0> --alpha <frozen alpha> \
    --direction <increase|decrease from the frozen prediction> \
    --min-effect <frozen T_apoyo> --floor-effect <frozen T_refuta> --json
```

Take `p_hat`, `effect`, `ci`, `p_value` and `verdict` verbatim; `effect` and
`se` are what `combine_effects.py` pools.

**`analysis_plan: frequentist`, `metric_kind: continuous`** — the difference of
means, on the per-seed (per-run) values the code wrote:

```
python ${CLAUDE_PLUGIN_ROOT}/scripts/analysis/mean_difference.py \
    --treatment-file <values, one per line> --control-file <values> \
    --alpha <frozen alpha> [--paired] [--log] \
    --direction <increase|decrease from the frozen prediction> \
    --min-effect <frozen T_apoyo> --floor-effect <frozen T_refuta> --json
```

`--paired` / `--log` exactly as frozen (paired seeds; a ratio metric). Take
`effect` (or `ratio` with `--log`), `ci`, `p_value`, `standardized_effect` and
`verdict` verbatim; `effect` and `se` are what `combine_effects.py` pools.

**`analysis_plan: frequentist`, `metric_kind: logistic_contrast`** — the
contrast of two logistic-regression moves, on a CSV with one row per instance
(the 0/1 outcome, the predictor columns and, if frozen, the strata column):

```
python ${CLAUDE_PLUGIN_ROOT}/scripts/analysis/logistic_contrast.py \
    --data <runs.csv> --outcome <column> --predictors <c1,c2,...> \
    --a <NAME:FROM:TO> --b <NAME:FROM:TO> --alpha <frozen alpha> \
    [--direction-a <increase|decrease>] [--strata <column>] \
    --ridge <frozen> --n-boot <frozen> --seed <frozen> \
    --min-effect <frozen T_apoyo> --floor-effect <frozen T_refuta> --json
```

Every flag exactly as frozen. Take `move_a`, `move_b`, `effect` (D), `ci`, `se`
and `verdict` verbatim. D is in log-odds; `effect` and `se` are the inputs
`combine_effects.py` takes, with the caveat that `se` is a bootstrap sd.

**`analysis_plan: bayesian`** — the Beta-Binomial Bayes factor:

```
python ${CLAUDE_PLUGIN_ROOT}/scripts/analysis/bayes_factor_proportions.py X1 N1 X2 N2 \
    --prior-a <frozen prior a> --prior-b <frozen prior b> \
    --direction <increase|decrease from the frozen prediction> \
    --bf-threshold <frozen bf-threshold> --json
```

Take `bf10`, `bf01`, `risk_difference`, and `verdict` verbatim — `risk_difference`
is the mechanical source for `result.effect` in the bayesian branch, matching
how `risk_difference` / `cohens_h` sources it in the frequentist branch above.

If the frozen plan names a test with **no script available**, stop and report
the missing tool — do not eyeball it.

Write into the note's `result:` frontmatter: `effect` (point estimate +
interval), `p_value` (`frequentist`) or `bayes_factor` (`bayesian` — the
script's `bf10`), and `verdict`, mapping the script's short string to the
enum (same mapping regardless of which script produced it):

| script | `result.verdict` |
|---|---|
| `apoya` | `apoyada` |
| `refuta` | `refutada` |
| `inconcluso` | `inconclusa` |

(`evidencia_mixta` only if the frozen plan named >1 primary metric and they
conflict.) Add a `## Resultado` section (new content, not a frozen edit) with the
exact command run, the full script output, and the mapped verdict.

**Analysis record — generated, never typed.** Settle the trace first (every
run's `end`, with `entered_analysis`), then produce
`Projects/<slug>/Experimentos/trazas/E-XXXX.analysis.json` (`kairo/analysis@1`)
by running the frozen analysis command **through** the record writer, instead
of running the analysis script on its own:

```
python ${CLAUDE_PLUGIN_ROOT}/scripts/analysis/analysis_record.py build \
    --experiment <E-XXXX.md> --metric-name "<the frozen primary metric's name>" \
    [--cell <factor>=<value> ...] [--estimator <as frozen>] [--interval-method <as frozen>] \
    [--param <name>=<number> ...]   # other frozen constants the code applied (validity caps…)
    [--input <archived output the counts come from> ...] \
    -- <the analysis script>.py <its frozen arguments>
```

It runs the script, and takes the result, the CI, the thresholds and every
numeric constant from that run, and `runs_in_analysis` / per-cell
`n_completed` (traced runs, never units or programs) from the trace index. You
never write or edit the JSON. A result, a classification or a count is
**never** a `--param`: a parameter is a number the frozen plan fixed before the
data. Choices such as `--direction` are recorded as options, not parameters.
Use the printed result for `## Resultado`.

**When the record is wrong, rebuild it** — the same command plus
`--reason "<what was wrong>"`. The old record is appended unchanged to
`trazas/E-XXXX.analysis.history.jsonl`, the new one names the revision it
supersedes, and the pitfall audit reports every revision (and a verdict that
changed between revisions). That is the correction path; never edit the file.
If the trace was what was wrong, fix it first with `trace_index.py correct`.

`update-confidence` refuses to decide an evidence edge without this record
(pitfall audit, `crítico`), and the audit re-runs the recorded command: a record
that does not reproduce, or whose inputs changed, is `crítico`. Build it for
invalid runs and rungs too: it records what the analysis saw.

### 6. Cost / time calibration

Record `cost_actual` and actual wall-clock, and in `## Resultado` note them
against `cost_estimated` (the figure shown before approval) — e.g.
`estimado 2.0 GPU-h → real 3.1 GPU-h (+55%)`. This is the calibration signal for
future estimates.

### 7. Log and report

- Write the full run log (stdout+stderr, timings, resources, retry attempts) to
  **`Projects/<slug>/Experimentos/logs/E-XXXX.log`** (create `logs/` if missing).
- Run `trace_index.py verify --index <…/trazas/index.jsonl> --git`. It must
  exit 0, and every attempt of this experiment must have an `end` entry.
- Set `status: completed`. Commit the note + log + `trazas/` (index, analysis
  record) + archived outputs: `Run E-XXXX: <verdict>` (or
  `Run E-XXXX: invalid (flagged)`).
- **Report back only:** `experiment_validity`, `result` (effect + p-value),
  `verdict`. Not the log. Example:

  ```
  E-0007 — validity: valid | effect: risk diff +0.043 (95% CI 0.01–0.08), p = 0.011 | verdict: apoyada
  ```

### 8. Hand off the hypothesis transition to `update-confidence`

This skill does **not** touch hypothesis `status`, `history`, `_digest.md`, or
`Estado-del-arte.md`. It calls `update-confidence`:

- **Run started** (already done at the end of step 1): trigger
  `preregistrada → en_experimento`, payload = hypothesis id + experiment id.
- **After a valid analysis** (step 5 done, `experiment_validity: valid`): trigger
  `evidence result`, payload = hypothesis id, experiment id, the mechanical
  verdict (`apoyada` / `refutada` / `inconclusa`), and the effect estimate + CI
  (or SE) from `## Resultado`.
  `update-confidence` owns everything downstream: gathering *all*
  `experiment_validity: valid` linked experiments, checking `linea_publicacion`,
  running `combine_effects.py`, and deciding
  `apoyada` / `refutada` / `inconclusa` / `evidencia_mixta` (and spawning the
  moderator hypothesis on `evidencia_mixta`). Do not pre-compute that verdict
  here — one experiment's mechanical verdict is an **input**, not the outcome.
- **Invalid / flagged** (step 4 exhausted retries): pass **no** trigger. The
  experiment note carries `experiment_validity: invalid` + `needs_human_review:
  true`; the hypothesis stays where it is.
- **`secondary_hypotheses` (if any):** the `evidence result` trigger fires for the
  **primary `hypothesis:` only**. For each secondary hypothesis, record the
  observed collateral outcome under `## Evidencia colateral` in `## Resultado` —
  do **not** fire `update-confidence`, do **not** add this experiment to that
  hypothesis's `linked_experiment` (it belongs in `collateral_evidence:` at most).
  Non-confirmatory by construction.
- **Exploratory rung (`role: exploratory`):** fire **no** `update-confidence`
  trigger, valid or not. Instead settle the rung's `Claims/` node (created by
  `preregister-experiment` at `pendiente`; its `source:` is this experiment) with
  the single claim writer, then refresh the ledger:
  ```
  python ${CLAUDE_PLUGIN_ROOT}/scripts/ledger/claim_status.py set \
      --note <Projects/<slug>/Claims/C-XXXX.md> --status <probado|refutado|fallido> \
      --by run-experiment --evidence "<E-XXXX: validity, verdict, effect — one line>"
  python ${CLAUDE_PLUGIN_ROOT}/scripts/ledger/build_graph.py --vault <vault> --project <slug> --write
  ```
  Mapping: valid run, relaxed prediction held → `probado`; valid run, relaxed
  prediction contradicted → `refutado`; invalid run / did not complete /
  instrument failed → `fallido`. A failed or refuted rung is recorded exactly
  like a passing one — it is often the most useful rung — never skipped, never
  re-run silently until it passes. Write the `## Resultado` of the claim note
  (`## Resultado` / `## Qué informa` body sections) with the exact analysis
  output, as for the experiment note.

### 9. Frontier map and what is left pending

After the result is recorded (and after `update-confidence` returns, when step
8 fired it):

- **Frontier.** The map's «nuestro» layer reads the project's hypotheses and
  experiments. If `update-confidence` already rebuilt it in this run, skip;
  otherwise (an exploratory rung, an invalid run, no trigger) rebuild it only if
  both `Projects/<slug>/Frontera/mapa.yaml` and
  `${CLAUDE_PLUGIN_ROOT}/scripts/frontier/frontier.py` exist:
  `python ${CLAUDE_PLUGIN_ROOT}/scripts/frontier/frontier.py build --vault <vault> --project <slug>`,
  and commit `Frontera/` with the run. No frontier → nothing to do.
- **Pending.** Run
  `python ${CLAUDE_PLUGIN_ROOT}/scripts/ledger/next_steps.py --vault <vault> --project <slug>`
  and add its `importante` / `crítico` lines, in one or two sentences, after
  the one-line report of step 7 (e.g. «E-XXXX completed sin adjudicar» when
  step 8 could not fire update-confidence). Report only.
- The run's times in `trazas/index.jsonl` (step 1 / 7) are what
  `scripts/estimate/hypothesis_cost.py` later quotes as the measured basis for
  the cost of similar hypotheses — another reason they must be the runtime's
  real UTC times, never estimates.

## Common mistakes

- **Firing `update-confidence` for an exploratory rung, or hiding a failed
  one.** Rungs never move hypothesis status and never enter `combine_effects.py`;
  their outcome goes to their `Claims/` node via `claim_status.py`, failed ones
  included.
- **Running despite a hash mismatch.** Pre-flight mismatch = stop, no execution.
- **Reasoning about significance in prose.** Call the script; copy its numbers and
  verdict.
- **Calling the wrong script for the frozen `analysis_plan` / `metric_kind`.**
  `frequentist` -> `two_proportion_test.py` (proportion) or
  `one_proportion_test.py` (one_proportion) or
  `mean_difference.py` (continuous) or `logistic_contrast.py` (logistic
  contrast); `bayesian` -> `bayes_factor_proportions.py`.
  The frozen fields decide which one runs, not which one is more familiar
  (`pitfall-audit` blocks a mismatch as `crítico`).
- **Applying your own "does this support it?" judgment.** The frozen threshold
  decides, not you.
- **Editing a frozen section to reflect what actually happened.** New content goes
  in `## Resultado`; deviations go in `## Enmiendas`.
- **"Improving" the frozen design while coding it.** The code transcribes the
  frozen formulas exactly (step 0). A cleaner/better variant is not the frozen
  design.
- **Silently defaulting on an ambiguous frozen spec — especially under deadline.**
  Genuine ambiguity → dated `## Enmiendas` entry + a severity-tagged question to
  the researcher, then wait for the answer.
- **Flagging a `crítico` risk like a `menor` one.** A choice that can invalidate
  the run or burn the budget gets its own callout, not a bullet in a list.
- **Editing hypothesis `status` / `history` / `_digest.md` inline.** This skill
  never does that — it fires the `update-confidence` triggers
  (`preregistrada → en_experimento`, then `evidence result`).
- **Pre-computing the hypothesis verdict from one run.** The mechanical verdict is
  an input to `update-confidence`, which decides `apoyada` only after a second
  independent valid experiment.
- **Firing `evidence result` for a `secondary_hypotheses` entry.** Only the
  primary `hypothesis:` gets the trigger; secondary evidence is collateral, goes
  in `## Evidencia colateral`, and never moves a hypothesis's status.
- **Continuing to analysis with a leak.** A failed "No data leakage" check is
  invalidity — retry then flag, same as the other sanity checks.
- **Retrying a deterministic non-infra sanity failure forever.** 2 retries, then
  flag for human review.
- **Dumping the full log into the report.** Report validity + result + verdict;
  the log lives in the file.
- **Guessing the run command.** No unambiguous entrypoint → ask.
- **Cloning `vault/` or giving it a git remote to run on Kaggle/Colab.** The
  vault stays local. Ship a flat, self-contained bundle of just the experiment's
  own files (scripts + `E-XXXX.data.json` + lockfile + `MANIFEST.sha256`).
- **Running with a tool whose hash doesn't match the prereg**, or editing a
  tool's code "just to make it fit". Pre-flight mismatch = stop; a tool that
  can't express the frozen design is a `crítico` question.
- **Shipping a script that hard-codes a vault path.** Bundled scripts resolve
  inputs from `Path(__file__).parent`; a vault-tree dependency breaks the run on
  any external runtime.
- **Tracing only the runs that worked.** Every attempt gets a `start` and an
  `end` entry: crashes, aborts, retries, rungs, pilots, and runs that were never
  launched. A run missing from the trace, or excluded without a frozen rule, is
  `crítico` in the pitfall audit that `update-confidence` runs.
- **Editing `trazas/index.jsonl`.** Corrections are new entries
  (`trace_index.py correct`). `verify` detects any edited, deleted or reordered
  line.
- **Leaving the analysed outputs on the runtime.** Archive them with their
  sha256. Otherwise nobody can re-derive the analysis.
- **Transferring a bundle without a clean `check_bundle.py` run** — or after
  exit 1, or after editing the bundle since the last clean run. Exit 2 is
  `crítico`; exit 1 is not clean either.

## Related

- `Scripts/experiments/E-XXXX/` — the self-contained experiment code directory
  (scripts + frozen `E-XXXX.data.json` + `E-XXXX.deps.txt`); also the transfer
  bundle for external runtimes (step 2).
- `${CLAUDE_PLUGIN_ROOT}/scripts/analysis/two_proportion_test.py` — the
  `frequentist` mechanical test for step 5. `--help` documents the three-way
  verdict and thresholds.
- `${CLAUDE_PLUGIN_ROOT}/scripts/analysis/bayes_factor_proportions.py` — the
  `bayesian` mechanical test for step 5. `--help` documents the Bayes factor
  and verdict thresholds.
- `${CLAUDE_PLUGIN_ROOT}/scripts/analysis/mean_difference.py` — the
  `frequentist` test for a `continuous` metric (Welch / paired t, `--log` for
  ratios), same three-way verdict.
- `${CLAUDE_PLUGIN_ROOT}/scripts/analysis/logistic_contrast.py` — the
  `frequentist` test for `metric_kind: logistic_contrast` (bootstrap CI of the
  difference between two moves of a logistic regression), same three-way verdict.
- `${CLAUDE_PLUGIN_ROOT}/scripts/paper_to_tool/tool_hash.py` — the pre-flight
  check of every `environment.tools` hash (step 1); tools are built by
  `paper-to-tool`.
- `${CLAUDE_PLUGIN_ROOT}/scripts/traces/trace_index.py`: the append-only,
  hash-chained index of every run attempt (step 1b). `pitfall-audit` reads it
  together with `trazas/E-XXXX.analysis.json` (step 5).
- `${CLAUDE_PLUGIN_ROOT}/scripts/security/check_bundle.py` — the isolation
  check every external-runtime transfer bundle passes before it leaves this
  machine (step 2). Its docstring documents every finding `kind`.
