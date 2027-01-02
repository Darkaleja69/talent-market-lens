# Coste del proyecto — línea base y método

Documento vivo de la spec 009. Registra el método de medición, la línea base y
las decisiones de coste. Se actualiza al cerrar cada hito (T-01, T-10, T-13,
T-15).

## Línea base (2026-10-23)

### Azure Cost Analysis (EUR, 1–23 de octubre)

- **Coste real acumulado: 31,24 €.**
- **Previsión: 50,17 €** (inflada por el pico del 17-oct).
- Reparto diario aproximado, leído del gráfico:

| Días | Coste/día | Lectura |
|---|---|---|
| 1–5 oct | ~0,1 € | días sin warehouse |
| 6–14 oct | ~0,3–0,6 € | job + algún despertar |
| 15–16 oct | ~0,4–0,5 € | job |
| **17 oct** | **~10,6 €** | jornada de depuración con muchas sesiones SQL |
| 18 oct | ~4,5 € | varias sesiones SQL |
| 19–20 oct | ~1,5–2,5 € | job + sesiones |
| 21 oct | ~1,2 € | job + un despertar |
| 22 oct | ~2,7 € | varios runs + sesiones |
| 23 oct | ~0 € | sin uso |

### Databricks Account Console (USD, por semana)

| Semana | Total | `SERVERLESS_SQL` | `JOBS_SERVERLESS` | `JOBS_COMPUTE` | Otros |
|---|---|---|---|---|---|
| 28 sep | ~5,5 $ | ~1,7 $ | ~3,2 $ | ~0,1 $ | — |
| 05 oct | ~3,0 $ | ~2,8 $ | ~0,1 $ | ~0,1 $ | — |
| 12 oct | ~24,0 $ | **~20,5 $** | ~1,2 $ | ~0,8 $ | egress ~1,0 $ |
| 19 oct | ~10,5 $ | **~9,3 $** | ~0,5 $ | ~0,2 $ | egress ~0,4 $ |

> La Account Console está en **USD** y Azure en **EUR**: no se comparan
> directamente. La estructura (qué SKU pesa) sí es comparable.

**Conclusión: el 85–90 % del gasto es `PREMIUM_SERVERLESS_SQL_COMPUTE`, es
decir, el SQL warehouse.** El job clásico es la línea fina.

## Cómo se factura cada cosa

- **SQL warehouse (serverless)**: se factura por **tiempo encendido**, no por
  consulta. `Serverless Starter Warehouse` es **Small = 12 DBU/h**; el
  `auto_stop_mins` mínimo es 10, así que **cada despertar cuesta ~1,29 €**
  aunque la consulta dure tres segundos. Diez consultas separadas más de 10 min
  son diez despertares.
- **Jobs clásicos**: DBU + VM mientras vive el cluster (~0,75 €/h; el run de
  19 min del 22-oct ≈ **0,24 €**).
- **Networking serverless**: `PUBLIC_CONNECTIVITY_DATA_PROCESSED` e
  `INTERNET_EGRESS_EUROPE` (céntimos) más NAT Gateway.
- **Almacenamiento**: `General Block Blob` (céntimos).

## Por qué el pico del 17-oct fue del warehouse y no del job

El 17-oct se ejecutó un run de dev de 337 min, pero en la semana del 12-oct el
SKU de jobs suma ~2 $ y el de SQL ~20,5 $. El coste no vino del run colgado:
vino de **~15 despertares del warehouse** (20,5 $ / 1,4 $ por despertar ≈ 14,6),
típicos de una jornada de depuración con consultas sueltas: abrir el SQL
Editor, contar filas, mirar `DESCRIBE HISTORY`, refrescar Power BI, volver
media hora después y repetir. Cada hueco de más de 10 min reinicia la factura.

Los días sin ninguna consulta al warehouse quedan en **~0,2–0,5 €** (el job),
no en 0,80 €. El importe de 0,80 € citado en la spec corresponde a un día con
al menos un despertar.

## Qué se hace con esto (spec 009)

- ELT **semanal** (domingo 23:00): divide el coste del job por 7.
- **Power BI fuera del warehouse** (T-08/T-09): elimina el 85–90 % del gasto.
- **Warehouse a 2X-Small** (4 DBU/h): aplicado el 2026-10-23 (verificado
  `size=2X-Small`, `state=STOPPED`); cada despertar pasa de ~1,29 € a ~0,43 €.
- **SQL agrupado**: todas las sentencias de una sesión de trabajo en una sola
  ventana de 10 min; para grants y metadatos, API de Unity Catalog (gratis).
- **Presupuesto de 15 €/mes** con alertas al 50 % y 100 % (T-13).

## Método reproducible

1. **Azure Cost Analysis**: últimos 30 días, granularidad diaria, agrupar por
   producto y por recurso. Incluye el resource group gestionado
   (`databricks-rg-…`), donde viven las VMs y discos de los clusters.
2. **Account Console → Usage** (`accounts.azuredatabricks.net`): DBU por SKU y
   día/semana. Es la vista que separa jobs de SQL y de all-purpose.
3. **`docs/costs/billing_by_sku.sql`**: consulta versionada contra
   `system.billing.usage`. Cuesta ~1,29 € por despertar el warehouse, así que
   solo se usa si las dos vistas anteriores no bastan.

## Etiquetas y presupuesto (2026-10-24)

- Presupuesto `talent-market-lens-monthly`: **15 €/mes** en la suscripción, con
  alertas actuales al **50 %** y **100 %**.
- Etiqueta `project=talent-market-lens` en el storage `joboffershns`, el
  workspace de Databricks y el resource group (incluido el gestionado).
- Las etiquetas **no son retroactivas** (el gasto anterior a hoy queda sin
  etiquetar) y **no se heredan** del resource group a los recursos: el RG
  gestionado `databricks-rg-…` (VMs, discos, NAT) es la parte que sigue sin
  etiqueta. El presupuesto es de **suscripción**, así que la alerta cubre todo
  el gasto aunque el desglose por etiqueta esté incompleto.

## Runs de la spec 008 (cerrada el 2026-11-01)

- **T-04 (2026-10-24), one-off del bronce dev:** run `328818148400464` del job
  `dedupe_oneoff` (`933759794529939`), **SUCCESS**, 4/4 tareas, **8 min 58 s**
  (6 min 22 s de arranque + 78 s de indeed + ~25 s por cada una de las otras
  tres). Clúster `D4ds_v4` single node a ~0,75 €/h → **~0,11 €**. Consume el
  **run 1 de 3** del presupuesto de la 008.
- Quedan 2 runs de dev (T-05 ciclo y repetición) y 0 sesiones SQL; gasto de dev
  de la 008 tras la política: ~0,11 € de los ~0,6 € previstos.
- **T-05 A (2026-10-24), ciclo dev:** run `274846748795055`, **SUCCESS**, 8/8
  tareas, **13 min 16 s** (bronce setup 6 m 22 s + exec 1 m 46 s) → **~0,24 €**.
  Consume el run 2 de 3.
- **T-05 B (2026-10-24), repetición por idempotencia:** run `683591523413230`,
  **SUCCESS**, 8/8, **8 min 43 s** (bronce setup 2 m 25 s + exec 1 m 04 s) →
  **~0,11 €**. Consume el run 3 de 3.
- **Cierre de dev de la 008:** 3 runs tras la política (0,11 + 0,24 + 0,11 =
  **~0,46 €**), 0 sesiones SQL; con los 2 runs hundidos de T-03, ~0,94 € en total
  frente al techo de 2,0 €.
- **T-06 one-off de prod (2026-10-24):** run `164560238285705`, **SUCCESS**, 4/4,
  **9 min 11 s** → **~0,11 €** (producción, fuera del presupuesto de dev).
  Deduplicó 53.353 filas históricas en las cuatro tablas de prod.
- **T-06 comprobación real (2026-10-25):** run programado `636564838129029`,
  **SUCCESS 8/8** en **14 min 01 s** (840,9 s; bronce 383 s de arranque + 132 s de
  ejecución; silvers 171–217 s; oro 57 s; exports 37/41 s) → **~0,20 €**
  (la estimación de la 009 daba ~0,24 €; producción, ya en la cadencia semanal
  de la 009) y dashboard publicado por el
  workflow `40276725938`; sin runs manuales.
- **T-10 A (2026-10-25), migración de las silvers en dev:** run `263658658061220`,
  **SUCCESS**, 8/8 tareas, **22 min 18 s** (bronce setup 6 m 52 s + exec 1 m 57 s;
  silvers 9,8–11,8 min; oro 0,87 min; exports 0,53/0,58 min) → **~0,24 €**.
  Consume el **run 1 de 2** del bloque B.
- **T-10 B (2026-10-25), backfill incremental con `repeat_window`:** run
  `186230462263213`, **TIMEDOUT** por el `timeout_seconds: 1800` del job a los
  **30 min 46 s** (bronce en verde en 3 m 29 s; las cuatro silvers canceladas a
  los ~27 min; oro y exports `SKIPPED`) → **~0,24 €**. Consume el **run 2 de 2**
  del bloque B; no se lanza un tercero.
- **T-10 A2 (2026-10-27), repetición del run A con el modo `full` corregido:**
  run `207866361330883`, **SUCCESS**, 8/8 tareas, **14 min 39 s** (bronce 9 m 07 s;
  silvers 2 m 47 s–3 m 46 s; oro 0 m 59 s; exports 0 m 40 s/0 m 43 s) →
  **~0,24 €**. Las silvers vuelven a **2,8–3,8 min** (T-05: 2,8–3,6); el total
  queda 1,4 min por encima de T-05 por el lote de bronce de dos días, no por el
  código de silver.
- **T-10 B2 (2026-10-27), backfill incremental 25–27 con `repeat_window`:** run
  `1056455747512203`, **TIMEDOUT** a los **30 min 37 s** (bronce en verde; las
  cuatro silvers canceladas; oro y exports `SKIPPED`) → **~0,24 €**. **No escribió
  nada:** la última versión Delta de las cuatro silvers es la de A2 (indeed v11
  3.096 filas, infojobs v12 2.527, linkedin v8 12.504, multi_site v11 10.068).
  El bronce de indeed solo ingirió **190 filas** en el 27, pero `_ingest_date`
  es la fecha del lote, así que la ventana 25–27 recalcula casi todo el bronce:
  B2 es el peor caso, no un cambio pequeño. El reparto entre volumen,
  pasadas/caché, codegen, `MERGE` y concurrencia de las cuatro silvers queda
  para la spec 010 (medido, no supuesto).
