# Uso del banco

## Requisitos

Usá Docker con contenedores Linux y Docker Compose. Los comandos siguientes se ejecutan en PowerShell desde la raíz del repositorio. El servicio `simulator` usa la CLI del banco y monta `configs/` en `/app/configs` como solo lectura.

## Configuración y ContactPlan

La entrada es un objeto JSON en UTF-8 sin BOM. `ExperimentBankDocument` requiere `schema_version: 2`, `seed`, `scenario` y `experiments`. El escenario declara `id`, `horizon_seconds` y `contact_plan_file`. Puede incluir `description` y `notes`. El cargador resuelve `contact_plan_file` desde el directorio del JSON que lo declara.

El ContactPlan pertenece al escenario. Su [definición documental](../configs/contact-plans/alessi-baseline.json) incluye `contact_plan_id`, nodos lógicos y ventanas dirigidas. Cada contacto tiene identificador, origen, destino, inicio y fin en segundos simulados, tasa en bit/s y retardo de propagación en segundos. Para usar otro plan, apuntá una configuración nueva a su definición y revisá el horizonte, la carga y los temporizadores. Si el insumo es un plan nativo CPD, [importalo primero](CPD.md).

`experiments` selecciona las familias por las claves presentes, con al menos un bloque completo. La CLI resuelve las familias en orden E1, E2, E3 y, si se declara, `e3_sensitivity`. La sensibilidad es una opción del banco fuera del conjunto académico principal. Cada familia genera la matriz de tratamientos que define su protocolo. El [banco Alessi](../configs/experiments/alessi-bank-v2.json) muestra los campos de una configuración completa. Las configuraciones y los planes se validan al leerlos y se rechazan claves duplicadas, campos desconocidos y tipos incompatibles.

## Inspeccionar y ejecutar

El [ejemplo mínimo](../configs/examples/alessi-e1-minimo.json) genera seis eventos por tratamiento con el plan versionado de Alessi. E1 resuelve Individual, Batch 2 y Batch 3. La identidad del escenario y la carga de este ejemplo son propias.

```powershell
docker compose build simulator
docker compose run --rm -T simulator --help
docker compose run --rm -T simulator inspect --config /app/configs/examples/alessi-e1-minimo.json
```

`inspect` muestra el escenario, el plan y los tratamientos que se prepararían. Incluye los parámetros resueltos de carga, capacidad y fallos cuando correspondan.

Para publicar resultados, creá un padre de salida en el host, montalo con escritura y elegí un hijo nuevo. El comando `run` de este bloque sí ejecuta la simulación.

```powershell
$parent = Join-Path (Get-Location).Path 'workspace/runs'
New-Item -ItemType Directory -Force -Path $parent | Out-Null
$runName = 'e1-minimo-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')

docker compose run --rm -T -v "${parent}:/out" simulator run --config /app/configs/examples/alessi-e1-minimo.json --output "/out/$runName"
```

Con `--output` las rutas se interpretan dentro del contenedor y el banco exige un destino que todavía no exista. Usá un directorio distinto para cada repetición y guardá las entradas exactas junto con su procedencia. Sin `--output`, el resultado se presenta en consola.

## Qué publica el banco

| Artefacto | Contenido |
| --- | --- |
| `e1.json`, `e2.json`, `e3.json` | Un archivo por familia publicada, con `campaign_manifest` y `run_results`. |
| `campaign_manifest` | Identidad y estado de campaña. Cada entrada de `runs` registra el índice, la etiqueta, las identidades y el manifiesto de la corrida, con especificación, estado y métricas. |
| `bank-index-0000.json` | Instantánea inicial de intención, procedencia y tratamientos registrados. |
| `bank-index-0001.json` y siguientes | Instantáneas inmutables de cada avance de publicación. |
| `bank-index.json` | Índice final con configuración y plan, procedencia, estados y tamaño y SHA-256 de los artefactos registrados. |

Un checkpoint permite auditar el avance observado. La ejecución interrumpida se repite en un destino nuevo. Conservá la publicación parcial y su último índice para el diagnóstico. Un archivo completo puede quedar sin registrar si el proceso se interrumpe entre su publicación y el checkpoint que lo incorpora.

En E2 indexado, un fallo de almacenamiento puede detener la ejecución con sólo un prefijo de tratamientos observados. Revisá el `terminal` de cada corrida y `execution_status` por separado de `publication_status`. Un `terminal: null` indica que el checkpoint carece de una observación terminal para ese tratamiento. Los fragmentos temporales retenidos sirven para diagnóstico.

## Verificar una publicación

Trabajá con la publicación detenida y montada como solo lectura. Para verificar el resultado del ejemplo:

```powershell
docker compose run --rm -T simulator verify --help
docker compose run --rm -T -v "${parent}:/out:ro" simulator verify "/out/$runName"
```

