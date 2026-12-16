# Checklist de verificación y cierre por tarea (spec 013)

> Protocolo de 7 pasos: `spec.md` → `plan.md` → `tasks.md` → `implementer` →
> `verifier` independiente en contexto fresco → convergencia → merge humano.
> Aplica a cada tarea funcional de la spec 013 y sirve de referencia para las
> specs gobernadas siguientes.

1. **Antes de implementar:** criterios EARS de `spec.md` y tarea de `tasks.md`
   leídos; `docs/constitution.md` respetada; presupuesto y techo de la tarea
   comprobados; cambios de otras tareas o borradores ajenos fuera del staging
   identificados; si hay ambigüedad de alcance, se reporta al orquestador en
   lugar de inventarla.
2. **Implementación (`implementer`):** lógica de negocio en módulos pequeños y
   comprobables (`ai_extraction/`), notebooks y CLI solo coordinan entradas y
   salidas; solo biblioteca estándar + PySpark existente (cualquier dependencia
   nueva exige justificación documentada); tests nuevos cubren el criterio y un
   caso de borde; sin secretos ni PII en el repositorio, logs ni evidencias;
   identificadores y comentarios de código en inglés, documentación y mensajes
   al usuario en español. El implementador escribe código y tests y puede
   ejecutar la prueba en vivo, pero no verifica su propio trabajo.
3. **Evidencia:** fila en `evidence.md` (fecha, tarea, comando o prueba,
   resultado, identificador y coste) y fichero de evidencia en `evidence/`; los
   costes reales no verificados se marcan `[NO VERIFICADO]`, y los tokens/coste
   estimados por longitud se identifican como tales; no se guardan PAT, SAS,
   API keys, secretos ni datos personales.
4. **Verificación independiente (`verifier` en contexto fresco):** alcance
   explícito de lo revisado y de lo excluido (incluido el staging selectivo);
   el verificador no modifica código ni archivos de la tarea y solo escribe su
   propio informe `verifier-T-XX.md`; no usa red, clúster, SQL warehouse ni
   credenciales (coste 0 €); revisa el diff real contra `spec.md`, `plan.md`,
   `tasks.md` y `docs/constitution.md`; ejecuta tests locales y CLI sin red;
   emite veredicto `APTA`, `APTA CON CAMBIOS` o `NO APTA` con hallazgos por
   severidad (`BLOQUEANTE`, `MAYOR`, `MENOR`, `INFO`), evidencia y sección
   `[NO VERIFICADO]`. Ningún `BLOQUEANTE` abierto permite cerrar la tarea ni su
   commit; los `MAYOR`/`MENOR` se corrigen o quedan registrados con
   responsable y tarea posterior; no se declara `Verde` un RF sin comando,
   evidencia y diff revisado.
5. **Convergencia:** actualizar la matriz `RF → comando/prueba → evidencia →
   estado` de `convergence.md` y el historial de verificaciones; ejecutar
   `python databricks_notebooks/ai_extraction/cli.py convergence --check specs/013-Governed-AI-Extraction/convergence.md`
   y comprobar rc 0; los RF con comprobación real pendiente quedan `En curso`
   con nota `[NO VERIFICADO] ... hasta T-12`; en cierre de spec, `--require-green`
   sobre los RF en verde o con desviación aprobada.
6. **Commit, parada y publicación:** un commit atómico por tarea solo tras la
   comprobación en verde, con staging selectivo (nunca `git add -A` si hay otra
   tarea o borradores en el working tree; excluir borradores y cambios de otras
   tareas); revisar `git log -p` al cerrar cada grupo de tareas (~5) y en los
   puntos de parada de la spec (T-02, T-05, T-08, T-13 y cualquier parada
   explícita), sin continuar sin petición de la persona. El push de la rama se
   hace sin consentimiento previo (si surge una duda que deba resolver la
   persona, se le pregunta y se hace el push tras aplicar su respuesta); el
   **merge a `main`, el tag y el borrado de la rama solo con petición explícita
   de la persona**; el commit local es el checkpoint y el merge a `main` no
   borra la rama ni la etiqueta.
7. **Comprobación real antes de cerrar spec:** ejecutar el comando real de
   RF-14/T-12 (run programado, refresh completo de Power BI con warehouse
   `STOPPED` antes y después, dashboard y coste registrado) y registrar la
   evidencia; si falla, corregir dentro de la misma spec y su rama y repetir;
   no abrir una spec nueva para parchear un objetivo incumplido de otra; merge a
   `main`, tag `spec-NNN`, borrado de rama y `git worktree remove` solo con
   petición explícita de la persona y tras la comprobación real en verde.