- **T-10 B3 (2026-10-27/28), repetición con `keyed` compartido:** run
  `1015448868873733`, **TIMEDOUT** a los **30 min 30 s** (bronce en verde en
  8 min 06 s; las cuatro silvers cortadas a los **22 min 04 s**; oro y exports
  `SKIPPED`) → **~0,24 €**. Tampoco escribió: las versiones Delta siguen en las
  de A2. El fix de `keyed` no era el cuello; la medición local de los pasos da
  ~45 s por pase (con aviso de codegen “Code grows beyond 64 KB” en
  `build_offers`), y el `MERGE` y la concurrencia de las cuatro silvers siguen
  sin medir. **T-10 queda bloqueada por rendimiento; no se lanza otro run y
  T-11 no se toca.**
- **Cierre de dev del bloque B (actualizado 2026-10-28):** 5 runs (A, B, A2, B2 y
  B3). Los tres `TIMEDOUT` duraron ~30 min cada uno, y el coste de 0,24 € por run
  se había estimado sobre un run de ~19 min: por duración (0,75 €/h) salen
  ~0,38 € cada uno, y el bloque B queda en **~1,6 €** (A 0,28 + B 0,38 + A2 0,18
  + B2 0,38 + B3 0,38). Con los ~0,46 € del bloque A, la 008 queda en **~2,07 €**
  frente al techo de 2,0 € (0 sesiones SQL frente a la 1 reservada): **desvío
  marginal**, que se confirma en la Account Console (gratis). No hay presupuesto
  extra para la 010.
  **La validación no se cierra:** B2/B3 no dejaron resumen de las silvers ni
  comparación de exports; el incremental necesita rendimiento (spec 010) antes
  de T-11.

## Runs de la spec 010

- **T-03 (2026-10-28), intento abortado antes de medir:** run `16957686724897`,
  **CANCELED** a los 108 s (el job desplegado aún no tenía el `spark_conf`; el
  bronce estaba arrancando) → **~0,02 €**. No cuenta como evidencia.
- **T-03 (2026-10-28), run A (referencia `force_full`, ya con 8 particiones):**
  `485578578869927`, **SUCCESS**, 8/8, **808 s** (13 m 28 s); silvers 117–169 s
  de módulo (tareas 167–204 s); oro 54 s; exports 35/37 s → **~0,17 €**.
- **T-03 (2026-10-28), run B (incremental + `repeat_window`, ventana 24–28):**
  `269508392317481`, **SUCCESS**, 8/8, **974 s** (16 m 14 s); dos pases por
  silver: **249–318 s** el primero y **173–249 s** el segundo; el `MERGE`
  escribió 55–458 filas; conteos finales **idénticos a A** (3.112 / 2.527 /
  12.543 / 10.072) → **~0,20 €**.
- **T-03b (2026-10-30), run con el código de T-02/T-03b (incremental + repetición):**
  `879269828668729`, **SUCCESS**, 8/8, **927 s** (15 m 27 s); pases por silver
  **123,8–138,2 s** el primero y **89,4–112,3 s** el segundo (frente a
  249–318 s y 173–249 s del run anterior: **2,0–2,6×**); `MERGE` de
  55–458 filas con `numTargetRowsCopied=0`; conteos finales idénticos a A
  (3.112 / 2.527 / 12.543 / 10.072) y repetición idempotente; bronce **383 s de
  arranque + 134 s de ejecución** (**56 % del run**). → **~0,23 €**.
- **T-05 (2026-10-30), clúster all-purpose de lectura, catálogo
  `job_offers_dev`: `DESCRIBE DETAIL` de las 18 tablas y recuento de los
  exports:** **~2–3 min** de uso — **estimación**: **duración exacta no
  registrada** — → **céntimos**. Se anota como **estimación**, no como importe
  cerrado: la tarifa de all-purpose **no está medida** (`[NO VERIFICADO]`) y se
  **supone** superior a la de jobs (`[NO VERIFICADO]`); con la referencia de
  jobs de este documento (~0,75 €/h), 2–3 min serían **~3–4 céntimos**, una
  **cota inferior** del coste real. Sin runs y sin sesión SQL.
- **T-06 (2026-10-30), decisión de compute: 0 €.** Sin run ni sesión SQL: el
  camino crítico y la `config` se leen del run `879269828668729` por la API de
  runs, y la decisión (mantener `D4ds_v4` single node) se documenta en
  `design-layout-compute.md` §9. Referencia de coste por run: **0,17–0,23 €**
  según duración (808–974 s); el **~0,24 €/run** de `plan.md` §7.2 corresponde a
  15–19 min y es solo orden de magnitud.
- **T-07 (2026-10-31), run A (reconstrucción completa con `force_full=true`):**
  `221895134926434` (job `320947022571947`), **SUCCESS**, 8/8, **816 s**
  (13 m 36 s); **arranque 382 s = 46,8 % del run** y el bronce completo
  (495,5 s) es el **60,7 %**; silvers **114,5–182,0 s** de módulo (tareas
  173–214 s), oro 58 s y exports 42/37 s → **~0,20 €** (método por duración de
  este documento: 816 s ≈ 13,6 min, dentro de la banda medida de **0,17–0,23 €**
  para runs de 808–974 s). Consume el **run 4 de 5** del presupuesto.
- **T-08 (2026-10-31), run B (incremental + repetición), run 5 de 5:**
  `549237053478569` (job `320947022571947`, perfil `vs_code`,
  `backfill_from=2026-10-24`, `backfill_to=2026-10-28`, `repeat_window=true`),
  **SUCCESS**, 8/8, **985 s** (16 m 25 s) → **~0,23 €** (método por duración:
  985 s ≈ 16,4 min, dentro de la banda de **0,17–0,23 €**). Consume el **run 5
  de 5** del presupuesto.
- **Total de la 010:** **~1,05 € gastados** de los **1,8 €** de techo;
  **presupuesto de dev agotado (5/5)** y **0 sesiones SQL** (los 3 runs de
  T-03/T-03b + el run A de T-07 + el run B de T-08; hay además 1 intento
  abortado). Runs de **0,17–0,23 €** según duración, más los **céntimos** del
  clúster de lectura de T-05 (estimación, sin cifra exacta); T-06 no añade
  gasto.
- **T-09 (2026-10-31), A/B manual de producción:** A `321262594455396`,
  915 s (15 m 15 s) → **~0,24 €**; B `317888374535056`, 747 s (12 m 27 s) →
  **~0,20 €**; total **~0,44 €** (presupuesto de producción de la 009, no del
  techo de dev). El fix del empate no añade runs; el run programado de esa
  semana se pausó (1 run menos). Dashboard con `workflow_dispatch` y warehouse
  `STOPPED` (0 sesiones SQL).

## Cierre de la spec 010 (2026-11-01)

- **5 runs de dev consumidos (5/5)** —T-03 A/B, T-03b, T-07 A y T-08 B, con
  sus ids arriba— más **1 intento abortado**: **~1,05 €** frente al techo de
  **1,8 €**; **0 sesiones SQL**. Presupuesto de dev agotado; el run de reserva
  no se gastó.
- **T-05** (clúster de lectura): **céntimos** (estimación; duración exacta no
  registrada). **T-06**: **0 €**. **T-10**: **0 €** (solo documentación).
- **Producción T-09**: **~0,44 €** (A ~0,24 € + B ~0,20 €), fuera del techo de
  dev y dentro del presupuesto de producción de la 009; el run programado de
  esa semana se pausó (1 run menos).

## Sesión SQL de la spec 011 (T-07, 2026-11-03)

- **Qué se gastó:** **una** sesión en el `Serverless Starter Warehouse`
  (`53d8e3e91af6749c`, 2X-Small, `auto_stop_mins: 10`), **8 consultas** entre las
  **07:46:39 y las 07:53:23** (hora local) = **6 min 44 s**, dentro de **una sola
  ventana facturable de 10 min** → **~0,43 € presupuestados**. El **importe
  exacto** llega del **Account Console** (DBU por SKU y día), `[NO VERIFICADO]`;
  aquí no se estima más allá de la ventana. **0 € de runs y de clústeres** (no se
  lanzó ningún run ni se creó compute). El warehouse quedó **`STOPPED`** antes y
  después. Los tiempos por consulta y el `STOPPED` constan en
  `specs/011-Streaming-And-Observability/evidence/t07-session-checks.txt`
  (CLI/API, no capturas).
- **Coste medido por run:** `system.billing.usage` da
  **0,15318770833333333 DBU** de `PREMIUM_JOBS_COMPUTE` para el run de producción
  `317888374535056` (**744 s**) y el cruce con `system.billing.list_prices`
  (`pricing.default`, `0,30` USD por DBU, `price_end_time IS NULL`) da
  **0,045956 USD**.
- **Caveats del importe:** es **solo DBU a precio de lista**. **No** incluye las
  VMs ni los discos del resource group gestionado (`databricks-rg-…`, que es la
  parte de la factura de Azure), ni storage, ni egress, ni NAT. `pricing.default`
  puede **no** reflejar descuentos: `list_prices` también trae
  `pricing.effective_list`. Y el importe está en **USD**, no en EUR.
- **Comparación:** frente a la estimación vigente por duración de este documento
  (**0,17–0,23 €/run** para 808–974 s), el importe de DBU es **≈4× menor**
  (**3,7-5×** según se compare con el extremo bajo o alto de la banda), pero **no
  son magnitudes idénticas**: `0,045956` son **USD de DBU de `PREMIUM_JOBS_COMPUTE`
  a precio de lista** para un run de **744 s**, y la banda 0,17–0,23 € era una
  **estimación en EUR por duración** para runs de 808–974 s. Hasta cerrar la parte
  de VM y disco, el **método por duración queda como cota superior**, no como
  importe. Las **cifras históricas de este documento no se reescriben**.

## Runs y sesiones SQL de la spec 011 (T-08, T-11, T-13 parcial — 2026-11-03/04)

- **Sesión SQL de T-07 (2026-11-03):** **~0,43 € nominales** por la ventana
  facturable de 10 min (una sola ventana, **8 consultas** en 6 min 44 s; detalle en
  la sección anterior). Importe exacto del Account Console, `[NO VERIFICADO]`.
