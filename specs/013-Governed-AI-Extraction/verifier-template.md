# Plantilla de informe `verifier-T-XX.md`

El `verifier` (contexto fresco) materializa este informe en
`specs/NNN-.../verifier-T-XX.md` (en la spec 013,
`specs/013-Governed-AI-Extraction/`); el `implementer` no redacta ni modifica
el informe del verificador.

```markdown
# Verificación independiente T-XX — <título de la tarea>

**Fecha:** YYYY-MM-DD. **Verificador:** subagente `verifier` en contexto fresco.
**Rama / HEAD revisado:** `<rama>` (`HEAD` `<sha>`; T-XX en working tree o commit).
**Alcance:** ficheros y hunks revisados; indicar explícitamente lo que queda
fuera (cambios de otra tarea en el working tree, borradores ajenos, etc.).
**Coste de la verificación:** 0 € (sin red, sin clúster, sin SQL warehouse,
sin credenciales).

## Veredicto: APTA | APTA CON CAMBIOS | NO APTA

## Comandos ejecutados

| Comando | Resultado |
|---|---|
| `<comando>` | `<salida resumida / rc>` |

Incluir tests aplicables, `git diff --check`, `git status --short` y, si
aplica, `python databricks_notebooks/ai_extraction/cli.py convergence --check
specs/013-Governed-AI-Extraction/convergence.md`.

## Criterios EARS / tarea

| Criterio | Estado | Evidencia |
|---|---|---|
| `<criterio de spec.md/tasks.md>` | CUMPLE / PARCIAL / NO CUMPLE | ruta:línea, test, salida |

## Hallazgos

- **BLOQUEANTE —** <qué, dónde, por qué impide cerrar/commitear y cómo corregirlo>
- **MAYOR —** <impacto, evidencia y recomendación; corregir o registrar con responsable/tarea>
- **MENOR —** <detalle y corrección sugerida>
- **INFO —** <observación sin acción>

Severidades: un `BLOQUEANTE` abierto impide cerrar la tarea y su commit/merge;
los `MAYOR`/`MENOR` se corrigen o quedan registrados con responsable y tarea
posterior; `INFO` no requiere acción. Si hay correcciones, el verificador emite
una re-verificación explícita con el estado de cada hallazgo y el veredicto
final (sin `BLOQUEANTE` abierto).

## No verificado / riesgos

- `[NO VERIFICADO]` <qué no se pudo comprobar y por qué, con la tarea que lo cierra>

## Reglas del verificador

- Contexto fresco; no modifica código ni archivos de la tarea; solo lee, ejecuta
  tests locales sin red y escribe su propio informe `verifier-T-XX.md`.
- Revisa el diff real de la tarea contra `spec.md`, `plan.md`, `tasks.md` y
  `docs/constitution.md`; comprueba ausencia de secretos/PII y de cambios fuera
  de alcance.
- No usa red, SQL warehouse, cuentas ni credenciales, no gasta tokens ni crea
  clústeres; coste de la verificación 0 €.
- No declara `Verde` un RF sin comando, evidencia y diff revisado.
- Verifica el staging selectivo: los borradores o cambios de otra tarea no
  entran en el commit de T-XX.
- Se detiene y reporta si falta algún dato o evidencia; no inventa resultados
  ni fechas.
```
