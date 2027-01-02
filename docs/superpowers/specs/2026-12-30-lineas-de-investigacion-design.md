# Líneas de investigación — diseño

Fecha: 2026-12-30. Aprobado por el investigador en conversación.

## Por qué

Kairo trataba la hipótesis como unidad de trabajo y el paper como meta. En la
práctica eso fallaba de dos formas:

- un resultado real que no llega a «apoyada» (una medición inconclusa por la
  franja preregistrada) no cuenta para nada;
- nadie pregunta, antes de gastar, qué aprenderíamos que no se sepa ya.

El investigador quiere investigar con una dirección, sin una conferencia en
mente. Escribir un paper es una salida opcional, no el objeto central.

## Objetivos

- Un objeto **línea de investigación** por encima de los proyectos: una
  dirección que dura más que cualquier proyecto concreto.
- Un **registro de hallazgos** de la línea, generado por script desde los objetos
  ya cerrados (hipótesis, mediciones, claims). Los resultados negativos e
  inconclusos también son hallazgos. El modelo no escribe cifras.
- Una **solidez** calculada con reglas a partir del estado de las fuentes.
- Un paso **«¿qué sigue?»** que juzga los candidatos contra la frontera (lo que
  aprenderíamos que no se sabe, qué decidiría cada resultado posible, el coste)
  y los somete al abogado del diablo antes de gastar.
- El **modo paper** como salida aparte: una línea, unos hallazgos y una
  conferencia o revista → qué falta → redacción con los controles existentes.

## No objetivos

- No sustituye a la máquina de estados de las hipótesis ni a los diseños de
  estudio: los hallazgos se leen de ellos, no los reemplazan.
- No mueve ningún estado de ningún objeto.
- No cubre varias líneas por proyecto en la primera versión; un proyecto puede
  alimentar varias líneas.

## Anti-objetivos

- Que el modelo teclee un hallazgo o su cifra.
- Que la línea vuelva a girar en torno a un plazo o una conferencia.

## Enfoques considerados

1. **Objeto del plugin en el vault (elegido).** `Lineas/L-XXXX.md` más
   `Lineas/L-XXXX.hallazgos.jsonl`. Las reglas viven en scripts del plugin, donde
   se hacen cumplir y se prueban; la app los lee.
2. Ampliar las líneas del plan del director de la app. Descartado: están atadas
   a un plan con plazo y resultado «publicable», y sus hallazgos los escribe el
   modelo.
3. Que cada proyecto sea una línea. Descartado: una dirección sobrevive a varios
   proyectos.

## Diseño

**Nota de línea** — `Lineas/L-XXXX.md` (ids del vault entero):
frontmatter `id`, `titulo`, `estado` (`activa | en_pausa | cerrada`),
`proyectos: [PROJ-XXX, …]`, `created`; cuerpo `## Dirección`,
`## Por qué importa`, `## Hallazgos` (bloque generado entre marcadores) y
`## Qué sigue` (escrito por el skill, marcado como juicio de un modelo).

**Registro de hallazgos** — `Lineas/L-XXXX.hallazgos.jsonl`, append-only. Cada
entrada (`kairo/hallazgo@1`): `id` F-NNNN, `tipo` (`experimento | medicion |
demostracion | resultado`), `fuente` (id y ruta), `estado_fuente`, `cifras`
(copiadas del registro de análisis o del bloque de estimación, nunca tecleadas),
`resumen` mecánico, `solidez` 1–4 con sus `motivos`, `clave` (fuente + estado +
sha256 del registro) y `supersedes` cuando la fuente cambió. `harvest` es
idempotente: una fuente sin cambios no añade nada.

Reglas de solidez (primera versión):

| solidez | cuándo |
|---|---|
| 4 | hipótesis `apoyada` (dos experimentos + verificación), o lema/teorema `probado` |
| 3 | hipótesis terminal con un experimento confirmatorio válido y registro generado que reproduce; medición en su estado publicable |
| 2 | lo mismo con registro escrito a mano, resultado intermedio / peldaño, o piloto `explorada` (medido y reproducible, plan sin congelar; etiquetado «piloto, no citable») |
| 1 | cualquier fuente con `needs_human_review: true` (motivo visible) |

**«¿Qué sigue?»** — skill `kairo:line`. `line.py packet` reúne los hallazgos, los
huecos y mejores resultados del mapa de frontera de los proyectos de la línea y
los pendientes de `next_steps.py`. El skill propone 2–4 candidatos, cada uno con
qué aprenderíamos, qué decidiría cada resultado y su coste; el abogado del
diablo (`kairo:critique`) ataca cada uno; `line.py set-next` guarda la sección.

**Modo paper** — fase posterior: elige línea, hallazgos y conferencia o revista;
un panel de revisores dice qué falta; `assemble-manuscript` redacta.
Hecho (v1.38.0): `line.py paper` abre el plan del paper en un proyecto de la
línea y liga solo los hallazgos citables (solidez ≥ 3, ni pilotos ni
exploraciones), y lista los que quedan fuera con su motivo. Qué falta lo dicen
`manuscript.py coverage` y `check-venue`; la redacción sigue en
`assemble-manuscript`.

## Exploraciones (añadido 2026-12-30)

Un paso que se responde leyendo (código, documentación, trackers, datos ya
vistos) no es una hipótesis ni una medición, y se perdía como nota suelta. Es
un objeto propio: `Projects/<slug>/Exploraciones/X-XXXX`, creado por
`line.py explore` desde `templates/exploration-template.md`. Con
`status: cerrada` y un `## Hallazgo` escrito, `harvest` lo recoge como
hallazgo de tipo `exploracion`, siempre solidez 1 y etiquetado «exploratorio»:
lo escribe un modelo y nadie lo adjudica. Un hallazgo cerrado sin `## Hallazgo`
se rechaza.

## Qué queda al constructor

Formato exacto del packet, mensajes, y la integración con la app (que sus vías
cuelguen de una línea y su registro de descubrimientos lea este).