- **Segunda sesión SQL (T-08, 2026-11-04):** **una ventana de ~10 min** (**07:13 →
  07:23 UTC**) → **~0,43 € nominales**; importe exacto `[NO VERIFICADO]` hasta el
  Account Console. Warehouse `STOPPED` **antes y después** (`warehouses list`,
  `num_clusters: 0`). Lecturas: filas de `ops.run_metrics` en los dos catálogos, el
  esquema de **13 columnas** y la latencia de `system.lakeflow`. **No se lanzó
  ningún run desde la sesión.** La sesión fue **aprobada por la persona antes de
  ejecutarla** (junto con el deploy y los runs), aunque el **RF-9** de `spec.md`
  hablaba de «una sesión»; con las dos ventanas, el total de SQL sigue por debajo
  del techo de **2,0 €**.
- **Runs de dev (presupuesto de la spec: 3):**
  - `873077346042958` (2026-11-03): **fallido al arrancar** por el event log en
    `abfss://` (`SparkMisconfiguration`); bronce **472 s de setup**, las 7
    dependientes `UPSTREAM_FAILED`, el cierre se lanzó y **no escribió fila**.
    **Consume 1 de los 3 runs** aunque el pipeline no llegara a ejecutarse.
  - `1048410431217707` (2026-11-03): **8/8 tareas de negocio en verde**, **922 s**;
    el cierre quedó en rojo por `listing_ok: false` (defecto corregido en
    `808a3d7`); bronce 472 s de setup + **146 s** de ejecución. **Consume el run 2.**
  - `1015457552352783` (2026-11-04): **9/9**, **862 s**; bronce 383 s de setup +
    **93 s** de ejecución; **0 filas ingeridas** (mide idempotencia). **Consume el
    run 3.**
  - `826958114241409` (2026-11-04, T-11 A): **9/9**, **884 s**; bronce 412 s de
    setup + **121 s** de ejecución; **4442 filas** (infojobs 366 + linkedin 4076),
    `pending_files.total 0` y cierre en verde. **Run 4**, autorizado por la persona.
  - `410084266136659` (2026-11-04, T-11 B): **9/9**, **576 s**; bronce 141 s de
    setup + **67 s** de ejecución; `num_input_rows 0` en las cuatro fuentes y
    cierre en verde (repetición inmediata sin ficheros). **Run 5**, autorizado por
    la persona.
  - **El número de runs supera el plan; el coste medido no.** La spec consume
    **5 runs de dev** frente a los **3** presupuestados (el fallido cuenta), pero a
    la referencia de **0,045956 USD de DBU por run** (T-07) los cinco suman
    **≈0,23 USD** de DBU a precio de lista, muy por debajo del techo de **2,0 €**.
    Los **2 últimos** (A/B de T-11) los **autorizó la persona** el 2026-11-04;
    cualquier run adicional necesita autorización explícita. El detalle por run
    sigue arriba y en `tasks.md` (T-11).
- **Run de producción manual (T-13 parcial, 2026-11-04):** `1050766241907151`,
  **9/9**, **643 s**; bronce 142 s de setup + **144 s** de ejecución. Va al
  **presupuesto de producción de la 009**, no al techo de dev; la cadencia normal
  es el run programado del domingo.
- **Run programado de T-13 (2026-11-08/09):** `762969079133747`, **9/9**,
  **880.445 s** (14 min 40 s), 11.710 filas de bronce y **0** en cuarentena;
  dashboard `42581592569` con `data_date 2026-11-07`. Es el **mismo run** ya
  anotado en la spec 012 (T-10): coste ordinario de producción (~0,18 €
  estimados), **0 € de dev** y **sin duplicar** el importe en el presupuesto de
  la 011.
- **Referencia de coste por run (medida en T-07):** **0,045956 USD** de DBU para un
  run de **744 s** (`PREMIUM_JOBS_COMPUTE`), **solo DBU a precio de lista**: sin
  VMs, discos, storage ni egress, y en **USD**. No es un importe en EUR ni la
  factura completa; sirve como orden de magnitud por run. Las cifras de esta
  sección (922 s, 862 s, 884 s, 576 s, 643 s) son **duraciones**, no euros: **no
  se convierten aquí** para no mezclar magnitudes.

## Cierre de la spec 009 (2026-10-24)

- Runs medidos: dev 16,31 min (~0,24 €), prod 18,93 min (~0,24 €) e intento
  fallido con `D2ds_v6` 18,2 min (~0,13 €). Total ~0,61 €.
- Un despertar del warehouse el 23-oct a las 20:35 (~0,43 €) por consultas
  internas de facturación; el refresh de Power BI **no** lo despertó (última
  consulta 20:35, refresh posterior).
- Gasto del periodo 1–23 oct antes del cambio: 31,24 € (previsión 50,17 €).
- Después del cambio: job semanal ~1 €/mes + storage/egress; objetivo ≤ 3 €/mes.
- Pendiente: captura de Azure Cost Analysis / Account Console tras una semana
  para confirmar la bajada.

## Sesión SQL de la spec 012 (2026-11-07)

- **Una sesión** en `Serverless Starter Warehouse` (2X-Small) para T-08:
  perfiles de dev y prod, inventario de cuarentenas, constraints y auditoría.
  Coste estándar de un despertar: **~0,43 €** (10 minutos facturables). No se
  capturó la duración exacta ni los *query IDs*; se imputa el estándar.
- **20 constraints aplicadas** (10 en dev + 10 en prod) y verificadas después
  por **API gratuita** (`tables get`), sin despertar el warehouse. Estado
  `STOPPED` antes y después. **Sin segunda sesión.**
- Consumo de la spec 012: **1 sesión / ~0,43 €** (techo 1,3 €; **0 runs de
  dev**).
- **T-09 (2026-11-08): 0 €.** Validaciones de bundle, preflight de prod, merge
  checkpoint y deploy de producción por CLI/API: sin runs, sin SQL y sin
  despertar el warehouse. El coste del run programado de T-10 es ordinario de
  producción (no se imputa al techo de dev de la 012).
- **T-10 (2026-11-08/09): run programado ordinario de producción.** Run
  `762969079133747`, **9/9** tareas, **14 min 40 s** (880.445 ms), 11.710 filas
  de bronce y 0 en cuarentena. Coste estimado **~0,18 €** a 0,75 €/h de job
  clásico; el importe exacto del Account Console queda `[NO VERIFICADO]`. **No
  consume el techo de dev**: la spec 012 cierra con **0 runs de dev** y **1
  sesión SQL** de ~0,43 €, por debajo del techo de 1,3 €.
  El dashboard de GitHub Pages no tiene coste de Databricks.

## Spec 013 — IA gobernada (2026-12-13)

- **T-01 (2026-12-13): ~0,01 €.** Smoke de endpoints (`databricks-gpt-oss-20b`,
  `gpt-oss-120b`, `llama-3.1-8b`, `llama-3.3-70b`) con descripciones sintéticas:
  4 llamadas, sin clúster ni SQL. Detalle en
  `specs/013-Governed-AI-Extraction/evidence/t01-feasibility.md`.
- **T-02 piloto (2026-12-13): céntimos (estimación).** 12 llamadas a
  `databricks-gpt-oss-20b` (v1–v4 × 3 ofertas), sin clúster ni SQL; histórico.
  Detalle en
  `specs/013-Governed-AI-Extraction/evidence/t02-pilot-metrics.json`.
- **T-02a etiquetas silver (2026-12-13): 0,019410 USD ≈ 0,018 €.** Smoke real de
  3 ofertas `dev` con DeepSeek V4 Pro vía OpenCode Go (`variant=high`,
  concurrencia 1), 3/3 `ok`; 68 evidencias válidas y sin PII de contacto. Es
  gasto de desarrollo **fuera del techo de producción de Databricks**. La
  proyección inicial era **~0,8–0,9 €** (aprobado ~0,5 €); el coste real
  estimado del etiquetado completo se registra abajo. Detalle en
  `specs/013-Governed-AI-Extraction/evidence/t02-silver-labels.md`.
- **T-02 etiquetado silver final (2026-12-14): 1,860070 USD ≈ 1,72 €
  (estimado).** 150 etiquetas (90 `dev` + 60 `test`) validadas 150/150 con
  `labeling.validate_expected`, todas `ok`, sin PII,
  `labeler="model:deepseek-v4-pro"`, `draft=true`. Desglose histórico:
  primera pasada **0,841963 USD**; reintento de 78 ofertas **0,317196 USD**;
  reintento de 72 ofertas **0,468485 USD**; reintento de 51 ofertas
  **0,232426 USD**. El manifiesto final suma **0,680310 USD** porque solo
  conserva la última pasada de cada fila: **no es el libro de costes**. Gasto
  de desarrollo fuera de producción; la factura real de OpenCode Go queda
  `[NO VERIFICADO]`.
- **Techo de T-02 ampliado a 3,0 € (aprobación explícita, 2026-12-14).** La
  primera ampliación a 2,5 € cubrió las 4 pasadas de etiquetado (~1,72 €
  estimados, incluidos reintentos y la recuperación de 72) + bake-off de 360
  llamadas (0.592934 € medidos), con un acumulado de ≈2.31 €. La aprobación
  explícita de la persona (2026-12-14) para una **pasada nueva `v5/70b`**
  (0.296362 €) amplía el techo a **3,0 €**. Con el bake-off y la pasada nueva
  medidos, el acumulado de T-02 es **≈2.61 €** (etiquetas ≈1.72 € + bake-off
  0.592934 € + v5/70b 0.296362 €), dentro del techo de 3,0 € (remanente
  ≈0.39 €); el techo global de desarrollo (5 €) no se supera. El split `test`
  **no se ejecutó** (ninguna combinación cumple los umbrales) y T-02 queda
  **pendiente de decisión humana** (recalibración de umbrales/fusión, con
  aprobación). Nota de transparencia: la cifra principal de ≈2.61 € sigue la
  convención aprobada (etiquetas finales ≈1.72 € + bake-off 0.592934 € + v5/70b
  0.296362 €); si se suman los smokes históricos (0.018 € de etiquetado +
  0.007236 € de bake-off + céntimos del piloto), el total ronda **≈2.64 €**,
  aún dentro del techo de 3.0 €.
