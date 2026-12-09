---
name: motor
description: Use when the researcher wants Kairo's autonomous discovery engine (kairo-motor) to search for better programs on a problem with a cheap deterministic score — "lanza el motor sobre X", "¿cómo va el motor?", "informe del motor", "exporta el candidato N del motor", "añade un problema al motor". The engine runs unattended (generator ↔ deterministic verifier ↔ SQLite archive, Docker sandbox without network, subscription only, pauses itself at the usage limit). The score never comes from a model. A record only enters Kairo after the engine reproduces its score outside the loop, and then as the starting claim of hypothesis-cycle — never as a result.
---

# Motor (descubrimiento verificable)

> **Profile.** Before anything else run `python "${CLAUDE_PLUGIN_ROOT}/scripts/models/kairo_profile.py" check motor`; exit 3 means the `literatura` profile is active (`KAIRO_PROFILE`): give the researcher its one-line message and stop.

## What it is

`kairo-motor` is a separate, private repository (path in `KAIRO_MOTOR`, default
`~/code/kairo-motor`). It is **not** part of this plugin and knows nothing about the
vault. It loops: pick parents from the archive → `claude -p` writes a candidate
(no tools, subscription only) → the candidate runs in Docker (no network, CPU,
memory, PID and time limits, read-only) → the problem's frozen verifier scores
it **on the host** → everything goes to `runs/<problem>/archivo.sqlite`.

- Held-out data never reach a prompt. A candidate is scored on held-out only when
  it beats the best dev score.
- Beating the problem's reference on held-out triggers the novelty check:
  - arXiv and OpenAlex, with the raw responses kept;
  - a judge that must quote the abstract verbatim, and the quote is checked by
    code.

  That check only flags. It never changes a score.
- At the subscription's usage limit the engine pauses until the reset and goes on
  by itself. There is no spending cap: that was the researcher's decision.

## Commands (run from `$KAIRO_MOTOR`)

| Ask | Command |
|---|---|
| Is a problem sound? | `python -m motor.cli comprobar problemas/<id>`: every `buenas/` must score and every `malas/` must fail |
| Launch | `python -m motor.cli run problemas/<id> --trabajadores 2` |
| Stop cleanly | create `runs/<id>/parar`; it finishes what is in flight |
| Status | `python -m motor.cli estado problemas/<id>` |
| Report | `python -m motor.cli informe problemas/<id>`: regenerated from the archive |
| Export a record | `python -m motor.cli exportar problemas/<id> <candidato> --destino <vault>/Projects/<slug>/Motor` |

`run` is long-lived: start it with `run_in_background`, or ask the researcher to run
it in their own terminal. Never run it in a foreground tool call.

## Rules

1. **The score is the verifier's.** Never restate a candidate's quality from its
   code, its explanation or a model's opinion. Quote the archive (`estado`,
   `informe`).
2. **A record is not a result.** `exportar` refuses unless the score reproduces
   outside the loop with the same frozen problem. Its note is the *starting claim*
   for `kairo:hypothesis-cycle` (or `kairo:theorem`). From there the normal path
   applies: preregistration on fresh data, replication, `update-confidence`.
3. **Novelty flags are for the human.**
   - `posible_amenaza` comes with a verbatim quote: show it.
   - `cita_no_verificada` means the judge's quote was not in the abstract, so it
     counts as nothing.
4. **New problems** are written in the engine repo, never in this plugin. Each
   needs:
   - `problema.toml`, `enunciado.md`, `verificador.py` (deterministic `check` and
     `score`) and `runner.py`;
   - `datos/` with `dev` and a private `heldout`;
   - `buenas/` and `malas/` (empty output, NaN, forged output lines, reading the
     data, network, memory, infinite loop);
   - `sota.csv`.

   Then `motor congelar`, and `motor comprobar` must pass. A problem without
   failing `malas/` is not accepted.
