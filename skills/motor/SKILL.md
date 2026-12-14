---
name: motor
description: Use when the researcher wants Kairo's autonomous discovery engine (kairo-motor) to search for better programs on a problem with a cheap deterministic score — "lanza el motor sobre X", "¿cómo va el motor?", "informe del motor", "exporta el candidato N del motor", "añade un problema al motor", "busca problemas para el motor desde el mapa de frontera". The engine runs unattended (generator ↔ deterministic verifier ↔ SQLite archive, Docker sandbox without network, subscription only, pauses itself at the usage limit). The score never comes from a model. A record only enters Kairo after the engine reproduces its score outside the loop, and then as the starting claim of hypothesis-cycle — never as a result.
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

## From a project's frontier map to frozen problems

The engine's problem selector (`motor investigar`) can start from a Kairo project.
The engine still never reads the vault: Kairo hands it seeds and a literature search.

1. **Frontier map.** The project needs `Frontera/mapa.json` (`kairo:frontier-map`).
2. **Seeds.** Pure code, no model:

   ```bash
   python "${CLAUDE_PLUGIN_ROOT}/scripts/frontier/semillas_motor.py" --vault <vault> \
       --project <PROJ-XXX|slug> --dominio <domain> [--max-huecos 4]
   ```

   It writes `<vault>/Projects/<slug>/Motor/semillas.toml`. It refuses any path inside
   the plugin repository. The seeds are:
   - `hueco`: the prioritised gaps, with cells, axis values and the mark's reason;
   - `frontera`: axes and best known results, plus stated limitations;
   - `anomalia`: `contradice` relations and our refuted hypotheses;
   - `capacidad`: the engine itself.

   Each seed carries `procedencia` (ids only). Gap and frontier seeds also carry the
   best published result per aspect (`referencias`). Commit the file in the vault
   repo, never push the vault.
3. **Funnel**, from `$KAIRO_MOTOR`, in foreground chunks of under 8 minutes. Relaunch
   the same command until it ends or stops for a recorded reason:

   ```bash
   python -m motor.cli investigar <campaign> --semillas <that toml> --max-trabajos 8 --k 2 \
       --max-llamadas 15 --max-minutos 7 --max-candidatos 4
   python -m motor.cli investigar estado <campaign>
   ```

   The stages run in order: generate → filter → critic → repair → tournament →
   **novelty** → briefs → `plantear` → probe → allocation → calibration.

   The novelty stage runs this plugin's `scripts/search/lit_search.py` as a
   subprocess (`KAIRO_LIT_SEARCH`, `KAIRO_PLUGIN` or `--lit-search`). An isolated
   judge then reads the abstracts as untrusted data. Its verbatim sentence is
   checked by code:
   - `total`: the idea is dropped before `plantear`;
   - `parcial`: the idea goes on, flagged in its brief;
   - no search or no network: `sin_comprobar`, written into the brief. Never treat
     that as novel.
4. **Two references.** A frozen problem compares against two things:
   - `plantear`'s own baseline (`[referencia]`);
   - when the idea measures an aspect of the map, the published best result
     (`[referencia_publicada]`).

   `comparable = true` only when a judge found the same quantity under the same
   conditions. Otherwise the published value is informative and is never reported as
   beaten. `estado`, `informe` and `investigar estado` show both.
5. **Export** a winning record exactly as above (`exportar`). It enters Kairo as the
   starting claim of `hypothesis-cycle`, never as a result.
6. **Fidelity.** A drafted problem can drift from its idea (a concrete instance turned
   into many generated cases, an exact question into a heuristic against a weak bound).
   `plantear` has a `fidelidad` gate and `investigar` a `fidelidad` stage. When it says
   `deriva`, the idea's novelty check does not cover the frozen problem: quote the
   problem's own novelty line from `investigar estado`, never the idea's.
7. **State of the art.** Before freezing, `plantear` has an `estado_del_arte` gate. A
   judge with web search and page fetch only looks for the best published result for
   the problem and compares it with what the base achieves. A better result blocks the
   attempt only when its quote is found, character for character, on the downloaded
   page. On the last attempt the problem freezes anyway, with `[estado_del_arte]
   base_por_debajo = true` in `problema.toml`. When that table is there, beating the
   base is not a new result: compare with its `mejor_conocido`.

## Rules

1. **The score is the verifier's.** Never restate a candidate's quality from its
   code, its explanation or a model's opinion. Quote the archive (`estado`,
   `informe`).
2. **A mean is not a comparison.** A `calidad` score is the mean of a per-case scale
   that each problem defines. Its `[escala]` says what 0, the tie with the strongest
   known base, and 1 mean. Before saying a candidate "beats" anything, read the
   exported note's `## Qué significa la nota` and `## Caso a caso`, and take the
   starting claim from the per-case counts, not from mean versus reference. With no
   `[escala]`, claim nothing beyond the drafted reference.
3. **A record is not a result.** `exportar` refuses unless the score reproduces
   outside the loop with the same frozen problem. Its note is the *starting claim*
   for `kairo:hypothesis-cycle` (or `kairo:theorem`). From there the normal path
   applies: preregistration on fresh data, replication, `update-confidence`.
4. **Novelty flags are for the human.** This covers both the engine's check on a
   record and the funnel's check on an idea.
   - `posible_amenaza` comes with a verbatim quote: show it.
   - `cita_no_verificada` means the judge's quote was not in the abstract or on the
     downloaded page, so it counts as nothing.
   - The record check has two passes, literature APIs and a web pass with the same
     quote check, and reports the more severe verdict. The web pass also covers
     repositories, release notes and blogs. Its source is in the event's `web` field.
5. **New problems** are written in the engine repo, never in this plugin. Each
   needs:
   - `problema.toml`, `enunciado.md`, `verificador.py` (deterministic `check` and
     `score`) and `runner.py`;
   - `datos/` with `dev` and a private `heldout`;
   - `buenas/` and `malas/` (empty output, NaN, forged output lines, reading the
     data, network, memory, infinite loop);
   - `sota.csv`.

   Then `motor congelar`, and `motor comprobar` must pass. A problem without
   failing `malas/` is not accepted.