- **T-02b smoke del bake-off (2026-12-13): 0,007236 €.** 4 llamadas reales
  (1 oferta `dev` × `v1`/`v4` × 20B/70B), 4/4 `ok`, sin errores ni fallbacks.
  Gasto de desarrollo fuera de producción; la factura real de Databricks queda
  `[NO VERIFICADO]`. Detalle en
  `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-status.md`.
- **T-02 bake-off completo (2026-12-14): 0.592934 € (medido en `usage`, factura
  real `[NO VERIFICADO]`).** 90 `dev` × 2 prompts (`prompt_v1`, `prompt_v4`) ×
  2 modelos (`databricks-gpt-oss-20b`, `databricks-meta-llama-3-3-70b-instruct`),
  360 llamadas con concurrencia 4, perfil `vs_code`, modo real y sin `test`:
  **343/360 `ok` y 17 errores** (15 HTTP 429 de tokens de salida/minuto en
  GPT-OSS-20B: 5 en `v1` y 10 en `v4`; 2 `TimeoutError` en `v1`/70B), 0
  fallbacks. **Ninguna combinación cumple los umbrales provisionales** (schema
  ≥ 99 %, evidencia ≥ 98 % y resto); sin ganador, `test` no ejecutado, sin
  congelar prompt/esquema/modelo y `thresholds_v1.json` sin cambios; T-02 queda
  pendiente de decisión humana. El coste es la suma de `usage` de las 343
  llamadas `ok` (precios de lista, 1,08 USD/EUR): 20B ~0,49–0,51 €/1.000 y 70B
  ~2,77–2,96 €/1.000. Un eventual reintento de los 17 errores costaría ~0,015 €
  (no ejecutado; pendiente de decisión). Detalle en
  `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff.md` y
  `t02-metrics.json`.
- **T-02 pasada nueva `v5/70b` (2026-12-14): 0.296362 € (medido en `usage`,
  factura real `[NO VERIFICADO]`).** Pasada nueva con aprobación explícita de
  la persona (2026-12-14): `prompt_v5` × `llama-3.3-70b` sobre las 90 `dev`,
  `max_tokens=2400`, primera tanda con concurrencia 4 (72 `ok` + 18 HTTP 429:
  10 QPS + 8 tokens de salida/minuto) y reintento de los 18 con concurrencia 1
  (18/18 `ok`) → **90/90 `ok`, 0 errores, 0 fallbacks**. Desglose: **72 primeras
  `ok` 0.234493 € + 18 reintentos 0.061869 € = 0.296362 €**. Re-puntuación
  offline con el código corregido (90/90 emparejadas): schema 94.44 %,
  evidencia 98.06 %, alucinación 1.94 %, skills F1 47.96 %, must F1 42.84 %,
  seniority 63.33 %, years 84.78 %, education 82.22 %, contract 47.78 %,
  ai_usage 80.00 %, salary 88.89 %, languages F1 44.44 %, benefits F1 60.64 %,
  cobertura 94.44 %, abstención 0.00 %, latencia p50/p95 10015/16474 ms,
  3.2929 €/1.000; `passed=false` con 9 umbrales incumplidos (pasan evidencia,
  alucinación, years y cobertura). Sin ganador; `test` no ejecutado;
  `thresholds_v1.json` sin cambios; pendiente de decisión de
  recalibración/fusión. Detalle en
  `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-v5.md` y
  `t02-bakeoff-v5-70b-metrics.json`.
- **T-02 retry `dev` a 4000 tokens (2026-12-15): 0,008153 € (medido en `usage`,
  factura real `[NO VERIFICADO]`).** Reintento de la fila truncada
  `linkedin-4489695428` con `max_tokens=4000` y concurrencia 1 (~89,1 s):
  HTTP 200 `status=ok`, 0 fallback, pero `finish_reason=length` con 4000 tokens
  de salida (5610 entrada + 4000 salida = 9610) y JSON inválido
  (`Unterminated string`); **el truncamiento persiste**, sin 429. Coste
  incremental **0,008153 €** (8,1528 €/1.000 con precios de lista; 70B
  0.50/1.50 USD/M, 1.08 USD/EUR). La re-puntuación offline final de las 90
  `dev` (`rescore-frozen`) da **`passed=true` (13/13 umbrales)**, schema 96,67 %
  (87/90), evidencia 98,05 %, alucinación 1,95 %, 3 schema-inválidas (2
  evidencia >120 no reparables + 1 JSON truncado) y coste/1.000 3,3176 € (refleja
  las 90 crudas actuales con la fila retry); el `passed=true` de `dev` no implica
  que `test` pase. Detalle en
  `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-v5-frozen-dev.md` y
  `t02-bakeoff-v5-70b-frozen-metrics.json`.
- **T-02 pasada única `test` (2026-12-15): 0,203084 € (medido en `usage`,
  factura real `[NO VERIFICADO]`).** 60 ofertas `test`, contrato congelado
  `prompt_v5`/`schema_v1`/`llama-3.3-70b`, `max_tokens=4000`, concurrencia 1,
  sin reintentos, 642,9 s: **60/60 `ok`, 0 errores, 0 fallbacks**;
  **`passed=false` con 3 fallos** (`evidence_valid_rate` 97,64 % < 98 %,
  `hallucination_rate` 2,36 % > 2 %, `languages_f1` 30,00 % < 40 %), **10/13
  umbrales cumplidos**; schema 95,00 % (57/60), 2 truncamientos (`length` a
  4000 tokens: `linkedin-4304179362`, `linkedin-4486866248`) y 1 evidencia >120
  no reparable (`linkedin-4485483859`); 311098 tokens de entrada + 42521 de
  salida; **3,384730 €/1.000**. No se cambia nada con `test`; la persona aceptó
  explícitamente estos resultados el 2026-12-15 como desviación aprobada y T-02
  se cerró (umbrales sin cambios; ver abajo). Detalle en
  `specs/013-Governed-AI-Extraction/evidence/t02-test.md` y
  `t02-test-v5-70b-metrics.json`.
- **Acumulado T-02 (actualizado 2026-12-15): ≈2,82 € de 3,0 € (remanente
  ≈0,18 €).** Desglose: etiquetas ≈1,72 € + bake-off 0,592934 € + v5/70b
  0,296362 € + retry dev 0,008153 € + test 0,203084 €. El techo global de
  desarrollo (5 €) no se supera; sumando los smokes históricos (0,018 € +
  0,007236 € + céntimos del piloto) el total ronda ≈2,85 €, aún dentro del techo
  de 3,0 €. Facturas reales `[NO VERIFICADO]` en todos los casos.
- **T-02 aceptación explícita de resultados y cierre (2026-12-15): 0 € de gasto
  nuevo.** La persona acepta los resultados de `test` (10/13 umbrales; 3 fallos:
  `evidence_valid_rate` 97,64 % < 98 %, `hallucination_rate` 2,36 % > 2 %,
  `languages_f1` 30,00 % < 40 %) como **desviación aprobada** y decide seguir
  con `prompt_v5`/`schema_v1`/`llama-3.3-70b`; umbrales sin cambios, `test` no
  se usa para ajustar ni se repite la pasada. T-02 se cierra con acumulado
  **≈2,82 € de 3,0 €** (remanente ≈0,18 €), factura real `[NO VERIFICADO]` y
  umbrales absolutos `[NO VERIFICADO]` hasta T-12. Detalle en
  `specs/013-Governed-AI-Extraction/evidence/t02-test.md` y
  `t02-test-v5-70b-metrics.json`.
- **T-02b contrato post-T-02 (2026-12-15): 0 €.** Solo desarrollo, sin red, sin
  llamadas, sin re-etiquetado y sin pasada nueva. Activa `prompt_v6` (derivado
  de `prompt_v5`): el modelo abstiene `contract.schedule="unknown"` si no hay
  declaración/señal y la normalización infiere `full_time` por defecto;
  `MAX_TOKENS=5000`; `thresholds_v1.json` y `schema_v1.json` no cambian y el
  acumulado de T-02 (≈2,82 € de 3,0 €) no se modifica. La medición/re-etiquetado
  con v6 queda pendiente de aprobación y presupuesto. Detalle en
  `specs/013-Governed-AI-Extraction/evidence/t02b-contract-v6.md`.
- **T-04 smoke real (2026-12-15): 0,045570 € (medido en `usage`, factura real
  `[NO VERIFICADO]`).** 100 ofertas con 10 descripciones únicas reales (13
  llamadas con reintentos) contra `databricks-meta-llama-3-3-70b-instruct` con
  `prompt_v6` y `schema_v1`; 9 `ok` + 1 `error` fail-soft
  (`missing_evidence`), 100 ofertas mapeadas, 72.425 tokens de entrada y 8.669
  de salida, p50/p95 9,2/13,7 s. Dentro del techo de T-04 (0,05 €); gasto de
  desarrollo fuera de producción. Detalle en
  `specs/013-Governed-AI-Extraction/evidence/t04-runner.md`.
- **T-08 run de dev (2026-12-16): ~0,75 € estimados (techo T-06..T-08 1,00 €;
  factura real `[NO VERIFICADO]`).** Run 1 `259935718052639` (21 min 04 s,
  ~0,31 € de clúster) terminó 10/10 SUCCESS pero con la tarea IA `degraded`
  (14 error/0 ok) por parseo de `ai_query`; 42 llamadas al endpoint sin tokens
  registrados (estimado ~0,088 € con los tokens medios del run 2). Probe de una
  llamada `28497813582806` (~0,10 € de clúster) para validar la corrección.
  Run 2 `178250095234395` (12 min 45 s, ~0,19 € de clúster): IA `degraded`
  6 ok + 8 error de validación, 95.385 tokens de entrada / 13.364 de salida
  **estimados por longitud** (ai_query no expone `usage`; coste **0,0627208 €**
  estimado con precios de lista, factura real `[NO VERIFICADO]`);
  el cap de lote `ai_cap_run_eur=0.05` se superó en 0,0127 € porque el cupo
  estima 1 llamada por descripción y los 8 fallos de validación reintentaron
  hasta 3 veces (30 llamadas para 14 descripciones), sin reserva de reintentos
  ni comprobación intra-lote; se documenta y T-10 endurece el hard stop con
  coste real y cablea `month_to_date_eur`. Clúster clásico valorado a
  0,0147 €/min (referencia 16,31 min ~0,24 €); todos los clústeres TERMINATED.
  Detalle en `specs/013-Governed-AI-Extraction/evidence/t08-dev-run.txt`.