`verify` acepta una ruta de directorio o de índice. Para un directorio elige `bank-index.json` si existe y, en su ausencia, el checkpoint numerado más alto. Comprueba estructura, presencia, tamaño y SHA-256 de los archivos registrados. Devuelve **0** para publicación completa, **1** para cualquier otro estado documental y **2** para uso inválido.

Leé juntos `document_integrity`, `set_publication` y el diagnóstico por archivo. Un checkpoint válido puede estar `unclosed`. El informe indica `scientific_semantics: not_checked`. Para un cotejo de resultados y procedencia, consultá [Evidencia y reproducibilidad](EVIDENCIA_Y_REPRODUCIBILIDAD.md).

## E1 · Agrupamiento

E1 conserva la carga y compara Individual, que agrupa un evento por unidad, con los tamaños de lote declarados en `batch_sizes`. Compará SyncUnits creadas, tráfico de aplicación por enlace y total, persistencia, confirmación, frescura en Tierra y convergencia. La frescura mide desde la generación hasta la primera persistencia terrestre. Las oportunidades de transmisión pueden afectar el agrupamiento efectivo, así que conviene leer cantidad de unidades y bytes junto con frescura.

## E2 · Carga

E2 empareja Individual y Batch para cada fracción `f` de `offered_load_fractions`. La capacidad de referencia `C_ref` suma los bytes nominalmente serializables en el tramo Marte → Relé durante el solapamiento de sus ventanas con el intervalo de capacidad. El intervalo empieza en `start_time_sim`. Su extremo se declara en `capacity_interval_end_sim`, con `null` para usar el horizonte. El intervalo sólo interviene en el cálculo de capacidad. La simulación conserva los contactos del escenario.

El banco planifica `N = floor(f × C_ref / individual_syncunit_bytes)` eventos, a una tasa `N / generation_duration_seconds`. El tamaño canónico Individual se usa en ambos brazos. La misma fracción puede producir distintos conteos absolutos en dos planes. Compará escenarios a igual fracción para estudiar presión nominal, o diseñá cargas equivalentes para comparar volúmenes absolutos.

| Símbolo | Lectura al cierre |
| --- | --- |
| G | Eventos generados |
| P | Eventos únicos persistidos en Tierra |
| C | Eventos cuya confirmación conoce Marte |
| M = G − P | Sin persistencia terrestre |
| U = P − C | Persistidos en Tierra con confirmación pendiente en Marte |
| B = G − C = M + U | Pendientes de confirmación en Marte |

**Tierra posee ≠ Marte conoce.** `P/G` y `C/G` usan el mismo denominador. El estado `converged` exige carga generada, backlog cero y ausencia de huecos. El instante `converged_at_sim` se informa para una carga cerrada y se distingue de `time_sim`, el tiempo del motor al terminar. El banco usa `PROFILE_HORIZON_SETTLED` para completar trabajo de transporte causal ya programado según la política de parada. Un terminal normal puede coexistir con backlog y falta de convergencia.

## E3 · Recuperación

| Tratamiento | Política | Pérdida dirigida |
| --- | --- | --- |
| A | Emisor, `sender-driven` | Control |
| B | Emisor, `sender-driven` | Sí |
| C | Receptor, `receiver-driven` | Control |
| D | Receptor, `receiver-driven` | Sí |

La pérdida silenciosa se configura para el primer intento del evento dirigido en Relé → Tierra. `loss_sequence_number` empieza en cero y selecciona una posición interna de la carga. Revisá si el intento llegó a ocurrir y la pérdida se activó. El emisor puede reintentar al vencer el temporizador de ACK. El receptor puede solicitar reparación al detectar un hueco.

Leé por separado pérdida, detección, disparador, persistencia recuperada y confirmación en Marte. El vencimiento de un temporizador acredita el disparador. La recuperación efectiva depende de las oportunidades de ida y de retorno.

## Diagnóstico

| Síntoma | Comprobación |
| --- | --- |
| Docker no responde | Confirmá que el motor de Docker está iniciado y que usa contenedores Linux. |
| Configuración o plan ilegible | Revisá UTF-8 sin BOM, tipo de cada campo, ruta interna del contenedor y ruta del plan relativa al JSON. |
| E2 rechaza la carga | Revisá la capacidad nominal positiva, el intervalo y que la fracción produzca al menos un evento. |
| E3 tiene una configuración rechazada | Revisá secuencia interna, horizonte y temporizadores. |
| Hay backlog al cierre o no se activó la pérdida | Consultá ventana, intento dirigido, terminal y P/C antes de interpretar el resultado. |
| Salida existente, fallo de escritura o recursos agotados | Conservá los diagnósticos y el último checkpoint. Revisá permisos, memoria y espacio para fragmentos y resultado, y usá otro hijo para repetir. |