- **T-09..T-11:** 0 € (desarrollo offline, sin runs ni SQL).
- **T-12 run de producción manual autorizado (2026-12-16): 0,200318 € estimados
  de tokens + ~0,31 € estimados de clúster ordinario de producción; 0 € de
  desarrollo; factura real `[NO VERIFICADO]`.** Run `488862236403509` (job
  `916863262593632`, trigger `ONE_TIME` autorizado por la persona como
  adelanto del programado del 2026-12-20): 10/10 tareas SUCCESS, 21 min 0,92 s,
  317.700/38.329 tokens, coste de tokens 0,200318 € estimado dentro del cap de
  0,25 €/run y del techo de 1 €/mes (`ai_extraction_status` ok, degraded con
  warning visible, reconciliación ok; 64 ok + 9 error + 1 skipped + 31.493 en
  cola). Clúster ordinario de producción: 21,015 min a 0,0147 €/min ≈ 0,31 €
  estimados. Refresh completo de Power BI ejecutado el 2026-12-17 por la persona
  con el warehouse `STOPPED` (`num_clusters=0`) y 0 consultas en el historial
  SQL (0 € adicionales); el dashboard se publicó el 2026-12-17 desde `main` tras
  el merge `cc31eb1` (`workflow_dispatch` run `50001572731`, `data_date=2026-12-16`,
  `fact_offers` 38.886; la protección del entorno `github-pages` había rechazado
  la rama), 0 € adicionales y sin pendiente. Detalle en
  `specs/013-Governed-AI-Extraction/evidence/t12-prod-run.txt`.
- **T-13 (2026-12-17): 0 €.** Solo documentación (`docs/ai/governance.md`,
  `docs/RUNBOOK.md`, `docs/es/ROADMAP.md`, `docs/databricks-de/roadmap.md`,
  `docs/costs.md`, `specs/013-Governed-AI-Extraction/evidence/t13-docs.md` y
  `specs/013-Governed-AI-Extraction/evidence.md`), sin red, sin clúster y sin
  SQL; el diff de `AGENTS.md` fue presentado y aprobado por la persona el
  2026-12-17 y aplicado en la rama. Las comprobaciones locales (`cli.py docs --check`,
  `test_ai_docs.py` y `convergence --check`) son a coste 0 €. Las facturas
  reales de tokens, clúster, refresh y OpenCode Go siguen `[NO VERIFICADO]`.

## Pendiente

- Detalle por recurso del resource group gestionado (VMs y discos) para cerrar
  el desglose de la parte clásica.
- Confirmar qué genera `PREMIUM_JOBS_SERVERLESS_COMPUTE` (~1 $/semana): si todos
  los runs son clásicos, ese SKU no debería aparecer.

## Especificación 014: despertar nocturno (2026-12-13)

Sin coste de plataforma: la 014 no añade ningún recurso (el despertar y la
suspensión son locales, con biblioteca estándar de Windows). Su motivación es
operativa y económica: sustituye "portátil encendido toda la noche" por
"portátil suspendido que se despierta solo a las 00:00". La máquina pasa de
~12 h/día encendida (de 23:00 a ~11:00 en el peor caso de LinkedIn) a
**~6–8 h de trabajo efectivo y el resto en S3 (<1 W)**, unos **1,5–2 €/mes de
electricidad** en lugar de dejarla a plena potencia toda la noche. No toca el
job de Databricks ni el informe; el primer run nocturno con el flag
(`-SuspendWhenDone`) es el de la 013 del 2026-12-13.

## Spec 015 — Catálogo de metadatos y job `catalog_metadata` (2026-12-17)

- **Método:** duración total del run (setup del clúster + ejecución) × la
  referencia de **~0,75 €/h** de jobs clásicos de este documento. El importe
  real en DBU/Azure y el Account Console quedan **`[NO VERIFICADO]`**; no se
  despertó ningún SQL warehouse (`STOPPED` antes y después; 0 sesiones SQL).
- **Job:** `catalog_metadata` (dev id `422502207295059`), sin schedule,
  clúster de job single-node `Standard_D4ds_v4` DBR `17.3.x-scala2.13`; 3 runs
  de dev, 1 de ellos fallido a mitad por la sintaxis de columna de vista en
  DBR 17.3 (corregida en la misma spec y registrada en
  `specs/015-Catalog-Metadata/evidence/t06-dev-run.md`):

| Run | Fecha (2026-12-17) | Estado | Duración total | Setup + ejecución | Resultado | Coste estimado (0,75 €/h) |
|---|---|---|---|---|---|---|
| `443701571308439` | 13:55:39–14:12:06 | FAILED (INTERNAL_ERROR) | 987,476 s (16 min 27 s) | 382 s + 604 s | 872/982 sentencias aplicadas; fallo en la 873 (`ALTER TABLE` sobre columna de vista `EXPECT_TABLE_NOT_VIEW`) | ~0,21 € |
| `1077849249352528` | 14:15:06–14:25:12 | SUCCESS | 606,907 s (10 min 07 s) | 442 s + 164 s | 110/110 sentencias restantes (columnas de vista con `COMMENT ON COLUMN`/`SET TAG ON COLUMN` + `ops`); total aplicado 872+110 = 982 | ~0,13 € |
| `240474748497327` | 14:26:03–14:29:26 | SUCCESS | 202,165 s (3 min 22 s) | 142 s + 59 s | **0 changes** (idempotencia; 0 sentencias ejecutadas) | ~0,04 € |

- **Total T-06:** **~0,37 € estimados** (29,94 min de job clásico a 0,75 €/h) de
  los **1 € de techo operativo de T-06+T-07**; quedan ~0,63 € para el run de
  producción de T-07. La factura real de DBU/VM/disco sigue
  `[NO VERIFICADO]` hasta revisar Account Console/Azure (método gratuito).
- **Verificación asociada:** sin coste (CLI/API de solo lectura): inventario
  vivo dev saneado y `validate`/`ddl --dry-run` offline con cobertura 28/28
  tablas, 458/458 columnas, 100 % de comentarios y tags, 0 cambios;
  `evidence/t06-dev-run.md` y `evidence/t06-dev-live-inventory.json`.
- **T-07 — run manual de producción (2026-12-17, aprobación explícita de la
  persona, job `catalog_metadata` prod id `264370933419799`, sin schedule):**
  - `bundle validate -t prod` rc=0; `bundle deploy -t prod` rc=0 (job creado,
    94 ficheros subidos, 4 recursos sin cambios; el job semanal `elt` no se
    ejecutó).
  - **Run `641644177354150`** (tarea `38232469078925`), 14:57:44–15:15:43
    +01:00: **SUCCESS**, duración total **1.079,188 s (17 min 59 s)** = setup
    382 s + ejecución 696 s; **1066/1066 sentencias aplicadas** en
    `job_offers` (catálogo 1 comentario + 1 tags; 4 esquemas × comentario +
    tags; 31 tablas × comentario + tags; 497 columnas × comentario + tags).
    Coste estimado: 1.079,188 s × 0,75 €/h = **~0,225 € ≈ 0,22 €**.
  - **Acumulado T-06 + T-07:** 0,374 + 0,225 = **~0,599 € ≈ 0,60 €** de los
    **1 € de techo operativo**; remanente ~0,40 €. La factura real
    DBU/VM/disco sigue **`[NO VERIFICADO]`** (Account Console/Azure).
  - **Verificación asociada (0 €, CLI/API de solo lectura):** inventario vivo
    prod saneado (`evidence/t07-prod-live-inventory.json`, 31 tablas / 497
    columnas, 100 % con comentario y tags), `validate` offline rc=0 (31/497
    vivas, 31/497 descritas, 3 excepciones `dev` no aplicadas, 0 exclusiones)
    y `ddl --dry-run` offline **0 changes** (idempotencia en prod sin segundo
    run); SQL warehouse `STOPPED` antes y después (0 sesiones);
    `evidence/t07-prod-run.md`.
- **T-08 — instrucciones para Genie Code (2026-12-17): 0 €.** Bloque
  `AGENTS.md` aprobado y sincronizado en dev con `bundle deploy -t dev` (solo
  subida de ficheros; sin ejecutar jobs ni SQL; `3 uploaded`, recursos sin
  cambios); prueba acotada de Genie Code en la UI de dev sin SQL ni despertar
  el warehouse; `warehouses list` `STOPPED` antes y después
  (`num_clusters=0`, verificado en T-08); allowance/consumo de Genie Code y
  política de privacidad `[NO VERIFICADO]` (Account Console sin dashboard de
  billing visible). Detalle en
  `specs/015-Catalog-Metadata/evidence/t08-genie-instructions.md`.
- **T-09 — documentación y cierre (2026-12-17): 0 €.** Desarrollo offline,
  edición de documentación (`docs/RUNBOOK.md`, `docs/DATA_SOURCES.md`,
  `docs/costs.md`), tests locales y `cli.py convergence --check --require-green`;
  sin jobs, SQL ni deploy. Verificación en vivo del orquestador con CLI de solo
  lectura el 2026-12-17 a las 23:06:30 +01:00:
  `databricks warehouses list --profile vs_code -o json` → 1 warehouse,
  `STOPPED`, `num_clusters=0`; 0 sesiones SQL y coste 0 €. Detalle en
  `specs/015-Catalog-Metadata/evidence/t09-close.md`.
- **Acumulado de la spec 015:** T-06+T-07 **~0,60 € estimados de 1 €** de techo
  operativo (remanente ~0,40 €); T-08+T-09 **0 €**; factura real DBU/Azure sigue
  **`[NO VERIFICADO]`**. No se despertó ningún SQL warehouse en T-08/T-09.

## Spec 016 — Ontología de Genie (metric views, certificación, Pages y agentes) (2026-12-18)

- **Método:** duración total del run (setup del clúster de job + ejecución) ×
  la referencia de este documento de **0,75 €/h** de jobs clásicos para los
  runs del job; las ventanas de SQL warehouse se imputan a 10 min facturables
  del 2X-Small (~0,43 € cada una). **T-05: 0 SQL warehouse** (sin despertares
  ni sesiones); las ventanas SQL consumidas por la spec son **4** en total:
  T-06 #1, T-09 #2, T-10 #3 y la 4.ª ventana (2026-12-19 09:26–09:27 UTC,
  Catalog Explorer sobre `offer_skills`) aprobada como **Desviación aprobada**
  por la persona el 2026-12-19 (4/3 ventanas). Factura real DBU/Azure y Account
  Console **`[NO VERIFICADO]`**. Solo se usó el perfil `vs_code`.
- **Job:** `genie_ontology` en dev (id `400799043323929`), sin schedule,
  clúster de job single-node `Standard_D4ds_v4` DBR `17.3.x-scala2.13`. 4 runs
  el 2026-12-18: dos fallidos por incompatibilidades de esquema YAML de DBR
  17.3 corregidas en la misma spec (formato `decimal_places` como objeto y
  `dimensions` en lugar de `fields`), el de aplicación y el de idempotencia.

| Run | Estado | Duración total | Setup + ejecución | Resultado | Coste estimado (0,75 €/h) |
|---|---|---|---:|---|---|
| `431452146551150` | FAILED | 516,275 s (8 min 36 s) | 442 s + 73 s | Sentencia 1/23 rechazada por DBR 17.3 (`decimal_places` entero); 0 aplicados | ~0,108 € |
| `566544192380002` | FAILED | 443,563 s (7 min 24 s) | 382 s + 60 s | Sentencia 1/23 rechazada por DBR 17.3 (`fields` no reconocido; se usa `dimensions`); 0 aplicados | ~0,092 € |
| `164448514095775` | SUCCESS | 573,592 s (9 min 34 s) | 443 s + 130 s | **26 cambios**: 6 metric views creadas, 17 tags de certificación y 3 Pages (`DRAFT`); paridad dev informativa (17 OK, 14 desviaciones de snapshot, 6 omitidos, 0 errores) | ~0,119 € |
| `1007405122570682` | SUCCESS | 496,799 s (8 min 17 s) | 382 s + 114 s | **0 changes** (idempotencia; 0 sentencias y 0 REST ejecutados); misma paridad informativa | ~0,103 € |

- **Total T-05: ~0,423 € ≈ 0,42 € estimados** (2 030,229 s = 33,84 min) frente
  al techo parcial de **0,40 €** (32 min equivalentes): **desviación marginal
  de ~+0,02 €** (~+0,023 €) debida a los dos runs fallidos necesarios para
  detectar y corregir los bugs de compatibilidad DBR 17.3. Con el acumulado de
  T-05 (~0,423 €), el techo de T-07 (0,25 €) y las 3 ventanas SQL
  presupuestadas (3 × ~0,43 € = ~1,29 €), el peor caso por techos suma
  **~1,963 € de 2 €: margen real ~0,037 €, no holgado**. La superación del
  techo parcial y los 4 runs frente a 2–3 previstos requieren **aprobación
  explícita de la persona antes de T-06** (`tasks.md`: si un run supera lo
  previsto se para y se pide aprobación).
- **Verificación asociada (0 €, CLI/API de solo lectura):** 17 objetos en
  `job_offers_dev.gold` (11 tablas/vistas + 6 metric views `METRIC_VIEW`),
  `system.certification_status = certified` en los 17, tags previos de
  catálogo/esquema/tablas preservados, 3 Pages `DRAFT` en dominio `General`,
  `cli.py ddl --dry-run ... --catalog job_offers_dev` **0 changes**, 44 + 111
  tests offline en verde; warehouse `STOPPED` (`num_clusters=0`) antes y
  después, 0 sesiones SQL. Evidencia en
  `specs/016-Genie-Ontology/evidence/t05-dev-run.md`.
- **Pendiente:** T-06 (agente dev, ventana SQL #1 y Pages/dominio — requiere
  aprobación previa de la persona por el exceso de T-05), T-07 (run prod con
  aprobación, paridad estricta), T-09/T-10 (ventanas SQL #2/#3) y factura real
  DBU/Azure `[NO VERIFICADO]`.
- **Workaround L-1 (2026-12-18, T-05): 0 €.** Solo lecturas CLI/API de solo
  lectura (API REST 2.1 de Unity Catalog), tests y CLI offline; sin deploy,
  runs, SQL ni REST de escritura; warehouse `STOPPED` (`num_clusters=0`).
  Implementación y verificación en `evidence/t05-dev-run.md` §9.
- **T-06 — agente dev, dominio/Pages y humo ES/EN (ventana SQL #1, 2026-12-18): ~0,43 € estimados; factura real `[NO VERIFICADO]`.** Sin runs del job
  `genie_ontology` (0 DBU de jobs): el tag gobernado, el dominio, las 3 Pages
  (publicadas, `PUBLISHED`) y el recurso bundle `genie_spaces.talent_market_lens`
  se aplicaron con CLI/REST/deploy (coste 0 €; `bundle deploy` solo sube
  ficheros y crea/actualiza el recurso, no ejecuta SQL). **Ventana SQL #1:**
  única ventana de la spec consumida (1/3): `warehouses list` → `STOPPED`
  (`num_clusters=0`) antes; 4 preguntas ES/EN al agente dev agrupadas entre
  las ~14:42:57 y las ~14:45:25 UTC del 2026-12-18; parada explícita
  (`databricks warehouses stop`, 14:45:25 UTC) y `STOPPED` (`num_clusters=0`)
  confirmado a las 14:45:28 UTC. Se imputa la ventana facturable estándar de
  10 min del 2X-Small: **~0,43 €** (factura real DBU/Azure y Account Console
  `[NO VERIFICADO]`). 0 cargos propios de Genie Agent observados
  (`[NO VERIFICADO]` en facturación). Detalle y resultados del humo en
  `specs/016-Genie-Ontology/evidence/t06-dev-agent.md`. **Acumulado estimado
  de la spec 016:** T-05 ~0,423 € + T-06 ~0,43 € = **~0,85 €** de 2 €; quedan
  T-07 (techo 0,25 €) y las ventanas SQL #2/#3 (2 × ~0,43 €): peor caso por
  techos ~1,963 € (margen ~0,037 €, no holgado).
- **T-07 — aplicación prod (2026-12-18, aprobación explícita): ~0,126 €
  estimados; factura real `[NO VERIFICADO]`.** 1 run manual del job
  `genie_ontology` prod (id `384666574116605`), run `233543431980875` (tarea
  `815851621613111`), **SUCCESS**, duración total **603,603 s (10 min 03,6 s)**
  = setup 442 s + ejecución 161 s; clúster de job single-node clásico,
  `Standard_D4ds_v4`/DBR 17.3, sin SQL warehouse. Coste estimado: 603,603 s ×
  0,75 €/h = **~0,126 € ≈ 0,13 €** (techo parcial 0,25 € **no superado**).
  Aplicó **23 cambios** (6 metric views + 17 tags de certificación; 0 REST) y
  la paridad estricta fue conforme (31/31 evaluados; 0 desviaciones, 0
  errores). `bundle deploy -t prod` fue parcial (rc=1): creó el job y subió
  156 ficheros, pero no creó `genie_spaces.talent_market_lens` (T-08) con 403
  y mensaje de tablas metric view inexistentes (aún no creadas); sin gasto
  adicional ni SQL.
  **Verificación:** CLI/API de solo lectura (0 €), `ddl --dry-run` prod 0
  changes, warehouse `STOPPED` (`num_clusters=0`) antes y después; 0
  ventanas SQL consumidas en T-07 (**1/3** acumuladas en la spec). **Acumulado
  estimado de la spec 016:** T-05 ~0,423 € + T-06 ~0,43 € + T-07 ~0,126 € =
  **~0,98 € de 2 €** (remanente nominal ~1,02 €); con las 2 ventanas SQL
  pendientes (#2/#3, ~0,86 €), peor caso por techos **~1,84 €** (margen
  ~0,16 €). Detalle en `specs/016-Genie-Ontology/evidence/t07-prod-run.md`.
- **T-09 — benchmark en prod (ventana SQL #2, 2026-12-18): ~0,43 € estimados;
  factura real `[NO VERIFICADO]`.** Agente prod `talent_market_lens`; 0 runs
  del job `genie_ontology` (0 DBU de jobs). 32 respuestas ES/EN (16 preguntas
  × 2 idiomas): 29/32 conformes en el primer intento y 3 reintentos conformes
  tras corregir instrucciones del agente (`agents/instructions.md`, 0 €;
  `bundle deploy -t prod` rc=0 a las 21:52:31 UTC y `bundle deploy -t dev`
  rc=0 a las 21:59:01 UTC para alinear dev/prod desde el mismo origen; ambos
  con 0 jobs y 0 SQL) dentro de la misma ventana; **16/16 preguntas en
  Verde**. **Ventana SQL #2 (2/3):** `warehouses list`
  → `STOPPED` (`num_clusters=0`) a las 21:48:28 UTC antes; primera pregunta
  21:48:36 UTC; tanda paralela 21:49:24–21:50:49 UTC; reintentos
  21:52:39–21:53:13 UTC; parada explícita (`databricks warehouses stop`,
  21:53:23 UTC) y `STOPPED` (`num_clusters=0`) confirmado a las 21:53:35 UTC.
  Actividad ~4 min 47 s; se imputa la ventana mínima facturable de 10 min del
  2X-Small: **~0,43 €** (factura real DBU/Azure y Account Console
  `[NO VERIFICADO]`; 0 cargos propios de Genie Agent observados,
  `[NO VERIFICADO]` en facturación). Detalle en
  `specs/016-Genie-Ontology/evidence/t09-benchmark.md`. **Acumulado estimado
  de la spec 016:** T-05 ~0,423 € + T-06 ~0,43 € + T-07 ~0,126 € + T-09
  ~0,43 € = **~1,41 € de 2 €** (remanente nominal ~0,59 €; queda la ventana
  #3 de T-10 ~0,43 €: peor caso ~1,84 €, margen ~0,16 €).
- **T-10 — vídeo en inglés y ventana SQL #3 (2026-12-19): ~0,86 € estimados;
  factura real `[NO VERIFICADO]`.** Agente prod `talent_market_lens`; 0 runs
  del job `genie_ontology` (0 DBU de jobs). Prompts grabados ejecutados en la
  ventana SQL #3 (**3/3**): actividad 08:59–09:07 UTC (incluye grabación
  09:06–09:07 UTC), con `warehouses list` `STOPPED` (`num_clusters=0`) antes
  (venía de la parada explícita de la ventana #2 del 2026-12-18 21:53 UTC);
  respuestas conformes con la referencia (Python + SQL, 113 ofertas; AWS, 149
  ofertas; tolerancia 0). Se imputa la ventana mínima facturable de 10 min del
  2X-Small: **~0,43 €**. **4.ª ventana (2026-12-19 09:26–09:27 UTC):** tras
  19 min de inactividad, Catalog Explorer sobre `offer_skills`; **~0,43 €**
  estimados. **Desviación aprobada por la persona (2026-12-19):** 4/3 ventanas
  SQL y T-10 **~0,86 €** estimados (0,43 + 0,43); 0 cargos propios de Genie
  Agent observados (`[NO VERIFICADO]` en facturación). Warehouse `STOPPED`
  (`num_clusters=0`) verificado tras el cierre del 2026-12-19. **Acumulado
  estimado de la spec 016:** T-05 ~0,423 € + T-06 ~0,43 € + T-07 ~0,126 € +
  T-09 ~0,43 € + T-10 ~0,86 € = **~2,27 € de 2 €** (techo superado en ~0,27 €
  por la **Desviación aprobada** de la 4.ª ventana). Detalle en
  `specs/016-Genie-Ontology/evidence/t10-video.md`.
- **T-11 — documentación, tests, convergencia y cierre (2026-12-20): 0 €; sin
  runs ni ventanas SQL; factura real `[NO VERIFICADO]`.** Desarrollo offline:
  actualización de `docs/RUNBOOK.md` (§9.12, paso manual consolidado),
  `docs/DATA_SOURCES.md` (§5.3), `docs/costs.md` (método y cierre T-10/T-11),
  `databricks_notebooks/tests/test_genie_ontology_docs.py` (tests de
  documentación, coste y convergencia) y `specs/016-Genie-Ontology/convergence.md`
  (matriz RF-1..RF-14 en verde salvo RF-12 en **Desviación aprobada**;
  `--require-green` rc=0), sin red, sin clúster, sin SQL ni deploy; precios y
  cargos reales de Genie Agent `[NO VERIFICADO]`. **Cierre acumulado de la spec
  016:** **~2,27 € de 2 €** con **Desviación aprobada** (4/3 ventanas SQL:
  T-06 #1, T-09 #2, T-10 #3 y la 4.ª ventana aprobada el 2026-12-19); factura
  real DBU/Azure y Account Console `[NO VERIFICADO]`. Detalle en
  `specs/016-Genie-Ontology/evidence/t11-close.md`.

## Spec 017 (CV-Recommender)

- **T-07 — run real de dev #1 y diagnóstico de integración (2026-12-27): ~0,315 € estimados; factura real `[NO VERIFICADO]`.** 5 ejecuciones parciales del job dev `elt` (`only: ["Build_CV_Recommender"]`) sobre el clúster de job `tm-lens-job` (`Standard_D4ds_v4` single-node, ~0,75 €/h), sin SQL warehouse (0 ventanas; `warehouses list` `STOPPED` con `num_clusters=0` antes y después): 4 intentos de diagnóstico (timeout de setup con `timeout_seconds=300` en run parcial; carga de configuración/banco; filtro de contrato en `job_id`; registro UC con experimento absoluto y directorio de modelo MLflow) que suman 1 028,897 s, y el run real final `1054417408508777` (tarea `781252123853112`, `SUCCESS`, 483,724 s = setup 381 s + ejecución 102 s; notebook 77,8 s). El run final registró en MLflow el experimento compartido `talent-market-lens/cv-recommender` (run `7b87376a49f34da6a642a08c60b2dae5`), versión `2` `READY` del modelo `job_offers_dev.ops.talent_market_lens_cv_recommender` con alias `challenger` y `model_version` `v20261216-e9e0a589` (backend `numpy` 2.1.3; `mlflow` 3.0.1), y **gate rechazado** (4 métricas bajo umbral), sin publicación ni `champion`. Total estimado T-07: **~0,315 €** (1 512,621 s × 0,75 €/h; techo parcial 0,35 € no superado; margen ~0,035 €). Deploy dev, experimento y contenedor de modelo: 0 €. Detalle y comandos en `specs/017-CV-Recommender/evidence/t07-publish.md`. **Pendiente:** calibración de umbrales/cobertura y publicación real con gate en verde (T-08/T-13); factura real DBU/Azure/Account Console `[NO VERIFICADO]`.
- **T-08 — monitorización/deriva/rollback y run real de dev #2 (2026-12-28): ~0,128 € estimados; factura real `[NO VERIFICADO]`.** 1 ejecución parcial del job dev `elt` (`only: ["Build_CV_Recommender"]`, run `490782787207524`, tarea `389110871649080`, `SUCCESS`, 616,643 s = setup 442 s + ejecución 174 s; notebook 118,188 s) sobre `tm-lens-job` (`Standard_D4ds_v4` single-node, ~0,75 €/h), sin SQL warehouse (0 ventanas; `warehouses list` `STOPPED` con `num_clusters=0` antes y después). Para el run parcial se subió temporalmente `timeout_seconds` de `Build_CV_Recommender` a 900 s en dev (el arranque del clúster consume ~442 s; igual que en T-07) y se restauró a 300 s con redeploy dev al terminar (job dev verificado a 300 s; job 1800 s). Deploy dev, validación y lectura de metadatos UC: 0 €. El run registró en MLflow el experimento compartido `talent-market-lens/cv-recommender` (run `b742090aef4b4976ad2f5ab604291e76`, `FINISHED`), versión `3` `READY` del modelo `job_offers_dev.ops.talent_market_lens_cv_recommender` con alias `challenger` y `model_version` `v20261216-d25f82ea` (`git_commit` resuelto por el bundle `e1ecc4a2e8ee107651f51c5f3e5dc1c5a1cf0caa`, backend `numpy` 2.1.3, `mlflow` 3.0.1), con **gate rechazado** (mismas 4 métricas bajo umbral que el run #1; no se maquillaron umbrales) y sin publicación ni `champion`. Escribió la primera fila real en `job_offers_dev.ops.recommender_runs` (tabla Delta gestionada, 42 columnas; `status=ok`, `row_written=true`, `duplicate=false`, lectura de vuelta `ok`, 1 fila; `gate_status=rejected`; deriva baseline `sin run anterior`; alertas `freshness_stale`, `gate_rejected`, `threshold_failed:mrr|ndcg_at_10|precision_at_5|recall_at_10`, `alert_level=critical`; `data_age_days=12`; coste de fila estimado con la duración del build 118,188 s → 0,024623 €). Coste estimado del run (duración total 616,643 s × 0,75 €/h): **~0,128 €** (techo parcial 0,35 € no superado; **acumulado bloque B T-07+T-08 ~0,443 € ≤ 0,70 €**). Detalle y comandos en `specs/017-CV-Recommender/evidence/t08-monitor.md`. **Pendiente:** calibración de umbrales/cobertura, publicación real con gate en verde, rollback real en ADLS, job completo y factura real DBU/Azure/Account Console `[NO VERIFICADO]`.

- **T-13 — auditoría del corpus real y evaluación realista (2027-01-01): ~0,226 € estimados; factura real `[NO VERIFICADO]`.** 2 ejecuciones parciales del job dev `elt` (`only: ["Build_CV_Recommender"]`) sobre `tm-lens-job` (`Standard_D4ds_v4` single-node, ~0,75 €/h), sin SQL warehouse (0 ventanas; `warehouses list` `STOPPED` con `num_clusters=0` antes y después), sin prod, sin Vector Search ni Model Serving: (1) run `657660271139074` (tarea `435455704300678`, `SUCCESS` del job, 511,099 s = setup 382 s + ejecución 128 s; notebook 81,850 s) que degradó en el registro MLflow por un bug de anidado/variable sombreada en el notebook (`_trainer` devolvía el resumen de auditoría; corregido en el mismo T-13: helpers de auditoría fuera de `_trainer` y variable `audit_summary`, con test de estructura del notebook) y dejó fila ops `degraded`; (2) run `455698797338541` (tarea `366440449881296`, `SUCCESS`, 575,371 s = setup 413 s + ejecución 161 s; notebook 112,992 s) con el notebook corregido: auditó el `fact_offers` completo (38 863 ofertas; 63 664 pares oferta-skill; tasa de skills desconocidas 0,402001; cobertura salarial 0,294162), generó el fixture `real_corpus_v1` (600 perfiles, 131 991 bytes) y registró en MLflow `talent-market-lens/cv-recommender` (run `03f91a18de534564bbaa92f54b5c9e05`, `FINISHED`) la versión `4` `READY` de `job_offers_dev.ops.talent_market_lens_cv_recommender` con alias `challenger` y `model_version=v20261216-c0df61e1`; **gate rechazado** con la evaluación `eval_v2` (mrr 0,546455, ndcg_at_10 0,202904, recall_at_10 0,050024 y skill_coverage 0,558621 bajo umbral; sin maquillar umbrales), sin publicación ni `champion`; fila real en `job_offers_dev.ops.recommender_runs` (`status=ok`, `row_written=true`, lectura de vuelta 1 fila, `alert_level=critical`). Para los runs parciales se subió temporalmente `timeout_seconds` de `Build_CV_Recommender` a 900 s y se restauró a 300 s con redeploy dev verificado (`jobs get` → `timeout_seconds=300`). Coste estimado: 1 086,470 s × 0,75 €/h = **~0,226 €** (techo parcial T-13 0,30 € no superado; margen ~0,074 €; **acumulado del bloque C2 ~0,226 € ≤ 0,85 €**). Deploy dev, validación, `bundle summary` y lecturas de metadatos/experimentos: 0 €. Detalle y comandos en `specs/017-CV-Recommender/evidence/t13-quality-eval.md`. **Pendiente:** factura real DBU/Azure/Account Console `[NO VERIFICADO]`; banco v2, calibración de umbrales/configs y gate en verde en dev (T-14–T-17).
- **T-14 — corpus, taxonomía, banco sintético v2 y escáner de `job_id` (2027-01-02): 0 €.** Trabajo offline (sin red, sin Spark/SQL, sin Databricks CLI ni warehouse, sin runs de dev ni prod; 0 ventanas SQL; factura real `[NO VERIFICADO]`). Exención acotada de `job_id` de 9 dígitos en el escáner (`field_value_exemptions` limitado al campo `job_id`), política de corpus versionada (`corpus_policy_v1.json`, ventana 180 días, estratos y suelo salarial), taxonomía/alias v2 (140 skills, 541 alias, 0 conflictos, sin activar por defecto), banco sintético v2 determinista `fixtures/synthetic_cvs_v2/` (400 CVs, 10 estilos con cambio de carrera y multirrol, abreviaturas, negaciones v1 y orden variable, 385 392 bytes), evaluación v2 con `eval_splits` del manifiesto restringido a calibración+validación (`test` reservado), manifiesto `taxonomy_version: "v1"`, relevancia acotada y caché de salario sin cambios de resultados, y medición offline de rendimiento (peor caso 53,6 s con 300 casos sobre 600 perfiles, variación de host ±2×, dentro del timeout de 300 s). Tests: 30 passed en el filtro oficial de `test_cv_recommender_eval.py` (53 en el fichero) y 15 en `test_cv_recommender_corpus.py`; 12 ficheros `test_cv_recommender_*.py` en verde (368 tests). Detalle y comandos en `specs/017-CV-Recommender/evidence/t14-corpus-bank.md`. **Pendiente:** banco v2/calibración/umbrales v2, gate `promoted` en dev, medición única de `test`, paridad JS con banco v2, reducción real de `unknown_skill_rate` y tiempo del notebook completo en el job `[NO VERIFICADO]` → T-15–T-17/T-19.
- **T-15 — calibración de retrieval/ranking/embeddings con split calibración/validación/test (2027-01-02): 0 €.** Trabajo offline (sin red, sin Spark/SQL, sin Databricks CLI ni warehouse, sin runs de dev ni prod; 0 ventanas SQL; factura real `[NO VERIFICADO]`, no aplica). Harness `evaluate.calibrate` + `cli.py calibrate` sobre el corpus real `fixtures/real_corpus/` (600 perfiles, `data_date` 2026-12-16), el banco v2 congelado `fixtures/synthetic_cvs_v2/` (200 calibración + 100 validación; 100 `test` excluidos sin medir: `test_split_measured=false`) y dos rejillas pre-registradas acotadas (`config/calibration_grid_v2.json` 15 candidatos, ronda 1: ningún candidato confirmó en validación; `config/calibration_grid_v2b.json` 6 candidatos, ronda confirmatoria: seleccionado `rerank_hybrid_55` con pesos `hybrid 0.55 / skills_matched 0.18 / skills_missing -0.10 / role 0.10 / seniority 0.06 / location 0.04 / salary 0.03 / freshness 0.04`; `rrf` descartado por la guarda de MRR en validación; `features_dim8` confirmado pero no seleccionado). Configs v2 nuevas `features_v2.json`/`ranking_v2.json`/`retrieval_v2.json`/`rerank_v2.json` + `calibration_selection_v2.json` (v1 intactas y por defecto); `skill_weighting="idf"` implementado y no activado; informe de calibración canónico reproducible byte a byte (ronda 2: 104 613 bytes, SHA-256 `4375f223…0add5b` en dos ejecuciones de 67,75 s y 68,17 s). Ganancia del seleccionado frente a v1 (calibración → validación): MRR 0,482499 → 0,495664 (+0,013165) y 0,589704 → 0,599174 (+0,009470); nDCG@10 +0,008884 y +0,009976; P@5 +0,012270 y +0,005556; R@10 +0,011346 y +0,011512; `skill_coverage`, `unknown_skill_rate`, `abstention_accuracy` y holdout sin cambios. Tests: `test_cv_recommender_eval.py` 60 passed, `test_cv_recommender_retrieval.py` 39 passed (filtro oficial 39/39), `test_cv_recommender_features.py` 30 passed (filtro 30/30), `test_cv_recommender_cli.py` 31 passed, `test_cv_recommender_contract.py` 44 passed y regresión de los 12 ficheros `test_cv_recommender_*.py` 386 passed (368 previos + 18 nuevos); CLI `validate` y `convergence --check` (17 RF) rc=0. Detalle y comandos en `specs/017-CV-Recommender/evidence/t15-ranking-improvement.md`. **Pendiente:** paridad JS de `rerank_v2` (T-16), configs v2 activas en el job dev, `thresholds_v2`, gate `promoted`, medición única de `test`, taxonomía v2/`unknown_skill_rate` real y frescura real `[NO VERIFICADO]` → T-16/T-17/T-19.
- **T-16 — paridad exacta de la página pública, fixtures dorados y artefactos (2027-01-02): 0 €.** Trabajo offline (sin red, sin Spark/SQL, sin Databricks CLI ni warehouse, sin runs de dev ni prod; 0 ventanas SQL; factura real `[NO VERIFICADO]`, no aplica). Motor JS con espejo de configs v1/v2 (`retrieval_v1`/`rerank_v1`/`salary_v1`, `retrieval_v2`/`rerank_v2`) y selección por `ranking_version` del artefacto (`ranking_v1` rollback, `ranking_v2` activo; rechazo de versión desconocida y de `skill_weighting="idf"` no activo; `features_v2`/`ranking_v2` viven en el artefacto); golden `site_golden_v2` con 19 txt + 7 PDF + 1 PII + 8 escenarios (`rrf_v2_top3` nuevo) + 13 casos variados del banco v2 de `calibration`/`validation` (nunca `test`) + 2 casos `v1_compat` de rollback; `golden.json` 470 288 bytes SHA-256 `090df1a5…dd5a` reproducible byte a byte (1,421 s y 1,254 s); `artifact_fixture.json` regenerado con `features_v2`+`ranking_v2` (21 234 bytes ≤ 2 MiB, SHA-256 `deefbee5…994b`, reproducible 0,654 s y 0,716 s) y `fixtures/valid` v2 (3 201 bytes); 16 tests Node, 19 tests site y regresión de los 12 `test_cv_recommender_*.py` **387 passed**; `cli.py validate`, `convergence --check`, `public_artifact_check` y `git diff --check` rc=0; `contract_v1.json`, `dashboard.yml` y `elt.job.yml` sin cambios. Detalle y comandos en `specs/017-CV-Recommender/evidence/t16-parity.md`. **Pendiente:** configs v2 activas en el job dev, `thresholds_v2`, gate `promoted`, medición única de `test`, taxonomía v2/`unknown_skill_rate` real, frescura real y artefacto real publicado `[NO VERIFICADO]` → T-17/T-19.
- **T-17 — umbrales v2, gate en verde, publicación real en dev y medición única de `test` (2027-01-02): ~0,234 € estimados (techo ≤0,55 €; factura real `[NO VERIFICADO]`).** Autorización explícita de la persona el 2027-01-02 («Sí, autorizo los runs dev»; estimado ~0,25–0,45 €, techo ≤0,55 €, hasta 3 ejecuciones parciales `only: ["Build_CV_Recommender"]`). Fase 1 offline: 0 € (umbrales `thresholds_v2`/`publish_v2`, activación v2 de configs/taxonomía/defaults/CLI/notebook, 398 tests en verde; baseline offline `v20261216-7a75e8ec` sobre `real_corpus` 600 perfiles, cal+val: recall 0,434589, precision 0,287660, MRR 0,507826, nDCG@10 0,387005, coverage 0,729869, unknown 0,065910). Fase 2 dev: 2 ejecuciones parciales de `Build_CV_Recommender` sobre `tm-lens-job` (`Standard_D4ds_v4` single-node, ~0,75 €/h), sin SQL warehouse (0 ventanas; `warehouses list` `STOPPED` con `num_clusters=0` antes y después), sin prod: (1) run `766737102778230` (tarea `313362540046627`, `SUCCESS`, 578,253 s = setup 412 s + ejecución 165 s; notebook 118,388 s) con configs v2 + taxonomía v2 + `thresholds_v2`/`publish_v2` y `eval_splits=calibration,validation`: **gate `promoted`** (0 fallos/regresiones; recall 0,460366, precision 0,272131, MRR 0,559709, nDCG@10 0,425466, coverage 0,781194, unknown 0,065910, abstention 1,0, determinism true), `model_version=v20261216-dbb00ff0`, artefacto promovido 203 854 bytes SHA-256 `1b576f38…12d42c8` con `meta.json` (712 B), copia pública `gold/web_export_dev/recommender.json` byte a byte idéntica y `latest.json` actualizado; MLflow run `77c1dd6850d24a5ba95ce98967ad6924` `FINISHED` (experimento compartido `talent-market-lens/cv-recommender`), versión `5` `READY` del modelo `job_offers_dev.ops.talent_market_lens_cv_recommender` con alias `challenger`; primera fila real de T-17 en `job_offers_dev.ops.recommender_runs` (`row_written=true`, `duplicate=false`, `readback.ok=true` 1 fila; alertas `freshness_stale`, `metric_regression:precision_at_5`, `metric_regression:unknown_skill_rate`; deriva warning frente al run T-13, `skill_tv=0.175483`, `volume_delta=0`; `alert_level=warning`); (2) run `990020623304069` (tarea `158193359850162`, `SUCCESS`, 542,823 s = setup 381 s + ejecución 161 s; notebook 111,603 s) de idempotencia con los mismos datos: mismo `model_version`, gate `promoted`, `version_created=false`/`public_updated=false`/`latest_updated=false`, `public_matches_version=true`, segunda fila ops (`row_written=true`, `duplicate=false`, `readback.ok=true`; `alerts=["freshness_stale"]`; `drift_level=none`, `skill_tv=0`, `volume_delta=0`), MLflow versión `6` `challenger`. Coste estimado dev: (578,253 + 542,823) s × 0,75 €/h = **~0,234 €** (2 de 3 runs; techo ≤0,55 € no superado; margen ~0,316 €; acumulado bloque C2 T-13 ~0,226 € + T-17 ~0,234 € ≈ 0,460 € ≤ 0,85 €). Deploy/validación/lecturas/descarga: 0 €; `resources/elt.job.yml` sin cambio neto (timeout dev temporal 900 restaurado a 300 con redeploy verificado). Medición única offline de `test` con el artefacto promovido (`thresholds_v2`): 74 consultas (66 banco + 8 holdout), 7/8 métricas cumplen (recall 0,376094, precision 0,272727, MRR 0,48145, nDCG@10 0,333761, coverage 0,79, abstention 1,0, determinism true) y `unknown_skill_rate=0,080527 > 0,08` por 0,000527 (0,05 pp); sin re-tuning sobre `test`; documentado en `specs/017-CV-Recommender/evidence/t17-gate-dev.md`. **Pendiente:** decisión de la persona sobre el margen de `unknown_skill_rate` en `test`, frescura real y publicación pública (T-19/T-20), prod, job completo, documentación/CI y factura real `[NO VERIFICADO]`.
