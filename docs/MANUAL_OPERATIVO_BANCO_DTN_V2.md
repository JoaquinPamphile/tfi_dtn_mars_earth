# Manual operativo del banco experimental DTN-native V2

Este manual cubre la generación de un plan CPD, su importación, la preparación de tratamientos, la publicación, la comprobación y la lectura de resultados. Los ejemplos se ejecutan desde la **raíz del repositorio TFI** en Windows PowerShell 5.1, con Docker Desktop en modo Linux y Compose v2. Cada bloque PowerShell contiene un comando por línea. Los parámetros y archivos oficiales se conservan como entradas de solo lectura. La [guía rápida](GUIA_RAPIDA_BANCO_DTN_V2.md) reúne los accesos habituales.

## Índice

| Capítulo | Tema |
|---|---|
| I | [Modelo y arquitectura](#modelo) |
| II | [Entorno y prueba mínima](#entorno) |
| III | [Contact Plan Designer](#cpd) |
| IV | [Importación del nativo de CPD](#importacion) |
| V | [Configuración de escenarios y protocolos](#configuracion) |
| VI | [Inspección y ejecución](#ejecucion) |
| VII | [Publicación y artefactos](#artefactos) |
| VIII | [Verificación](#verificacion) |
| IX | [Comparaciones dentro de un plan](#mismo-plan) |
| X | [Comparaciones entre planes](#distintos-planes) |
| XI | [Regresión de Alessi contra RC1](#rc1) |
| XII | [Explorador Streamlit](#explorador) |
| XIII | [Diez recetas operativas](#recetas) |
| XIV | [Diagnóstico](#diagnostico) |
| XV | [Preservación y reproducibilidad](#reproducibilidad) |
| Anexos | [Glosario, configuración, CLI, árbol, métricas, arquitectura, experimentos y procedencia](#anexos) |
| Cierre | [Validaciones y capacidades](#validacion) |

<a id="modelo"></a>

## I. Modelo y arquitectura

El banco mide una aplicación de sincronización de telemetría en escenarios donde los nodos se comunican por ventanas. Marte genera y conserva eventos en su estado local. El relé emulado ofrece un salto intermedio hacia Tierra y un camino de retorno. Tierra puede haber persistido un evento aunque Marte todavía ignore ese hecho. Marte lo conoce al aplicar el `ApplicationAck`. Los controles experimentales permiten estudiar agrupamiento, presión de carga y recuperación.

El **ContactPlan pertenece al escenario**. Describe arcos dirigidos con ventanas semiabiertas `[inicio, fin)`, tasa en bit/s y retardo en segundos. Cada sentido requiere su propia oportunidad. `ContactPlanDefinition` añade identificador, tipo de fuente, nodos declarados y procedencia. El `Scenario` usado por el motor integra los contactos, la identidad y el horizonte simulado. `scenario_adapter` lleva la definición documental al escenario operativo. El mismo escenario puede utilizarse con E1, E2, E3 y sensibilidad.

`ScientificRunSpec` fija escenario, semilla, carga, estrategia y políticas efectivas de una corrida. La configuración de banco selecciona familias y sus parámetros. La resolución del banco expande cada familia en tratamientos y genera identidades antes de correr. La cola de acciones usa tiempo simulado y desempate determinista. La carga se programa por calendario, el transporte aplica ventanas, serialización y propagación, y el runtime registra los efectos en almacenamiento lógico y en la traza.

`SyncUnit` es una unidad de la aplicación, distinta de un Bundle BPv7. `ApplicationAck` es la confirmación de aplicación, distinta de un informe de estado BPv7. BPv7, LTP y CGR quedan fuera de esta implementación. La persistencia lógico-experimental representa un cambio de estado del modelo, con resultados exportados como evidencia. Las unidades, los ACK y las solicitudes de hueco consumen capacidad según la contabilidad del transporte emulado.

~~~mermaid
flowchart LR
    Y["YAML de CPD"] --> N["CPD · native/plan.json"]
    N --> I["tools/importers/cpd · importación"]
    I --> P["ContactPlanDefinition"]
    P --> A["experiments/scenario_adapter · Scenario"]
    B["JSON de banco V2"] --> R["experiments/experiment_bank"]
    A --> R
    R --> S["ScientificRunSpec · tratamientos"]
    S --> E["core/simulation · agenda determinista"]
    E --> W["core/runtime · aplicación y transporte emulado"]
    W --> M["Métricas, trazas y resultados"]
    M --> J["cli/bank · publicación indexada"]
    J --> V["verify y análisis científico"]
    V --> X["explorer · Streamlit"]
~~~

Reproducir exige conservar las entradas efectivas, la imagen y la composición de código, la semilla, las versiones, el protocolo y los hashes. La coincidencia de parámetros de un brazo y la coincidencia documental de una publicación son comprobaciones distintas. Véanse [módulos](#anexo-f) e [identidades](#anexo-h).

<a id="entorno"></a>

## II. Preparación del entorno y prueba mínima

1. Instalá Git y Docker Desktop con contenedores Linux y Compose v2. Abrí Docker Desktop y esperá a que el servidor esté accesible. Usá Windows PowerShell 5.1 (`powershell.exe`) o una versión posterior compatible con estos ejemplos. Python y sus paquetes se instalan en las imágenes.
2. Abrí una terminal en tu copia. Si está en la ruta usada en el TFI, entrá con el primer comando. En otra máquina usá el equivalente de tu carpeta clonada. Deben aparecer `docker-compose.yml`, `backend/`, `configs/` y `docs/` en esa carpeta.

~~~powershell
Set-Location 'D:\PROYECTOS\TFI-DTN\tfi_dtn_mars_earth'
Get-Location
Test-Path .\docker-compose.yml
$PSVersionTable.PSVersion
git --version
docker version
docker info --format '{{.OSType}} {{.MemTotal}}'
docker compose version
docker compose -p tfi-manual config --services
docker compose -p tfi-manual build simulator
if ($LASTEXITCODE -ne 0) { throw 'Falló el build del banco' }
docker compose -p tfi-manual run --rm -T simulator --help
docker compose -p tfi-manual run --rm -T simulator verify --help
docker compose -p tfi-manual run --rm -T test python --version
docker compose -p tfi-manual run --rm -T test python -m pip show pydantic
docker compose -p tfi-manual run --rm -T test python -m importers.cpd.cli --help
~~~

El servidor debe indicar `linux`. `test` y `simulator` comparten `tfi-dtn-mars-earth-test`. Un tag local puede apuntar a una imagen anterior. Si `verify` sale como desconocido, reconstruí con el checkout correcto y repetí la ayuda. Si Docker muestra solo la sección cliente, resolvé el arranque del servidor antes del build.

3. Conocé los montajes. `simulator` monta `configs/` como `/app/configs:ro`. `test` monta también `evidence/` como `/app/evidence:ro`. Para cada receta montá entradas propias en `/demo:ro` y un directorio padre de salida distinto en `/out`. Docker crea el hijo de cada publicación. `workspace/` contiene artefactos locales que pueden faltar en un clon limpio. Los ejemplos de este manual están en `docs/manual-dtn-v2-ejemplos/`, y el plan base de Alessi está en `configs/contact-plans/alessi-baseline.json`.

4. Hacé la prueba mínima. La carpeta se crea bajo `workspace/scratch`. Los resultados quedan en el host y el contenedor de una sola ejecución se elimina con `--rm`.

~~~powershell
$demoRel = 'workspace/scratch/manual-alessi-minimo-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')
New-Item -ItemType Directory -Path "$demoRel/inputs","$demoRel/out" | Out-Null
$demo = (Resolve-Path $demoRel).Path
Copy-Item docs/manual-dtn-v2-ejemplos/banco-alessi-minimo.json "$demo/inputs/"
Copy-Item configs/contact-plans/alessi-baseline.json "$demo/inputs/contact-plan.json"
docker compose -p tfi-manual run --rm -T -v "${demo}:/demo:ro" simulator inspect --config /demo/inputs/banco-alessi-minimo.json
if ($LASTEXITCODE -ne 0) { throw 'Falló inspect' }
docker compose -p tfi-manual run --rm -T -v "${demo}:/demo:ro" -v "${demo}/out:/out" simulator run --config /demo/inputs/banco-alessi-minimo.json --output /out/run-01
if ($LASTEXITCODE -ne 0) { throw 'Falló run' }
docker compose -p tfi-manual run --rm -T -v "${demo}/out:/out:ro" simulator verify /out/run-01
if ($LASTEXITCODE -ne 0) { throw 'Publicación mínima incompleta' }
Get-ChildItem "$demo/out/run-01"
~~~

Esperá tres tratamientos E1 de seis eventos, un `e1.json`, el índice final, checkpoints y `set_publication: complete`. Cada tratamiento usa el mismo dataset de la campaña, con Individual, Batch 2 y Batch 3 respectivamente.

| Operación | Comando desde la raíz | Efecto |
|---|---|---|
| Estado del proyecto | `docker compose -p tfi-manual ps -a` | Lista contenedores de ese proyecto. |
| Logs de un contenedor conservado | `docker logs tfi-manual-alessi` | Lee stdout y stderr del contenedor nombrado en la [receta 1](#r1). |
| Cierre del proyecto temporal | `docker compose -p tfi-manual down` | Retira contenedores y red del proyecto. Los directorios del host montados por bind siguen disponibles. |
| Limpieza de un contenedor finalizado | `docker rm tfi-manual-alessi` | Retira ese contenedor. Guardá sus logs y `docker inspect` antes. |
| Espacio Docker | `docker system df` | Muestra imágenes, contenedores, volúmenes y caché. |

Conservá imágenes y contenedores históricos si su identidad o logs aún son necesarios. Para una limpieza puntual, eliminá recursos que puedas identificar por nombre o ID. Las salidas científicas y las entradas deben residir en carpetas del host.

<a id="cpd"></a>

## III. Contact Plan Designer

### Obtener y reconocer CPD

CPD calcula contactos por geometría y restricciones de enlace y aplica diseño de recursos. La web sirve para construir, importar, inspeccionar, editar y exportar derivados. Para el banco se usa la CLI de una revisión acreditada. El repositorio oficial fue identificado en la ayuda pública y en el registro de la campaña. La revisión validada localmente para el ejemplo es `e847f046d350dbf4cbbf4939282b740b279f2276`. [Herramienta y ayuda oficial](https://contact-plan-designer.space/) · [Repositorio Inria](https://gitlab.inria.fr/jfraire/contact-plan-designer).

1. Creá un clon **externo al código TFI, en una carpeta nueva** dentro de `workspace/scratch`. El checkout siguiente afecta solamente ese clon CPD. Si ya tenés la imagen validada, podés comprobar su ID y usarla como `$cpdImage`. Un build nuevo resuelve dependencias. Archivá la imagen o digest y el freeze para una repetición estricta.

~~~powershell
$cpdRev = 'e847f046d350dbf4cbbf4939282b740b279f2276'
$cpdSrc = 'workspace/scratch/cpd-manual-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')
$cpdImage = 'cpd-manual:e847f046'
git clone --no-checkout https://gitlab.inria.fr/jfraire/contact-plan-designer.git $cpdSrc
if ($LASTEXITCODE -ne 0) { throw 'Falló el clon CPD' }
git -C $cpdSrc checkout --detach $cpdRev
if ($LASTEXITCODE -ne 0 -or (git -C $cpdSrc rev-parse HEAD) -ne $cpdRev) { throw 'No se obtuvo la revisión CPD requerida' }
docker build -t $cpdImage $cpdSrc
if ($LASTEXITCODE -ne 0) { throw 'Falló el build CPD' }
docker run --rm --entrypoint cpd $cpdImage --help
docker run --rm --entrypoint cpd $cpdImage validate --help
docker run --rm --entrypoint cpd $cpdImage run --help
~~~

### Leer y diseñar el YAML

Compará [Orbit-A de enseñanza](manual-dtn-v2-ejemplos/orbit-a-demo.yaml) y [CP1 STINT Marte–TGO](manual-dtn-v2-ejemplos/cp1-stint-mars-tgo.yaml). En el ejemplo, `epoch` etiqueta el instante cero con 2026-01-01T00:00:00Z, `duration-s` cubre 86.400 s y `step-s` muestrea cada 30 s antes del refinamiento.

| Sección YAML | Qué revisar en el ejemplo de enseñanza |
|---|---|
| `bodies` | Tierra y Marte tienen `parent: Sun`, radio en km, parámetro gravitacional, rotación y elementos heliocéntricos del ejemplo. |
| `nodes` de superficie | `type: lander`, `central-body`, latitud y longitud en grados y altitud en m. Perseverance se declara sobre Marte y DSN-Madrid sobre Tierra. |
| Relé | `type: orbiter`, cuerpo central y `elements` como semieje mayor, excentricidad e inclinación. TGO usa los elementos del ejemplo STINT. |
| Visibilidad y terminal | `constraints.min-elevation-deg`, `constraints.max-range-km` cuando aplica y `max-interfaces` limitan la geometría y el diseño. Revisá oclusión y las reservas de recepción en CPD. |
| Tasa y dirección | `data-rate-bps` informa la tasa del transmisor en este YAML. La ventana inversa tiene la tasa del otro extremo. Las tasas nominales de los nodos 21/120/210 son 15, 4 y 1 Mbit/s respectivamente. |

Las posiciones, las tasas de la demo y su calendario se conservan como supuestos de enseñanza. Una observación o efeméride con fuente documental tiene otro alcance. La variante SPICE de CP1 usa fuentes y cobertura de efemérides aparte. Los ensayos ampliados contrastan TGO y MRO, y distinguen geometría comprobada de disponibilidad RF y de terminal, que requiere evidencia adicional. [Procedencia física y controles](cp1-stint-informe-multiescenario.md) · [Diseño ampliado](cp1-tgo-mro-diseno-ampliado.md).

2. En la web, cargá el YAML en **Scenario (YAML) → Import** o generá uno con **Build**. Seleccioná **Geometric (T1)** y **Load & Compute**. Revisá direcciones y ventanas candidatas. En **Design**, seleccioná **FCP**, activá **Book reception**, dejá **Slice** desactivado y configurá **Min run** en cinco minutos para este ejemplo. Elegí **Apply design** y revisá conflictos por interfaz y por tiempo de luz. La reserva protege la cola de recepción durante la propagación. T2/aparente resuelve otra geometría y puede producir campos de recepción que el perfil de importación de este banco rechaza.
3. Usá **Export** para derivados como ION, HDTN, TVR, IPN-V, STK Access/AER u Osmium, según el despliegue. Los derivados tienen contratos y redondeos propios. Para producir el nativo admitido, ejecutá la CLI con el YAML conservado. Una edición manual posterior del cronograma web requiere su propia evidencia y no se transfiere al volver a calcular desde el YAML. [Ayuda oficial de CPD](https://contact-plan-designer.space/).

4. Generá un nativo propio en un directorio nuevo. Este bloque crea `$demo` para [el paso de importación](#importacion). Requiere `$cpdImage` definido en el paso 1.

~~~powershell
$demoRel = 'workspace/scratch/manual-cpd-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')
New-Item -ItemType Directory -Path "$demoRel/inputs","$demoRel/out","$demoRel/logs" | Out-Null
$demo = (Resolve-Path $demoRel).Path
Copy-Item docs/manual-dtn-v2-ejemplos/orbit-a-demo.yaml,docs/manual-dtn-v2-ejemplos/banco-cpd-demo.json,docs/manual-dtn-v2-ejemplos/import-orbit-a-demo.json "$demo/inputs"
docker image inspect $cpdImage --format '{{.Id}}' | Set-Content -Encoding ascii "$demo/logs/cpd-image.txt"
docker run --rm --entrypoint python $cpdImage -m pip freeze | Set-Content -Encoding utf8 "$demo/logs/cpd-pip-freeze.txt"
docker run --rm --entrypoint cpd --mount "type=bind,source=$demo,target=/demo,readonly" $cpdImage validate /demo/inputs/orbit-a-demo.yaml
if ($LASTEXITCODE -ne 0) { throw 'YAML inválido' }
docker run --rm --entrypoint cpd --mount "type=bind,source=$demo,target=/demo" $cpdImage run /demo/inputs/orbit-a-demo.yaml --design fcp --fidelity geometric --reserve-rx --refine --min-run 300 --format ion,hdtn --out /demo/native
if ($LASTEXITCODE -ne 0) { throw 'Falló el cálculo CPD' }
Get-FileHash "$demo/inputs/orbit-a-demo.yaml","$demo/native/plan.json" -Algorithm SHA256
$native = Get-Content "$demo/native/plan.json" -Raw | ConvertFrom-Json
$native | Select-Object scenario_name,epoch_s,access_mode,design_method
$native.contacts | Group-Object tx_node,rx_node | Select-Object Name,Count
$native.contacts[0] | ConvertTo-Json
~~~

`--refine` afina bordes, `--min-run 300` fija la duración mínima del diseño del ejemplo, y `--format ion,hdtn` pide derivados. Además de `native/plan.json`, esperá `native/ionFormatContactPlan.txt` y `native/hdtnContactPlan.json`. Con la revisión auditada, Orbit-A tiene 16 contactos y el nativo registrado tiene SHA-256 `85bc736dce8f00da7bf718c0f3b6e6a2dd6a93a188b346691ba24b9b690a712a`. Si difiere al reconstruir la imagen, preservá las dos huellas y compará entradas, dependencias, opciones y contactos.

### Interpretar un contacto nativo

Primer contacto de `native/plan.json` del ejemplo Orbit-A:

~~~json
{
  "tx_node": 21,
  "rx_node": 120,
  "start_s": 7066.740875244141,
  "end_s": 7940.012054443359,
  "rate_bps": 15000000,
  "range_km": 874.3144536229835,
  "start_cause": "elevation at Perseverance",
  "end_cause": "elevation at Perseverance",
  "owlt_s": null,
  "rx_start_s": null,
  "rx_end_s": null,
  "transit_only": false,
  "sep_deg": null,
  "shapiro_us": null
}
~~~

`tx_node` y `rx_node` son IDs CPD. `start_s` y `end_s` son segundos de transmisión respecto de la época de la raíz. La duración es `end_s - start_s`, `rate_bps` está en bits por segundo y `range_km` es el rango representado por la ventana. El importador lo convierte a retardo constante `range_km / 299792.458` s. En el nativo del perfil admitido los campos diagnósticos de recepción permanecen nulos. La capacidad nominal de una ventana es `(fin − inicio) × tasa / 8` B. Para un intervalo se usa la duración que solapa ese intervalo. La posibilidad de persistir y confirmar además depende de serialización, colas, retardo, siguientes ventanas y disponibilidad del retorno.

<a id="importacion"></a>

## IV. Importar el ContactPlan

1. Comprobá la forma `native-t1-fcp+rx@v1`. La raíz exige `scenario_name`, `epoch_s`, `access_mode: "true"` como cadena, `design_method: "fcp+rx"` y `contacts`. Cada ventana exige tasa entera JSON positiva, extremos conocidos y tiempos y distancias finitos. `transit_only` es `false`. `owlt_s`, `rx_start_s`, `rx_end_s`, `sep_deg` y `shapiro_us` quedan `null` en este perfil. El esquema estricto rechaza claves duplicadas y campos incompatibles. [Contrato del importador](cpd-importacion-contrato.md).
2. Revisá el mapeo **explícito e inyectivo**. En Orbit-A, 21 es Perseverance → `MARS`, 120 es TGO → `RELAY` y 210 es DSN-Madrid → `EARTH`. CP1 TGO también usa 120 en este ejemplo, MRO usa 220 en su brazo. Si sobran extremos, prepará un YAML para el subescenario de tres nodos y volvé a diseñar. Conservá el original, el criterio de selección y la nueva preimagen. El importador nunca convierte varios nodos físicos en un rol único.
3. Usá el [JSON completo de importación](manual-dtn-v2-ejemplos/import-orbit-a-demo.json). `plan_path` es relativo al archivo de solicitud. `plan_artifact_ref` y `yaml_ref` son referencias documentales. El importador lee y hashea el nativo. `yaml_sha256` y `audit_image_ref`, si se suministran, son declaraciones que debe cotejar el operador. Para fijarlas en el archivo copiado por el capítulo III, escribí UTF‑8 sin BOM con .NET. `Set-Content -Encoding utf8` en PowerShell 5.1 agrega BOM.

~~~powershell
$requestPath = Join-Path $demo 'inputs/import-orbit-a-demo.json'
$request = Get-Content $requestPath -Raw -Encoding UTF8 | ConvertFrom-Json
$request | Add-Member -NotePropertyName yaml_sha256 -NotePropertyValue ((Get-FileHash "$demo/inputs/orbit-a-demo.yaml" -Algorithm SHA256).Hash.ToLowerInvariant()) -Force
$request | Add-Member -NotePropertyName audit_image_ref -NotePropertyValue (docker image inspect $cpdImage --format '{{.Id}}') -Force
[IO.File]::WriteAllText($requestPath, ($request | ConvertTo-Json -Depth 12), [Text.UTF8Encoding]::new($false))
docker compose -p tfi-manual run --rm -T -v "${demo}:/demo" test python -m importers.cpd.cli --config /demo/inputs/import-orbit-a-demo.json --output /demo/inputs/contact-plan.json
if ($LASTEXITCODE -ne 0) { throw 'Falló la importación CPD' }
$plan = Get-Content "$demo/inputs/contact-plan.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$plan.contacts | Group-Object source,destination | Select-Object Name,Count
Get-FileHash "$demo/inputs/contact-plan.json"
docker compose -p tfi-manual run --rm -T -v "${demo}:/demo:ro" simulator inspect --config /demo/inputs/banco-cpd-demo.json
if ($LASTEXITCODE -ne 0) { throw 'El banco no puede resolver el plan importado' }
~~~

4. Esperá `ContactPlanDefinition` con `schema_version: 1`, `contact_id` deterministas, `source`, `destination`, `start_time_sim`, `end_time_sim`, `data_rate_bps`, `propagation_delay_s` y procedencia. El validador del banco comprueba el plan y el adaptador lleva los contactos al escenario. Guardá SHA-256 de bytes y huellas documental/operacional que informa `inspect`. Los nombres de plan y la procedencia pueden cambiar la huella documental mientras las ventanas operativas permanecen equivalentes.

<a id="configuracion"></a>

## V. Configurar un escenario nuevo

1. Elegí un archivo base completo. [Alessi mínimo](manual-dtn-v2-ejemplos/banco-alessi-minimo.json) contiene solo E1 y usa una copia del plan base. [Demo CPD](manual-dtn-v2-ejemplos/banco-cpd-demo.json) incluye las cuatro familias con cargas pequeñas. [ORBIT-A científico](manual-dtn-v2-ejemplos/banco-orbit-a-cientifico.json) conserva los parámetros integrales y requiere el plan congelado de la campaña. Los tres esperan `contact-plan.json` al lado del banco.
2. Mantené `schema_version: 2`. Elegí `scenario.id` estable para el diseño comparado y nuevo cuando sea una identidad experimental nueva. `description` y `notes` describen propósito y supuestos. `contact_plan_file` se resuelve desde la ubicación del banco. Definí horizonte en segundos y semilla explícita. El diseño del plan se decide aparte de la selección experimental.
3. Conservá la identidad del workload y sus parámetros en brazos emparejados. `workload_id`, `event_type` y `flow` describen la carga. `individual_syncunit_bytes` es el tamaño serializado objetivo de la unidad Individual, no el tamaño bruto del payload. La calibración añade relleno y puede rechazar tamaños menores que la envoltura. E1/E3 usan un conteo e intervalo. E2 deriva conteo y tasa a partir de capacidad, fracción, tamaño y duración de generación.
4. Ajustá temporizadores y secuencias con base en oportunidades de ida/retorno y el horizonte. El emisor puede reintentar al vencer el ACK. El receptor puede pedir recuperación de huecos. E3 utiliza pérdida silenciosa una vez en el primer intento Relé → Tierra para la secuencia interna solicitada. El índice de secuencia parte de cero. Los extremos de la secuencia se excluyen en E3.
5. `StopPolicy` y niveles de traza son conceptos del runtime. El JSON del banco selecciona protocolos con reglas de parada, recuperación, fallo y trazado resueltas por el código. La resolución declara `PROFILE_HORIZON_SETTLED` y `SCIENTIFIC`. Los campos `stop_policy`, `failure_plan` o `trace_level` quedan fuera del esquema de configuración del banco. El arnés científico histórico exportó trazas gzip con instrumentación externa al lanzador general. En E2 la parada segura comprueba condiciones sobre trabajo futuro y horizonte, y su estado terminal no garantiza entrega o convergencia. [Parada segura E2](banco-v2-parada-segura-e2.md) · [Contrato E3](banco-e3-contrato.md).

Para seleccionar familias derivadas sin editar originales, copiá un banco de la demo y preservá la ruta al plan. Ejemplo con las entradas del capítulo III en `$demo`:

~~~powershell
$bank = Get-Content "$demo/inputs/banco-cpd-demo.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$bank.experiments = [pscustomobject]@{ e1 = $bank.experiments.e1 }
[IO.File]::WriteAllText((Join-Path $demo 'inputs/banco-e1.json'), ($bank | ConvertTo-Json -Depth 20), [Text.UTF8Encoding]::new($false))
~~~

La referencia de campos y defaults está en el [Anexo B](#anexo-b). Para otro plan, recalibrá horizonte, intervalo de capacidad, fracciones y temporizadores. Verificá que la secuencia de pérdida sea generada y que el enlace objetivo pueda intentar transportarla. Copiar la fracción de E2 entre planes mantiene presión relativa, no conteo absoluto.

<a id="ejecucion"></a>

## VI. Inspeccionar y ejecutar

1. Usá `inspect --config`. Informa escenario y plan, huellas, familias y tratamientos, carga y conteos, capacidad de referencia E2, temporizadores y fallos resueltos. También expone datos de configuración. Las identidades definitivas se cotejan en índice y manifiestos. Si la resolución rechaza el escenario, corregí la copia de entrada antes de correr.
2. Usá `run --config ... --output ...` con un padre existente y un hijo nuevo. En las recetas se montan entradas de solo lectura y el padre propio de salida con escritura. Guardá stdout/stderr en el host. Cuidá `$LASTEXITCODE` tras cada invocación nativa. Para seguimiento en otra terminal usá `docker ps` y `docker logs -f` con el nombre que le diste al contenedor. El log redirigido del host también puede seguirse con `Get-Content -Wait -Tail 30`.
3. Sin opción de salida, la CLI permite ejecutar y presentar el resultado sin publicar el conjunto indexado. `--output-dir` se reconoce como alternativa histórica y se rechaza para V2. Para un ensayo reproducible preferí `--output`. La interfaz actual selecciona **familias** mediante bloques presentes en el JSON. E1 agrega Individual. E2 con una sola fracción sigue generando dos brazos. E3 mantiene A/B/C/D. Sensibilidad genera dos brazos por secuencia. El banco no ofrece un selector CLI arbitrario por etiqueta y quitar un brazo a posteriori no genera una publicación equivalente. Los pilotos unitarios de ORBIT-A utilizaron procedimientos archivados, no flags generales.
4. Observá la salida y luego verificá. Si el run se interrumpe, preservá checkpoints y archivos privados. Para repetir, creá otro destino. Un checkpoint es una observación inmutable, no un punto de reanudación de la simulación.

| Familia | Qué ejecutar y revisar | Lectura |
|---|---|---|
| E1 | Misma carga, Individual y tamaños de lote declarados. Ejemplo mínimo, 6 eventos con lotes 2 y 3. | Unidades generadas, tráfico por enlace y total, P, C, frescura de persistidos, convergencia. Las ventanas pueden cambiar el agrupamiento efectivo. |
| E2 | Una pareja Individual/Fixed Batch por fracción. En demo 4 y 19 eventos por brazo con 4096 B y 60 s de generación. | Capacidad nominal Marte → Relé y `N=floor(f × C_ref / tamaño)`, tasa `N/duración`. Capacidad positiva y N ≥ 1. Backlog puede coexistir con P/G = 100 %. |
| E3 | A/C no configuran pérdida, B/D pierden la misma secuencia en el primer intento. A/B emisor, C/D receptor. | Compará activación real, disparador y momento, persistencia recuperada y conocimiento en Marte. `ACK_TIMEOUT` prueba expiración, no un reenvío completado. |
| Sensibilidad E3 | Dos políticas con pérdida por cada secuencia. Los controles A/C pertenecen al E3 principal. | Orden temporal por secuencia, deltas receptor − emisor, estado final y bytes por episodio. |

Los ejemplos de cientos de miles y millones de eventos crean resultados, trazas, fragmentos y fases de composición que usan disco y RAM. Antes de una corrida grande, revisá disponibilidad dentro de Docker y en el host, límite de memoria, swap, espacio de trabajo y reserva para coexistencia de spool y resultado. En el cierre integral se usó 1 vCPU, 13 GiB de memoria del contenedor, swap efectivo cero y reservas de guarda de 24 GiB para Alessi y 80 GiB para ORBIT-A, más 12 GiB libres. Son condiciones históricas, no garantías universales. [Publicación grande](v2-informe-publicacion-cientifica.md) · [Rendimiento](v2-informe-rendimiento.md) · [Intentos terminales](v2-informe-intentos-terminales.md) · [Cierre integral](alessi-orbit-a-informe-integral.md).
<a id="artefactos"></a>

## VII. Qué queda publicado

| Archivo o directorio | Productor, momento y uso | Comprobación y carácter |
|---|---|---|
| `e1.json`, `e2.json`, `e3.json`, `e3_sensitivity.json` | Publicador de la familia al finalizar o materializar la evidencia terminal, según el resultado. Incluye configuración, huellas del plan, `campaign_manifest` y `run_results`. | Tamaño y SHA-256 en el índice. Consultá `publication_status` antes de usarlo. El JSON grande de E2 puede tener varios GB. |
| `campaign_manifest` | Manifiesto embebido por familia. `runs[].manifest` fija especificación, identidades, terminal, carga, políticas y métricas por corrida. | Cruzá posición, etiqueta, configuración, dataset y ejecución con el índice. El run general no produce un `manifest.json` separado por tratamiento. |
| `bank-index-0000.json` | Primer checkpoint. Registra intención y procedencia antes de ejecutar familias. | Inmutable, normalmente `unclosed`. |
| `bank-index-0001.json` y siguientes | Checkpoints de avances del publicador. | Inmutables. El mayor consecutivo es el último avance cuando todavía falta el final. |
| `bank-index.json` | Índice final del conjunto. Incluye `snapshot`, configuración y su fuente, huellas/archivo del plan, procedencia, estados y artefactos. | El verificador determina integridad y si la publicación está completa. El archivo por sí solo no acredita éxito científico. |
| Fragmentos, temporales y spool | El escritor indexado de E2 puede materializar tratamientos en trabajo privado, componer luego el resultado único y publicar de forma atómica. | Privados o provisionales. Consultá log e índice. Preservalos ante fallo, pero evitá promoverlos o usarlos como si fueran el resultado final. |
| `traces/*.jsonl.gz` y `traces.ndjson` | Arnés integral, una traza SCIENTIFIC por tratamiento y un registro de conteos, bytes, huellas y tiempos. Los nombres concretos del integral son, por ejemplo, `e3-01.jsonl.gz`. | Flujo comprimido y secuencia por registro. Distinguir SHA-256 gzip de SHA-256 canónico descomprimido. La CLI general no exporta ese directorio automáticamente. |
| `science-*.json` | `verify_science.py` del arnés integral. Proyección pequeña con el manifiesto, auditoría de los cuerpos y de las trazas por tratamiento. | Compará con el encabezado y hashes. Es una auditoría derivada y no reemplaza los JSON o trazas fuente. |
| `bank-index-verification.json`, `bank-index-NNNN-verification.json`, `index-closure.json` | Cierre histórico. Guarda verificaciones y secuencia de checkpoints con SHA-256 y asociación de posiciones. | Lector documental más cotejo de transiciones del arnés. `cli verify` por sí solo escribe a stdout. |
| `source-sha256.json`, `inputs-sha256.json`, `software_provenance.json`, `image.id`, `preflight.json` | Composición de código, entradas y procedencia congeladas. Preflight compara antes de iniciar. | Cotejá hashes con bytes reales y registra alcance de los campos. Un tag o un HEAD sin conocer el árbol efectivo es insuficiente. |
| `treatments.ndjson`, `resources.ndjson`, `run-terminal.json`, `docker-state.json`, logs | Supervisión externa de tratamiento, CPU, memoria, almacenamiento, guarda y terminal del contenedor. | Distinguir salida del proceso, OOM, detención preventiva y terminal por corrida. |
| `rc1-*.json`, `sealed-v2-differential.json`, `rc1-gate.json`, `pilot-differential.json` | Verificadores científicos históricos comparan contra RC1 y cuerpos V2 en Alessi, o contra pilotos E2 en ORBIT-A. | Diagnóstico de equivalencia sobre alcances registrados. Conservar tanto PASS como contexto y diffs. |

Cinco niveles ayudan a interpretar el cierre:

1. El motor puede terminar una corrida con `engine_status=COMPLETED`.
2. El publicador puede materializar los resultados y cerrar el conjunto.
3. El verificador documental puede comprobar tamaños, huellas y estructura.
4. Un contraste científico puede comprobar igualdad de especificaciones o métricas, identidad de dataset y otras propiedades declaradas.
5. `converged` indica el estado de la aplicación según su criterio. Puede ser falso aun cuando 1–3 sean verdaderos. Registrá también `P`, `C`, `B` y la cobertura de frescura.

<a id="verificacion"></a>

## VIII. Verificar una publicación

`python -m cli verify <directorio-o-índice>` recibe **un argumento posicional**. `-h` y `--help` muestran la ayuda. Selecciona `bank-index.json` si existe dentro del directorio, o el checkpoint numerado más alto si no existe. Cuando se indica un índice concreto, comprueba ese archivo. Trabajá con una publicación sin escritores activos y montala como solo lectura.

~~~powershell
$hist = (Resolve-Path 'workspace/runs/cp1-stint-mars-tgo-20261121/run-01').Path
docker compose -p tfi-manual run --rm -T -v "${hist}:/hist:ro" simulator verify /hist
$LASTEXITCODE
docker compose -p tfi-manual run --rm -T -v "${hist}:/hist:ro" simulator verify /hist/bank-index.json
$LASTEXITCODE
docker compose -p tfi-manual run --rm -T -v "${hist}:/hist:ro" simulator verify /hist/bank-index-0000.json
$LASTEXITCODE
~~~

Esperá `0` con `document_integrity: valid` y `set_publication: complete` en los dos primeros. El inicial es `unclosed` y devuelve `1`. El código `1` también cubre conjuntos incompletos o inválidos. `2` corresponde a uso inválido. Leé `diagnostics`, los archivos y sus estados, ejecución por familia y extras/temporales si aparecen. Diferenciá un checkpoint válido de un índice final válido y completo. Cuando un archivo falta o no coincide en tamaño o hash, preservá la anomalía y recuperá una copia acreditada. `scientific_semantics: not_checked` delimita la verificación documental, que no recalcula simulación, dinámica ni métricas.

Para cotejar manualmente los bytes de un artefacto contra el índice:

~~~powershell
$idx = Get-Content "$hist/bank-index.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$idx.entries | Select-Object experiment_id,campaign_status,publication_status
$idx.entries | ForEach-Object { $item = $_.artifact; if ($null -ne $item) { $path = Join-Path $hist $item.relative_path; [pscustomobject]@{ File = $item.relative_path; SizeOK = ((Get-Item $path).Length -eq $item.size_bytes); HashOK = ((Get-FileHash $path -Algorithm SHA256).Hash -eq $item.sha256) } } }
~~~

Un hash completo recorre el archivo desde disco. Para leer métricas rápidamente de una publicación integral, consultá su proyección auditada o el encabezado. Ejemplo reutilizando **el lector existente del explorador** sin ejecutar Streamlit, que detiene la lectura antes de `run_results` y tiene límite de 16 MiB. El resultado contiene solo el manifiesto pequeño y se puede convertir en PowerShell. Con `$hist` definido como arriba, funciona igualmente para el resultado E1 de una publicación propia cambiando el bind a su carpeta.

~~~powershell
$ui = (Resolve-Path explorer).Path
$headerText = docker compose -p tfi-manual run --rm -T -v "${hist}:/hist:ro" -v "${ui}:/ui:ro" test python -c "import sys,json; sys.path.insert(0,'/ui'); from pathlib import Path; from evidence import read_header; print(json.dumps(read_header(Path('/hist/e1.json'))[0]['campaign_manifest'],default=str))"
if ($LASTEXITCODE -ne 0) { throw 'Falló la lectura del manifiesto' }
$manifest = ($headerText -join [Environment]::NewLine) | ConvertFrom-Json
$manifest.runs | Select-Object index,label,configuration_hash,dataset_identity,dataset_fingerprint,execution_identity
$manifest.runs | ForEach-Object { $m = $_.manifest.metrics; [pscustomobject]@{ Brazo = $_.label; G = $m.generated; P = $m.earth_persisted_unique; C = $m.confirmed; Bytes = $m.traffic.total_transport_application_bytes; SyncUnits = $m.sync_units_created; Converge = $m.converged } }
~~~

Para resultados pequeños también sirve `Get-Content -Raw | ConvertFrom-Json` sobre `e1.json`. No apliques ese patrón a los cuerpos grandes. El lector acotado extrae el manifiesto, y `verify` coteja la totalidad de los bytes registrados. Para la procedencia compará `configuration_source` y `contact_plan` del índice con las entradas efectivas y `software_provenance` con el contexto ejecutado.

<a id="mismo-plan"></a>

## IX. Comparar resultados del mismo ContactPlan

1. **Individual frente a Batch.** Elegí una familia E1 y cotejá `dataset_identity`, `dataset_fingerprint` y los campos de generación. Alineá por estrategia/lote. Usá `sync_units_created` y `traffic.total_transport_application_bytes`. Calculá ahorro contra Individual con `100 × (B_ind − B_lote) / B_ind` cuando `B_ind > 0`. Contrastá P, C, p50/p95, cobertura y convergencia. Frescura cuenta solo persistidos. En Alessi integral, Batch 25 crea 400 SyncUnits y transmite 80.549.608 B. ORBIT-A integral genera 810 SyncUnits para el lote 25 aun con el mismo conteo. El momento de apertura puede cambiar cómo se llenan los lotes.
2. **Cargas E2.** Dentro del mismo plan, compará fracciones en un mismo brazo y luego compará brazos dentro de cada fracción. `G=generated`, `P=earth_persisted_unique`, `C=confirmed`, `M=G−P` (sin persistir), `U=P−C` (persistidos sin confirmar) y `B=G−C=M+U` (pendientes en Marte). Para G positivo, `P/G` y `C/G` son proporciones. Multiplicá por 100 para porcentajes y expresá la resta de porcentajes en puntos porcentuales. A 75 % Individual, Alessi integral tiene `G=123596` y `P/G=C/G=100 %`. ORBIT-A tiene `G=744986` y alrededor de 88,28 % confirmado. El ejemplo de cruce usa misma presión relativa y volúmenes distintos. [Comparabilidad E2](banco-e2-comparabilidad.md) · [Cierre integral](alessi-orbit-a-informe-integral.md).
3. **Política E3.** Alineá B y D por mismo plan, dataset, secuencia e intento objetivo. Verificá activación de pérdida mediante episodio y traza disponible. Presentá disparador, instante absoluto, delta, reparación terrestre y confirmación por separado. Compará también contra sus controles A/C cuando corresponda. ORBIT-A B venció el temporizador sin reparar el evento objetivo. D lo persistió sin confirmación. Los 3.877 reintentos generales de ORBIT-A B no corresponden al evento objetivo, que registra cero envíos de recuperación. [Contrato E3](banco-e3-contrato.md).
4. **Repetición exacta.** Ejecutá dos veces la misma imagen con las mismas entradas y rutas internas, en destinos diferentes. Cotejá por tratamiento orden/etiqueta, configuración, dataset, ejecución, terminal y métricas. Si ambas publicaciones usan el mismo escritor y procedencia, puede haber igualdad byte a byte. Una ruta documental o una revisión registrada diferente puede producir hashes documentales distintos. Verificá el motivo campo a campo antes de atribuirlo al modelo. La huella del flujo de traza es independiente del envoltorio gzip. [Receta de repetición](#r7).

<a id="distintos-planes"></a>

## X. Comparar ContactPlans diferentes

1. Cargá los dos planes y verificá sus unidades, horizonte, sentidos, tasas, retardo y procedencia. Compará `contact_plan_fingerprint` primero y `contact_plan_definition_fingerprint` aparte. El SHA del JSON es el hash de bytes.
2. Registrá ventanas por sentido, oferta nominal en el intervalo homologado, retardo representado, y cuándo están disponibles los saltos sucesivos. Las variantes que cambian tasa y calendario comparan el tratamiento compuesto por el plan, con atribución causal limitada.
3. Fijá controles comparables. Para E1 elegí misma cantidad, intervalo, inicio y tamaños de unidad/lote. Para E3 fijá secuencia interna, política por brazo y regla de retorno. Conservá los cambios de host y software fuera de la comparación siempre que sea posible.
4. **Igual fracción.** Con E2, `G=N` se deriva por plan. Alessi usa 675.000.000 B en `[0,81900)` y ORBIT-A unos 4.068.620.109,558 B en su intervalo científico. A `f=0.75` la demanda difiere como muestra el capítulo IX. Documentá `C_ref`, duración, N, P/G y C/G para cada brazo.
5. **Igual volumen.** Para E1/E3 ajustá `event_count` al mismo valor y fijá inicio/intervalo. Para E2, elegí un N objetivo, tamaño Individual `S` y duración común. Para cada plan con capacidad `C_ref`, una fracción en `[N×S/C_ref, (N+1)×S/C_ref)` deriva ese N según el modelo ideal. Usá un valor interior, por ejemplo `(N+0.5)×S/C_ref`, y confirmá el entero efectivo en `inspect`. Registrá las fracciones diferentes. En E2 misma duración y mismo N dan igual tasa `N/duración`. [Contraste a igual volumen TGO–MRO](cp1-tgo-mro-diseno-ampliado.md) · [Resultados ampliados](cp1-tgo-mro-resultados-ampliados.md).
6. **Igual calendario.** Además de tasa y conteo, igualá inicio, regla de generación y, donde aplique, duración. Verificá calendario efectivo y parada. Una identidad distinta de escenario puede cambiar los UUID y la huella de dataset aunque se haya controlado el patrón temporal. Informá esa distinción.
7. **Ejecutá y verificá** ambos en destinos independientes. Si ya existen, usá resultados verificados. Extraé encabezados/manifiestos, alineá por la variable experimental acordada y registrá diferencias de `Δ = candidato − referencia` con unidades. Mirá distribución de tráfico, P/C, M/U y ventana de retorno cuando difiera la confirmación. Las ventanas permiten explicar oportunidades compatibles con la secuencia de hechos. Atribuir una transmisión a una ventana exige registrar el vínculo. Cualquier criterio de optimización debe explicitar el objetivo y las restricciones.
8. **Planes equivalentes.** En CP1-STINT-MARS-TGO y Orbit-A histórico los arrays nativos de contactos coincidieron y la huella operacional publicada es `9006983c8e2e79962d0af4e3a603e7b7d1076c8a177b450e8737e8d8aecc8b9a`. Los nombres y documentos eran distintos. Cambiar lote, carga o timeout con el mismo plan genera una campaña distinta, con las mismas ventanas operativas. [Verificación multiescenario](cp1-stint-informe-multiescenario.md).

<a id="rc1"></a>

## XI. Regresión científica de Alessi V2 contra RC1

1. Usá la referencia `v1.0.0-rc1` y source revision `86597493672d2ebd445993999e1940b5471222b2`. `tools/rc1_regression/rc1_catalog.py` vincula E1/E2/E3 con `evidence/official/` y sus manifiestos en `evidence/manifests/`. Sensibilidad tiene manifiesto propio `05409804-725d-5f2d-9994-bac39ea41974.json`. La etiqueta Git identifica el origen. El inventario documenta las huellas de las referencias. [Cotejadores](../tools/rc1_regression/README.md).
2. Inspeccioná las entradas congeladas de Alessi y su plan relativo. El cierre histórico ejecutó 4 E1, 12 E2, 4 E3 y 6 de sensibilidad. Usá la [receta 1](#r1) para una publicación independiente. El cierre integral también comprobó los bytes de ejecución y el inventario de fuentes antes de correr. Para repetición exacta usá el árbol congelado y las condiciones del arnés, no solo el JSON.
3. Verificá primero el índice. Para inventariar RC1 o comparar una publicación E1 nueva, montá el repositorio de solo lectura como referencia y escribí el informe fuera de esa referencia. Este ejemplo usa E1 del cierre archivado. Una entrada E1 de la prueba de humo debe quedar fuera de la cohorte RC1 porque usa seis eventos.

~~~powershell
$repo = (Resolve-Path '.').Path
$integral = (Resolve-Path 'workspace/runs/alessi-orbit-a-integral-20261122').Path
$checksRel = 'workspace/scratch/manual-rc1-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')
New-Item -ItemType Directory -Path $checksRel | Out-Null
$checks = (Resolve-Path $checksRel).Path
docker compose -p tfi-manual run --rm -T test python -m rc1_regression.compare_to_rc1 --help
docker compose -p tfi-manual run --rm -T -v "${repo}:/reference:ro" -v "${checks}:/checks" test python -m rc1_regression.inventory_rc1 --repo /reference --output /checks/rc1-inventory.json
$LASTEXITCODE
docker compose -p tfi-manual run --rm -T -v "${repo}:/reference:ro" -v "${integral}:/integral:ro" -v "${checks}:/checks" test python -m rc1_regression.compare_to_rc1 --repo /reference --candidate /integral/alessi/publicacion/e1.json --output /checks/e1-rc1.json
$LASTEXITCODE
~~~

4. El cotejador admite `--candidate`, `--output` y `--repo` y devuelve `0 PASS`, `1 FAIL` o `2 INCONCLUSIVE`. Inspeccioná los campos de especificación, métricas, identidad o procedencia que difieren, incluyendo divergencias documentales explícitamente tratadas por el contrato. Para E2 integral no conviene que un lector general materialice el archivo monolítico. El cierre llamó el comparador sobre una proyección de lectura secuencial y cotejó la huella reconstruida a partir de los eventos. E3 compara también políticas, activación y episodios. Sensibilidad usa su manifiesto RC1, con seis tratamientos por secuencia y política.
5. Consultá los informes archivados y su compuerta.

~~~powershell
$gate = Get-Content "$integral/alessi/rc1-gate.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$gate | Select-Object status,source_inventory_sha256
$gate.families | Format-Table family,status,treatments,comparison,event_verification
Get-ChildItem "$integral/alessi" -Filter 'rc1-*.json'
~~~

### Auditoría del 22/11/2026

El flujo histórico está en [run.ps1](../workspace/runs/alessi-orbit-a-integral-20261122/run.ps1), [after-alessi.ps1](../workspace/runs/alessi-orbit-a-integral-20261122/after-alessi.ps1), [verify.ps1](../workspace/runs/alessi-orbit-a-integral-20261122/verify.ps1), [campaign.py](../workspace/runs/alessi-orbit-a-integral-20261122/campaign.py) y [verify_science.py](../workspace/runs/alessi-orbit-a-integral-20261122/verify_science.py). Las invocaciones del lanzador fueron `run.ps1 -Name alessi` y `after-alessi.ps1`. Este último espera término con éxito y `index-closure.json`, llama `verify.ps1 -Name alessi`, inicia `run.ps1 -Name orbit-a` y finalmente llama `verify.ps1 -Name orbit-a`. Ambas pasan por el ejecutable PowerShell anfitrión. Son scripts históricos PowerShell 7 (`ConvertFrom-Json -AsHashtable` y `utf8NoBOM`), con rutas relativas al arnés y nombres fijos. El procedimiento reproduce la secuencia de llamadas, y deja los directorios archivados como lectura.

`run.ps1` comprueba HEAD, imagen, inventario, RAM, espacio, Docker sin otros contenedores y directorio nuevo. Invoca Python en Docker con `campaign.py preflight`, `campaign.py run` y `campaign.py index`, nombre de escenario al final, entradas congeladas y runtime de solo lectura y escritura por escenario en `/out`. `verify.ps1` monta también `/reference/evidence`, `/alessi-reference` desde `workspace/scratch/alessi-worktree-simplificacion-v2-20261120`, y `/previous-runs`. Remite a `verify_science.py` para verificar trazas, reconstruir huellas de dataset, cotejar los cuerpos y formar la compuerta. El lanzador escribe en directorios fijos y presupone referencias y pilotos presentes; para reaplicarlo hace falta una estructura aislada con entradas acreditadas y salida limpia. La receta general guarda su salida en otro directorio y tiene un alcance distinto.

La secuencia siguiente expresa la invocación del lanzador inicial y las tres llamadas registradas en el cuerpo de `after-alessi.ps1`, desde el directorio de un arnés preparado. Es una referencia histórica para lectura. Las últimas tres ya son parte de `after-alessi.ps1`.

~~~text
pwsh -NoProfile -File ./run.ps1 -Name alessi
pwsh -NoProfile -File ./verify.ps1 -Name alessi
pwsh -NoProfile -File ./run.ps1 -Name orbit-a
pwsh -NoProfile -File ./verify.ps1 -Name orbit-a
~~~

Los registros diferenciaron 26 tratamientos Alessi y 20 ORBIT-A. Alessi obtuvo PASS en las cuatro familias contra RC1 y coincidió con cuerpos V2 archivados. ORBIT-A contrastó sus doce tratamientos E2 contra pilotos verificados. Si aparece FAIL, identificá el primer tratamiento, cotejá entradas, imagen, procedencia y alcance del comparador. Preservá el diff y usá una publicación nueva para confirmar un diagnóstico. [Cierre científico integral](alessi-orbit-a-informe-integral.md).

<a id="explorador"></a>

## XII. Operar el explorador local Streamlit

1. Verificá la estructura integral y arrancá. La carpeta por defecto es `workspace/runs/alessi-orbit-a-integral-20261122`. El bind se realiza en `/evidence` con solo lectura. El servicio escucha localmente.

~~~powershell
docker compose -f docker-compose.explorer.yml up --build --wait explorer
docker compose -f docker-compose.explorer.yml ps
docker compose -f docker-compose.explorer.yml logs --tail 30 explorer
docker compose -f docker-compose.explorer.yml exec -T explorer python -m unittest -q test_explorer
~~~

2. Abrí [localhost:8501](http://localhost:8501). En **Resumen** elegí Alessi u ORBIT-A y comprobá identificador, tratamientos, verificación archivada y cotejo local. En **ContactPlans** seleccioná ventana, acercá el eje, filtrá sentidos, alterná superposición y ampliá la tabla detallada.
3. En **E1** elegí métrica y ahorro contra Individual. En **E2** elegí estrategias, fracciones, tasas de persistencia/confirmación, composición G y desglose B. En **E3** elegí tratamiento y mostrás ventanas planificadas o acercamiento. La detección inferida, reconstrucción de generación y registros directos están identificados. Horizonte configurado y fin de ejecución están separados.
4. En **Trazabilidad del ACK** elegí recepción cuando esté disponible. Alessi B distingue la ingesta persistida y la duplicada por identidad nativa reconstruida. Los bytes por enlace son del episodio. Los registros históricos disponibles no vinculan cada ACK con ventanas ni `transmission_id`. Los reintentos del evento se distinguen de los de toda la corrida. En **Sensibilidad** elegí secuencias y compará segundos absolutos, deltas y bytes. ORBIT-A informa la ausencia de esta familia. **Comparar** alinea tratamiento, fracción y estrategia.
5. Descargá **CSV con procedencia** de la selección. Exportá **PNG** con la cámara de Plotly y guardá su **ficha JSON** desde **Procedencia y huellas**. En caso de ausencia de datos, leé la ruta que presenta la vista. La caché puede actualizarse con **Volver a leer evidencia**. [Trazabilidad y arranque](../explorer/README.md).

![E3 del cierre con los reintentos de ORBIT-A B](../explorer/screenshots/cierre/03b-orbit-a-b-reintentos.png)

### Cambiar o incorporar evidencia

~~~powershell
$env:DTN_EVIDENCE_DIR = (Resolve-Path 'workspace/runs/alessi-orbit-a-integral-20261122').Path
docker compose -f docker-compose.explorer.yml up --build --wait explorer
docker compose -f docker-compose.explorer.yml down
Remove-Item Env:DTN_EVIDENCE_DIR
~~~

Asigná a la variable el directorio real cuando se haya movido el archivo integral. Para registrar una publicación adicional, el catálogo `explorer/catalog.json` define nombre, directorio relativo, archivo de compuerta y alcance. La incorporación es una actualización explícita de ese catálogo y requiere reconstruir la imagen. La carpeta de evidencia contiene `inputs/` bajo la raíz y un subdirectorio por campaña con `publicacion/bank-index.json`, `index-closure.json`, `bank-index-verification.json`, proyecciones `science-*.json`, trazas correspondientes y una compuerta científica acreditada. El índice usa referencias congeladas bajo `/frozen/inputs` que el explorador resuelve bajo la raíz montada. La carga cruza tamaños, encabezados, manifiestos e identidades y valida huellas de los planes y trazas que inspecciona. Las huellas completas de las publicaciones se informan desde el cierre archivado.

**Límite del flujo nuevo.** `run --output` y `verify` alcanzan para publicar, verificar y extraer métricas sin Streamlit. El archivo resultado de cualquier corrida nueva no se incorpora de manera directa al explorador. La CLI general no construye el sobre de auditoría integral ni produce una compuerta científica para escenarios arbitrarios. Antes de registrar un plan nuevo se necesita un cierre compatible y legítimo. Los scripts del integral son específicos de Alessi y ORBIT-A. Para un escenario nuevo sin ese cierre, compará vía [manifiestos](#verificacion) y conservá las fuentes para una futura incorporación. Cambiar el catálogo o fabricar archivos `PASS` no verifica una campaña.

<a id="recetas"></a>

## XIII. Recetas operativas

| Receta | Costo | Punto de partida |
|---|---|---|
| [1. Alessi completo](#r1) | Alto | Entradas congeladas o configuración base |
| [2. ORBIT-A completo](#r2) | Muy alto | Plan y configuración científicos congelados |
| [3. CPD → E1](#r3) | Bajo | YAML de enseñanza y CLI CPD |
| [4. Mismo plan → E2 y E3](#r4) | Bajo con la demo | Plan importado o nativo histórico |
| [5. Alessi frente a ORBIT-A](#r5) | Lectura | Dos publicaciones integrales archivadas |
| [6. Plan nuevo frente a Alessi](#r6) | Bajo con E1 de enseñanza | Dos planes válidos y carga emparejada |
| [7. Repetición](#r7) | Bajo con E1 mínimo | Dos destinos y entradas idénticas |
| [8. Explorador](#r8) | Lectura | Publicación integral acreditada |
| [9. Publicación parcial](#r9) | Lectura | Checkpoint de CP1 preservado |
| [10. Cambiar un parámetro](#r10) | Bajo con E1 mínimo | Copia de banco y contraste controlado |

Todas las recetas comienzan desde la raíz. Para una terminal nueva, repetí la comprobación de raíz del [capítulo II](#entorno). Cuando la receta ejecuta el banco, prepará la imagen del capítulo II si aún no está disponible. Los nombres con fecha crean destinos independientes. Antes de una receta costosa, leé [dimensionamiento](#ejecucion) y preservá las salidas en un volumen anfitrión con espacio suficiente.

<a id="r1"></a>

### Receta 1. Alessi completo y verificación documental

1. Usá las entradas congeladas si están disponibles. Si falta el integral, el ejemplo usa la configuración base del repositorio con su propia estructura. Un ensayo con esas entradas y el build actual produce una publicación nueva. La comparación exacta histórica exige además las condiciones de [RC1](#rc1).

~~~powershell
$alessiRel = 'workspace/runs/manual-alessi-completo-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')
New-Item -ItemType Directory -Path "$alessiRel/in","$alessiRel/out","$alessiRel/logs" | Out-Null
$work = (Resolve-Path $alessiRel).Path
$archive = 'workspace/runs/alessi-orbit-a-integral-20261122/inputs/alessi/configs'
if (Test-Path "$archive/experiments/alessi-bank-v2.json") { Copy-Item $archive "$work/in/configs" -Recurse } else { Copy-Item configs "$work/in/configs" -Recurse }
$inputMount = Join-Path $work 'in'
$outputMount = Join-Path $work 'out'
docker compose -p tfi-manual run --rm -T -v "${inputMount}:/demo:ro" simulator inspect --config /demo/configs/experiments/alessi-bank-v2.json
if ($LASTEXITCODE -ne 0) { throw 'Alessi no resuelto' }
docker compose -p tfi-manual run -T --name tfi-manual-alessi -v "${inputMount}:/demo:ro" -v "${outputMount}:/out" simulator run --config /demo/configs/experiments/alessi-bank-v2.json --output /out/publicacion 2>&1 | Tee-Object "$work/logs/run.log"
if ($LASTEXITCODE -ne 0) { throw 'Preservar logs y checkpoints de Alessi' }
docker inspect tfi-manual-alessi --format '{{json .State}}'
docker compose -p tfi-manual run --rm -T -v "${outputMount}:/out:ro" simulator verify /out/publicacion | Tee-Object "$work/logs/verify.json"
if ($LASTEXITCODE -ne 0) { throw 'Alessi documentalmente incompleto' }
~~~

2. Esperá 26 posiciones en cuatro familias y los cinco checkpoints del conjunto normal más índice final. En otra terminal podés seguir `docker logs -f tfi-manual-alessi`. Guardá `docker inspect` y logs antes de retirar ese contenedor con `docker rm tfi-manual-alessi`. Si el nombre ya está ocupado, elegí otro nuevo y usalo en los tres comandos. La evidencia final queda bajo `$work/out/publicacion`. Seguí [RC1](#rc1) para la equivalencia científica. Caso de archivo ausente, podés leer el [cierre histórico](alessi-orbit-a-informe-integral.md) para restaurar el paquete de entradas correcto.

<a id="r2"></a>

### Receta 2. ORBIT-A científico completo y verificación

1. Prepará entradas desde el archivo integral. El banco completo son 20 tratamientos. El histórico causó picos de aproximadamente 11,89 GiB de memoria de cgroup y 70,53 GiB de archivos, con un E2 de 37.532.160.373 B. Usá la protección del arnés en un entorno acreditado si necesitás replicar sus guardas. Este ejemplo de la CLI general fija CPU, memoria y swap del servicio, y exige vigilar disco y plazo con los mecanismos disponibles en el host.
2. Inspeccioná antes de autorizar el run. El plan requerido es el científico congelado, con los mismos contactos operativos que el origen Orbit-A de la demostración. La configuración de enseñanza usa otras cargas y plazos.

~~~powershell
$workRel = 'workspace/runs/manual-orbit-a-cientifico-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')
New-Item -ItemType Directory -Path "$workRel/inputs","$workRel/out","$workRel/logs" | Out-Null
$work = (Resolve-Path $workRel).Path
Copy-Item docs/manual-dtn-v2-ejemplos/banco-orbit-a-cientifico.json "$work/inputs"
Copy-Item workspace/runs/alessi-orbit-a-integral-20261122/inputs/orbit-a/contact-plan.json "$work/inputs/contact-plan.json"
docker info --format '{{.MemTotal}}'
Get-PSDrive (Get-Item $work).PSDrive.Name
docker compose -p tfi-manual run --rm -T -v "${work}/inputs:/in:ro" simulator inspect --config /in/banco-orbit-a-cientifico.json
if ($LASTEXITCODE -ne 0) { throw 'ORBIT-A no resuelto' }
$image = (docker image inspect tfi-dtn-mars-earth-test --format '{{.Id}}').Trim()
docker run --name tfi-manual-orbit-a --cpus 1 --memory 13g --memory-swap 13g --mount "type=bind,source=$work/inputs,target=/in,readonly" --mount "type=bind,source=$work/out,target=/out" --entrypoint python $image -m cli run --config /in/banco-orbit-a-cientifico.json --output /out/publicacion 2>&1 | Tee-Object "$work/logs/run.log"
if ($LASTEXITCODE -ne 0) { throw 'Preservar logs y checkpoints de ORBIT-A' }
docker inspect tfi-manual-orbit-a --format '{{json .State}}'
docker compose -p tfi-manual run --rm -T -v "${work}/out:/out:ro" simulator verify /out/publicacion | Tee-Object "$work/logs/verify.json"
if ($LASTEXITCODE -ne 0) { throw 'ORBIT-A documentalmente incompleto' }
~~~

3. Para un seguimiento en otra terminal, usá `docker logs -f tfi-manual-orbit-a` y `docker stats tfi-manual-orbit-a`. Revisá el espacio real del host durante el ensamblaje final. Esperá un archivo por E1/E2/E3 y un índice completo. Contrastá E2 con los pilotos archivados por las especificaciones, estados y métricas adecuadas. El cotejo oficial contra pilotos está en `orbit-a/pilot-differential.json` del integral. [Matriz y pilotos](orbit-a-e2-informe-matriz.md).

<a id="r3"></a>

### Receta 3. CPD → ContactPlanDefinition → E1

1. En una terminal nueva seguí [obtener CPD](#cpd) para construir la imagen `cpd-manual:e847f046`, o usá esa imagen si fue conservada. Definí `$cpdImage = 'cpd-manual:e847f046'`. Ejecutá los pasos 4 de CPD y 3 de importación. Ambos declaran la ruta de entrada y salida. Al final tendrás `$demo/inputs/contact-plan.json` y un `inspect` exitoso.
2. Escribí la selección E1 y ejecutala. El JSON conserva el mismo plan y el mismo diseño del brazo E1 de la demo.

~~~powershell
$bank = Get-Content "$demo/inputs/banco-cpd-demo.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$bank.experiments = [pscustomobject]@{ e1 = $bank.experiments.e1 }
[IO.File]::WriteAllText((Join-Path $demo 'inputs/banco-e1.json'), ($bank | ConvertTo-Json -Depth 20), [Text.UTF8Encoding]::new($false))
docker compose -p tfi-manual run --rm -T -v "${demo}/inputs:/in:ro" simulator inspect --config /in/banco-e1.json
if ($LASTEXITCODE -ne 0) { throw 'E1 no resuelto' }
docker compose -p tfi-manual run --rm -T -v "${demo}/inputs:/in:ro" -v "${demo}/out:/out" simulator run --config /in/banco-e1.json --output /out/e1
if ($LASTEXITCODE -ne 0) { throw 'Falló E1' }
docker compose -p tfi-manual run --rm -T -v "${demo}/out:/out:ro" simulator verify /out/e1
if ($LASTEXITCODE -ne 0) { throw 'E1 incompleto' }
$demo
~~~

3. Conservá la ruta que imprime `$demo`. Esperá 3 tratamientos y un `e1.json` verificado bajo `out/e1`. En el brazo histórico de enseñanza se observaron 6, 3 y 2 SyncUnits. Si usaste un YAML propio, el conteo y agrupamiento pueden diferir por el calendario. Para un YAML propio comprobá que los nodos y las opciones coincidan con el contrato, y actualizá `node_mapping`, procedencia y parámetros en copias de tus archivos.

<a id="r4"></a>

### Receta 4. El mismo plan en E2, E3 y sensibilidad

1. Desde una terminal nueva, recuperá la carpeta que imprimió la receta 3. El selector siguiente pide una ruta existente y valida que tenga el JSON importado. Para retomar el **ejemplo** desde el plan histórico de Orbit-A, prepará primero esta alternativa y usá la ruta que imprime como entrada del bloque principal.

~~~powershell
$demoRel = 'workspace/scratch/manual-cpd-archivado-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')
New-Item -ItemType Directory -Path "$demoRel/inputs","$demoRel/out" | Out-Null
$demo = (Resolve-Path $demoRel).Path
Copy-Item docs/manual-dtn-v2-ejemplos/banco-cpd-demo.json "$demo/inputs"
Copy-Item workspace/runs/cpd-orbit-a-v2-20261121/inputs/contact-plan.json "$demo/inputs/contact-plan.json"
$demo
~~~

~~~powershell
$demo = (Resolve-Path (Read-Host 'Ruta de la carpeta CPD de la receta 3')).Path
if (!(Test-Path "$demo/inputs/contact-plan.json")) { throw 'Falta el plan importado' }
$bank = Get-Content "$demo/inputs/banco-cpd-demo.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$bank.experiments = [pscustomobject]@{ e2 = $bank.experiments.e2; e3 = $bank.experiments.e3; e3_sensitivity = $bank.experiments.e3_sensitivity }
[IO.File]::WriteAllText((Join-Path $demo 'inputs/banco-e2-e3.json'), ($bank | ConvertTo-Json -Depth 20), [Text.UTF8Encoding]::new($false))
docker compose -p tfi-manual run --rm -T -v "${demo}/inputs:/in:ro" simulator inspect --config /in/banco-e2-e3.json
if ($LASTEXITCODE -ne 0) { throw 'E2/E3 no resueltos' }
docker compose -p tfi-manual run --rm -T -v "${demo}/inputs:/in:ro" -v "${demo}/out:/out" simulator run --config /in/banco-e2-e3.json --output /out/e2-e3
if ($LASTEXITCODE -ne 0) { throw 'Falló E2/E3' }
docker compose -p tfi-manual run --rm -T -v "${demo}/out:/out:ro" simulator verify /out/e2-e3
if ($LASTEXITCODE -ne 0) { throw 'E2/E3 incompletos' }
~~~

2. Esperá tres resultados y, para la demo, 4 E2 + 4 E3 + 4 sensibilidad. Confirmá que E2 derive 4 y 19 eventos. En E3 leé cada estado, la activación del fallo y los tiempos de episodio. La verificación de salida y el éxito en reparar se evalúan por separado. [Resultados de enseñanza](cpd-banco-v2-guia.md).

<a id="r5"></a>

### Receta 5. Contrastar Alessi y ORBIT-A ya publicados

1. Usá los cierres históricos. Lee hashes, proyecciones pequeñas y sus identidades. Las auditorías E2 de las dos campañas exponen las métricas sin cargar los cuerpos. Antes de extraer, consultá `bank-index-verification.json` y las compuertas. Si necesitás volver a validar cada byte, ejecutá `verify` montando cada `publicacion/`, con tiempo para recorrer los archivos completos.
2. Extraé el par al 75 % Individual. El selector del siguiente bloque usa semántica de valor y estrategia, no la posición de fila.

~~~powershell
$integral = (Resolve-Path 'workspace/runs/alessi-orbit-a-integral-20261122').Path
foreach ($s in @('alessi','orbit-a')) { Get-Content "$integral/$s/bank-index-verification.json" -Raw -Encoding UTF8 | ConvertFrom-Json | Select-Object document_integrity,set_publication }
$contrast = foreach ($s in @('alessi','orbit-a')) { $a = Get-Content "$integral/$s/science-e2.json" -Raw -Encoding UTF8 | ConvertFrom-Json; $r = $a.manifest.runs | Where-Object { $_.label -like '*individual' -and [double]$_.manifest.workload.offered_load_fraction -eq 0.75 }; $m = $r.manifest.metrics; [pscustomobject]@{ Escenario=$s; Tratamiento=$r.label; G=$m.generated; P=$m.earth_persisted_unique; C=$m.confirmed; B=$m.final_backlog; 'P/G %'=(100*$m.earth_persisted_unique/$m.generated); 'C/G %'=(100*$m.confirmed/$m.generated) } }
$contrast | Format-Table
$contrast | Export-Csv 'workspace/scratch/manual-contraste-e2-75.csv' -NoTypeInformation -Encoding UTF8
~~~

3. El CSV es derivado y debe conservarse junto a nombres de fuente, huellas e identidades. Esperá el contraste de [capítulo IX](#mismo-plan). Usá el comparador de Streamlit para el mismo par y conservá su ficha de procedencia. El CSV de este ejemplo se puede regenerar, y el de Streamlit incluye información de fuente por valor.

<a id="r6"></a>

### Receta 6. Plan nuevo frente a Alessi bajo el mismo E1

1. Obtené y validá un plan por la receta 3. Desde terminal nueva, copiá ese plan y el de Alessi a salidas de trabajo independientes. Armá ambos bancos con el mismo bloque E1, semilla, tamaño e intervalo. El ejemplo usa seis eventos y su perfil de demo. Para un plan de horizonte distinto, ajustá ambos horizontes o declará la diferencia y repetí la inspección. Confirmá primero que el mismo perfil tenga sentido en ambos calendarios.

~~~powershell
$cpdWork = (Resolve-Path (Read-Host 'Ruta de la carpeta CPD de la receta 3')).Path
$pairRel = 'workspace/scratch/manual-contraste-e1-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')
New-Item -ItemType Directory -Path "$pairRel/cpd","$pairRel/alessi","$pairRel/out" | Out-Null
$pair = (Resolve-Path $pairRel).Path
Copy-Item "$cpdWork/inputs/contact-plan.json" "$pair/cpd/contact-plan.json"
Copy-Item configs/contact-plans/alessi-baseline.json "$pair/alessi/contact-plan.json"
foreach ($scenario in @('cpd','alessi')) { $bank=Get-Content docs/manual-dtn-v2-ejemplos/banco-alessi-minimo.json -Raw -Encoding UTF8 | ConvertFrom-Json; $bank.scenario.id="manual-e1-$scenario"; $bank.scenario.description="Contraste E1 manual $scenario"; [IO.File]::WriteAllText("$pair/$scenario/bank.json",($bank | ConvertTo-Json -Depth 20),[Text.UTF8Encoding]::new($false)) }
foreach ($scenario in @('cpd','alessi')) { docker compose -p tfi-manual run --rm -T -v "${pair}:/demo:ro" simulator inspect --config "/demo/$scenario/bank.json"; if ($LASTEXITCODE -ne 0) { throw "Inspect falló para $scenario" } }
foreach ($scenario in @('cpd','alessi')) { docker compose -p tfi-manual run --rm -T -v "${pair}:/demo:ro" -v "${pair}/out:/out" simulator run --config "/demo/$scenario/bank.json" --output "/out/$scenario"; if ($LASTEXITCODE -ne 0) { throw "Run falló para $scenario" }; docker compose -p tfi-manual run --rm -T -v "${pair}/out:/out:ro" simulator verify "/out/$scenario"; if ($LASTEXITCODE -ne 0) { throw "Verify falló para $scenario" } }
foreach ($scenario in @('cpd','alessi')) { $x=Get-Content "$pair/out/$scenario/e1.json" -Raw -Encoding UTF8 | ConvertFrom-Json; $x.campaign_manifest.runs | ForEach-Object { $m=$_.manifest.metrics; [pscustomobject]@{ Escenario=$scenario; Brazo=$_.label; P=$m.earth_persisted_unique; C=$m.confirmed; Bytes=$m.traffic.total_transport_application_bytes; SyncUnits=$m.sync_units_created } } }
~~~

2. La evidencia queda en `$pair/out/cpd` y `$pair/out/alessi`. Compará ventanas, huellas y métricas por etiqueta. Este contraste usa Alessi bajo un perfil emparejado de demostración. Los resultados científicos de Alessi integral conservan sus propios parámetros. Seguí el criterio de [comparabilidad](#distintos-planes) para una campaña científicamente más ambiciosa.

<a id="r7"></a>

### Receta 7. Repetir y cotejar

1. Ejecutá la [prueba mínima del capítulo II](#entorno) desde una terminal nueva. Da una primera publicación pequeña y genera `$demo`. Conservá la imagen y mantené mismo montaje y configuración para la segunda. El destino cambia solamente dentro de `/out`.

~~~powershell
docker image inspect tfi-dtn-mars-earth-test --format '{{.Id}}'
docker compose -p tfi-manual run --rm -T -v "${demo}:/demo:ro" -v "${demo}/out:/out" simulator run --config /demo/inputs/banco-alessi-minimo.json --output /out/run-02
if ($LASTEXITCODE -ne 0) { throw 'Segunda publicación fallida' }
docker compose -p tfi-manual run --rm -T -v "${demo}/out:/out:ro" simulator verify /out/run-02
if ($LASTEXITCODE -ne 0) { throw 'Segunda publicación incompleta' }
foreach ($file in Get-ChildItem "$demo/out/run-01" -File) { $first=(Get-FileHash $file.FullName).Hash; $second=(Get-FileHash "$demo/out/run-02/$($file.Name)").Hash; [pscustomobject]@{ Archivo=$file.Name; Igual=($first -eq $second); SHA256=$first } }
~~~

2. Esperá igualdad en una repetición con mismo escritor y contexto. Ante diferencias, usá el [cotejo de manifiestos](#verificacion). El antecedente CP1 repitió 15 tratamientos por publicación y los 10 archivos publicados coincidieron. El demo Orbit-A en una carpeta distinta también mostró diferencias documentales legítimas con métricas y dataset preservados. [Comparaciones archivadas](cp1-stint-informe-multiescenario.md) · [Demo CPD](cpd-banco-v2-guia.md).

<a id="r8"></a>

### Receta 8. Visualizar un resultado integral

1. Confirmá desde la raíz que esté el directorio `workspace/runs/alessi-orbit-a-integral-20261122`. Iniciá el servicio con el [capítulo XII](#explorador) y abrí [localhost:8501](http://localhost:8501).
2. Elegí ORBIT-A y **E3 → D**. Comprobá persistencia en Tierra y ausencia de confirmación en Marte. Contrastá con Alessi **E3 → B** y sus dos aplicaciones del ACK. Exportá el CSV de registros y el CSV de bytes por episodio. Descargá PNG y ficha JSON del gráfico.
3. Abrí E2 y compará al 75 % los dos escenarios. Guardá las exportaciones en una carpeta de trabajo anfitriona. Para una publicación nueva incompleta para el contrato del explorador, consultá encabezados según [capítulo VIII](#verificacion).

<a id="r9"></a>

### Receta 9. Comprobar un checkpoint parcial

1. Desde la raíz ejecutá los tres comandos de `verify` del [capítulo VIII](#verificacion). El checkpoint existente es de solo lectura y el ejercicio evita provocar interrupciones.
2. Abrí el checkpoint y el final por separado. En el primero, mirá entradas previstas sin artefacto. En el final, mirá publicaciones, posiciones y hashes. El `1` con `unclosed` documenta ausencia de cierre en esa instantánea. Usá `diagnostics` cuando el resultado sea inválido o parcial por fallos.
3. Ante una interrupción real, conservá log, estado, checkpoints y spool privado. Volvé a ejecutar en destino nuevo después de dimensionar el trabajo.

<a id="r10"></a>

### Receta 10. Campaña independiente con un parámetro cambiado

1. Ejecutá la [prueba mínima del capítulo II](#entorno) en una terminal nueva para obtener baseline y `$demo`. Creá una nueva copia que cambie explícitamente el intervalo de generación de 1 a 2 s, manteniendo el escenario y el resto de parámetros. No esperes igualdad del dataset.

~~~powershell
$trial = Get-Content "$demo/inputs/banco-alessi-minimo.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$trial.experiments.e1.event_interval_seconds = 2
[IO.File]::WriteAllText((Join-Path $demo 'inputs/banco-alessi-intervalo2.json'), ($trial | ConvertTo-Json -Depth 20), [Text.UTF8Encoding]::new($false))
docker compose -p tfi-manual run --rm -T -v "${demo}:/demo:ro" simulator inspect --config /demo/inputs/banco-alessi-intervalo2.json
if ($LASTEXITCODE -ne 0) { throw 'La variante no se pudo resolver' }
docker compose -p tfi-manual run --rm -T -v "${demo}:/demo:ro" -v "${demo}/out:/out" simulator run --config /demo/inputs/banco-alessi-intervalo2.json --output /out/intervalo2
if ($LASTEXITCODE -ne 0) { throw 'Falló la variante' }
docker compose -p tfi-manual run --rm -T -v "${demo}/out:/out:ro" simulator verify /out/intervalo2
if ($LASTEXITCODE -ne 0) { throw 'Variante incompleta' }
foreach ($name in @('run-01','intervalo2')) { $i=Get-Content "$demo/out/$name/bank-index.json" -Raw -Encoding UTF8 | ConvertFrom-Json; [pscustomobject]@{ Publicacion=$name; Intervalo=$i.configuration.experiments.e1.event_interval_seconds; Plan=$i.contact_plan.contact_plan_fingerprint }; $i.entries.runs | Select-Object label,dataset_identity,configuration_hash }
~~~

2. El plan operacional debe permanecer idéntico. El intervalo, la identidad de dataset y la configuración cambian. Informá el cambio experimental y las métricas observadas, con ambas salidas en `$demo/out`.

<a id="diagnostico"></a>

## XIV. Diagnóstico y soluciones

| Síntoma | Qué comprobar y cómo actuar |
|---|---|
| Docker da named pipe o «cannot connect» | Abrí Docker Desktop y esperá a que `docker version` muestre servidor. Confirmá contexto Linux y permisos del usuario. |
| Build falla o usa código viejo | Revisá raíz, archivos del Dockerfile, registros/paquetes y acceso a red. Rebuild y ayuda de la CLI. El tag local puede existir con versión anterior. |
| Docker no encuentra archivo | Usá `Resolve-Path` para el host y la ruta del contenedor para la CLI. Un `contact_plan_file` relativo se resuelve desde su JSON. Confirmá el montaje con `docker inspect`. |
| Bind inexistente o sin permisos | Creá el directorio padre antes del run. Confirmá permisos de Docker Desktop sobre la unidad. Un input es `:ro` y un directorio de resultados es de escritura. Verificá interpolación con `${variable}:/ruta`. |
| Codificación, caracteres rotos o BOM | Leé con `-Encoding UTF8` y escribí JSON con `[IO.File]::WriteAllText(...,[Text.UTF8Encoding]::new($false))`. `Out-File` y `Set-Content` de PS 5.1 tienen defaults distintos. Preservá los bytes de entradas congeladas. |
| JSON inválido o claves duplicadas | Corregí la copia. El banco/importador comprueban esquema y claves duplicadas aunque un lector genérico acepte algunas. Revisá tipos reales y valores finitos. |
| CPD incompatible | Validá revisión, T1, nativo, FCP y reserva RX. `Slice` puede cambiar `design_method`. Confirmá IDs, extremos y campos nulos de diagnóstico. Ajustá el diseño antes de importar. |
| `inspect` rechaza generación | Revisá extremos del horizonte, secuencia interna, temporizadores, tamaño canónico y derivación de N. En E2, capacidad cero o N cero son errores de configuración. |
| OOM, swap o caída de performance | Usá `docker inspect --format '{{json .State}}'` añadiendo el nombre del contenedor. Revisá `OOMKilled`, código, memoria asignada, swap y log. Los resultados grandes pueden usar memoria y disco en fases distintas. Reducí alcance de la prueba o asigná recursos acreditados. |
| Corrida interrumpida, spool o fallo de composición | Preservá fragmentos/checkpoints y salida terminal. Comprobá espacio disponible y recursos. Volvé a publicar en una carpeta nueva luego del diagnóstico. No edites los índices. |
| Final ausente o índices parciales | Inspeccioná el último numerado visible sin escritores activos. `unclosed` no implica corrupción. Verificá explícitamente la instantánea que estás leyendo. |
| Huellas distintas | Cotejá tamaño, SHA, identidad y procedencia. La definición del plan puede diferir aunque ventanas/retardo/tasa coincidan. Un SHA incorrecto del archivo referenciado es un problema documental. |
| `COMPLETED` con backlog, sin convergencia o sin pérdida activada | Puede ser un resultado científico válido. Contrastá secuencia, episodio, ventanas, horizonte, P/C y disponibilidad de transmisión/ACK. Un fallo configurado puede no ocurrir si su intento objetivo no se produjo. |
| El explorador muestra ausencia | Revisá valor de `DTN_EVIDENCE_DIR`, catálogo, cierre, proyecciones y entradas congeladas. Si se restauró el paquete, usá **Volver a leer evidencia**. Un caso válido como sensibilidad de ORBIT-A simplemente carece de esa familia. |
| Puerto 8501 ocupado | Usá `docker compose -f docker-compose.explorer.yml ps` y `Get-NetTCPConnection -LocalPort 8501 -State Listen`. Liberá el puerto cerrando el servicio pertinente antes de iniciar la instancia local. |
| `verify` desconocido, o no lee el checkpoint del conjunto | Cotejá `--help` y rebuild con el árbol vigente. Se observó una imagen anterior sin `verify`. Conservá el índice y los artefactos originales mientras actualizás el lector. |
| Un comparador RC1 informa INCONCLUSIVE | Verificá que el candidato pertenezca a la cohorte, la referencia esté completa y el tipo/esquema sean compatibles. Un resultado inconcluso no establece equivalencia. |

<a id="reproducibilidad"></a>

## XV. Preservar y reproducir

1. Definí hipótesis, magnitudes, criterio de éxito y unidad de comparación antes de correr.
2. Separá `inputs/`, `out/` y `logs/`. Usá nombres con escenario, familia, fecha y, para repeticiones, identificador de corrida. Los outputs de Docker deben aterrizar en un bind del host.
3. Correlacioná nativo CPD, YAML, revisión, opciones, importación, definición y banco. Registra SHA-256 y huellas de ambos niveles. Documentá supuestos de los escenarios sintéticos y sus límites físicos.
4. Ejecutá `inspect` y guarda su salida. Congelá composición efectiva de código, imagen por ID, dependencias y procedencia. Si hay cambios locales, registrá inventario y diff relevante sin exigir modificar Git. Los builds de desarrollo pueden registrar source state `unknown`.
5. Publicá en destino nuevo y conserva el terminal, límites y evidencia parcial si hay fallo. Verificá directorio e índice final sin escritores.
6. Obtén los resultados desde artefactos fuente, guarda el método de extracción, verifica comparabilidad y publica conclusiones separadas de listas o gráficas derivadas.
7. Archivá inputs, imagen/contenedor según corresponda, hashes de código/archivos, logs, índices, resultados, trazas y contra qué referencias se compararon. Incluí la versión de lectura. Copiá el archivo de trabajo local a almacenamiento acreditado si debe sobrevivir una reinstalación o un clon nuevo.

~~~mermaid
flowchart LR
    A["Definir variables y controles"] --> B["Conservar YAML y opción CPD"]
    B --> C["Generar e importar el nativo"]
    C --> D["Resolver con inspect"]
    D --> E["Congelar entradas, imagen y procedencia"]
    E --> F["Run · destino nuevo"]
    F --> G["Índice y trazas disponibles"]
    G --> H["Verify documental"]
    H --> I["Cotejo científico y extracción"]
    I --> J["Visualización o exportación con procedencia"]
~~~

<a id="anexos"></a>

## Anexos operativos

<a id="anexo-a"></a>

### A. Glosario técnico

| Término | Definición operativa |
|---|---|
| Scenario | Instancia del modelo con identificador, horizonte y contactos que usa el runtime. |
| ContactPlanDefinition | Documento validado, con los contactos y su procedencia, previo al escenario operativo. |
| Contacto o ventana | Oportunidad dirigida de transmisión con inicio incluido y fin excluido, tasa y retardo. |
| OWLT | Tiempo de luz en un sentido. En el perfil importado se calcula con rango y velocidad de la luz. |
| Workload y dataset | El workload describe el calendario y propiedades de generación. El dataset reúne eventos concretos identificados y tiene huella. |
| ScientificRunSpec | Especificación resuelta de un tratamiento. Une escenario, carga, estrategia, fallos y políticas. |
| SyncUnit | Unidad serializada que el transporte emulado mueve entre nodos, con costos de bytes. |
| ApplicationAck | Confirmación generada por la aplicación en destino y aplicada en el origen para actualizar su conocimiento. |
| Gap y GapRequest | Hueco de secuencia observado en Tierra y solicitud lógica para repararlo. |
| Persistencia | Estado lógico en Tierra, contado por evento único. |
| Confirmación | Conocimiento de Marte de que el evento fue persistido. |
| Backlog | Eventos generados sin confirmación conocida en Marte. |
| Convergencia | Estado calculado por la aplicación. Tiene indicador e instante diferenciados de la terminación del motor. |
| Tratamiento | Una combinación experimental de los valores resueltos. |
| Campaña de familia | Conjunto ordenado de tratamientos de un protocolo. Un banco puede declarar varias familias. |
| Checkpoint | Índice provisional inmutable de avance. |
| Publicación indexada | Conjunto con resultados, checkpoints e índice final relacionando identidad e integridad. |
| Spool | Trabajo privado de escritura y composición. |
| Evidencia oficial | Paquetes preservados bajo `evidence/`; las nuevas ejecuciones de la CLI no los reemplazan. |

<a id="anexo-b"></a>

### B. Referencia de configuración

Los campos científicos siguientes son declarados explícitamente salvo los defaults indicados. El parser rechaza claves ajenas al esquema, claves duplicadas y valores no finitos. Las restricciones cruzadas también se comprueban al resolver el banco.

| Campo | Tipo y restricción principal | Default o alcance |
|---|---|---|
| `schema_version` | Entero literal 2. | Obligatorio, raíz. |
| `seed` | Entero estricto. | Obligatorio, raíz. |
| `scenario.id` | Texto no vacío. | Identidad del escenario. |
| `scenario.horizon_seconds` | Número finito > 0. | Segundos simulados. |
| `scenario.contact_plan_file` | Ruta no vacía, absoluta en contenedor o relativa al archivo que la declara. | Definición de plan esquema 1. |
| `scenario.description`, `scenario.notes` | Texto. | Cadena vacía. |
| `experiments.e1/e2/e3/e3_sensitivity` | Objetos o `null`. | Omitido/`null` desactiva. Al menos un bloque activo. |
| `start_time_sim` | Número finito ≥ 0 y consistente con horizonte. | Todas las familias, explícito. |
| `individual_syncunit_bytes` | Entero positivo. Debe permitir la calibración del tamaño. | Bytes serializados. |
| `workload_id`, `event_type`, `flow` | Textos declarados para etiqueta de carga, tipo y flujo. | Sin defaults científicos en banco V2. |
| `event_count` | Entero positivo en E1. Entero ≥ 3 en E3/sensibilidad. | E2 deriva N. |
| `event_interval_seconds` | Número finito > 0. | E1/E3/sensibilidad. |
| `batch_sizes` | Lista no vacía de enteros únicos en [2, 10000]. | E1 agrega Individual automáticamente. |
| `batch_size_events` | Entero de [2,10000]. | E2, un lote para cada pareja. |
| `sender_ack_timeout_seconds` | Número finito > 0. | Todas las familias. |
| `generation_duration_seconds` | Número finito > 0. | E2, segundos de generación. |
| `offered_load_fractions` | Lista no vacía de números finitos positivos y únicos. | E2. Puede superar 1. |
| `capacity_interval_end_sim` | Número finito o `null`, posterior al inicio y dentro del horizonte al resolver. | E2. Campo explícito, `null` usa horizonte. |
| `receiver_ack_timeout_seconds` | Número finito > 0. | E3/sensibilidad, parámetro auxiliar del brazo receiver-driven. |
| `gap_request_timeout_seconds` | Número finito > 0. | E3/sensibilidad, espera de solicitud de reparación. |
| `loss_sequence_number` | Entero entre 1 y `event_count-2`. | E3, B y D. |
| `loss_sequence_numbers` | Lista no vacía de enteros internos únicos. | Sensibilidad, se conserva orden. |

`ContactPlanDefinition` requiere `contact_plan_id`, `schema_version` 1, `source_type`, `declared_nodes`, `contacts` y `provenance`. Cada contacto declara `contact_id` único, extremos distintos, `0≤inicio<fin`, un `data_rate_bps` entero positivo y `propagation_delay_s≥0`. Evitá solapes en la misma dirección y usá las unidades del documento. Consultá el [modelo](../backend/experiments/contact_plan.py) y el [esquema del banco](../backend/experiments/experiment_bank.py).

<a id="anexo-c"></a>

### C. Comandos CLI y Docker

| Invocación en contenedor | Sintaxis y efecto |
|---|---|
| `python -m cli --help` | Ayuda general. `inspect --help`, `run --help` y `verify --help` también la muestran. |
| `python -m cli inspect --config ARCHIVO` | Resuelve familia y tratamientos sin ejecutarlos. `0` válido, `1` fallo de lectura/resolución, `2` argumentos inválidos. |
| `python -m cli run --config ARCHIVO --output DESTINO` | Ejecuta y publica con directorio hijo nuevo. `0` éxito, `1` fallo, `2` argumentos inválidos. Si omitís salida, corre sin conjunto indexado. `--output-dir` se rechaza para el banco V2. |
| `python -m cli verify RUTA` | Directorio o índice documental. `0` completo, `1` otro estado, `2` uso inválido. |
| `python -m importers.cpd.cli --config ARCHIVO --output ARCHIVO` | Convierte nativo al esquema TFI. `--help`; exige insumos válidos y destino disponible. |
| `cpd validate YAML` | Valida el escenario YAML con la CLI de CPD. |
| `cpd run YAML --design fcp --fidelity geometric --reserve-rx --refine --min-run 300 --format ion,hdtn --out DIR` | Genera nativo y derivados para el perfil auditado del manual. `cpd run --help` documenta tipos, demás métodos y opciones de esa revisión. |
| `python -m rc1_regression.inventory_rc1 --repo RAIZ --output JSON` | Lee referencias y genera inventario nuevo. |
| `python -m rc1_regression.compare_to_rc1 --repo RAIZ --candidate JSON --output JSON` | Compara una familia candidata con su referencia RC1. |
| `python -m development.cli --help` | Entrada de desarrollo separada del flujo de publicación canónica de este manual. |

En el host se usan los nombres de servicio para conservar la configuración Docker. El [capítulo II](#entorno) muestra build y ciclo de vida, el [capítulo IV](#importacion) muestra montajes de importación y el [capítulo XII](#explorador) muestra la instancia de visualización. Para archivar una imagen existente, identificá primero su ID con `docker image inspect` y aplicá `docker image save` hacia un archivo nuevo con espacio suficiente. Registrá también su SHA-256 exterior.

<a id="anexo-d"></a>

### D. Árbol del cierre integral

Las rutas siguientes existen en el archivo local de preservación. Una copia limpia de Git puede carecer de `workspace/runs/`. Los dos escenarios comparten el nivel superior y conservan salidas independientes. Los archivos numerados cubren la intención y los avances.

~~~text
workspace/runs/alessi-orbit-a-integral-20261122/
  inputs/
    alessi/configs/experiments/alessi-bank-v2.json
    alessi/configs/contact-plans/alessi-baseline.json
    orbit-a/bank-v2.json
    orbit-a/contact-plan.json
  runtime/{backend,tools,development}/     código congelado
  campaign.py, run.ps1, after-alessi.ps1   preflight, ejecución y enlace entre campañas
  verify.ps1, verify_science.py            auditoría y cotejos
  report-assets.ps1, figures.py, figuras/ derivados para el informe
  revision.txt, tree-before.txt, rc1-revision.txt, image.id
  inputs-sha256.json, source-sha256.json, prior-validated-source-sha256.json
  software_provenance.json, prior-limits.json, reference-*-configuration.json
  alessi/
    publicacion/
      bank-index-0000.json … bank-index-0004.json
      bank-index.json
      e1.json, e2.json, e3.json, e3_sensitivity.json
    traces/                              un gzip por tratamiento
    traces.ndjson, treatments.ndjson, resources.ndjson
    preflight.json, launch.json, limits.json, image-inspect.json
    docker-state.json, run-terminal.json
    preflight.log, run.log, index-verification.log, science.log
    bank-index-*-verification.json, bank-index-verification.json, index-closure.json
    science-e1.json, science-e2.json, science-e3.json, science-e3_sensitivity.json
    rc1-inventory.json, rc1-e1.json, rc1-e2.json, rc1-e3.json, rc1-e3_sensitivity.json
    rc1-gate.json, sealed-v2-differential.json
    verification-first-attempt/
  alessi-preflight-1/                    primera comprobación preservada
  orbit-a/
    publicacion/
      bank-index-0000.json … bank-index-0003.json, bank-index.json
      e1.json, e2.json, e3.json
    traces/, traces.ndjson, treatments.ndjson, resources.ndjson
    preflight.json, launch.json, limits.json, image-inspect.json
    docker-state.json, run-terminal.json
    preflight.log, run.log, index-verification.log, science.log
    bank-index-*-verification.json, bank-index-verification.json, index-closure.json
    science-e1.json, science-e2.json, science-e3.json, pilot-differential.json
~~~

El nombre `traces/e3-01.jsonl.gz` es el segundo archivo E3 en el orden del arnés. `science-e3.json` y `traces.ndjson` permiten comprobar qué corrida/índice corresponde a un nombre. Usá los manifiestos antes de asumir que los índices o etiquetas de dos campañas son idénticos.

<a id="anexo-e"></a>

### E. Fórmulas y métricas

| Campo o fórmula | Unidad y significado |
|---|---|
| `d=t_fin−t_inicio`, `C_nom=d×bps/8` | Segundos y bytes nominales si se usa toda la ventana. Para E2 usá el solape con el intervalo de referencia solo en Marte → Relé. |
| `t_n=t_0+n/r` | Segundos simulados de la generación determinista, índice n desde cero. |
| `N=floor(f×C_ref/S)`, `r=N/duración` | Conteo E2 y eventos/s, con S en bytes de SyncUnit Individual. La implementación de `offered_load.py` determina el entero y requiere oferta positiva. |
| `generated`, `earth_persisted_unique`, `confirmed` | G, P y C en eventos. P y C capturan estados distintos. |
| `not_persisted_on_earth`, `persisted_on_earth_but_unconfirmed`, `final_backlog` | M, U y B. B=G−C=M+U. |
| `completeness`, `confirmation_ratio` | P/G y C/G como proporciones. Multiplicar por 100 para %. |
| `sync_units_created` | Conteo de unidades. Consultá `traffic` para distinguir creación de serializados y bytes transportados. |
| `traffic.total_transport_application_bytes` | Bytes acumulados por los cuatro enlaces, incluyendo tráfico de aplicación según la contabilidad. No equivale a bytes únicos persistidos. |
| `freshness_p50_seconds`, `freshness_p95_seconds`, `freshness_coverage` | Percentiles generación → primera persistencia en segundos, y cobertura de eventos medidos. La falta de persistencia afecta la cobertura. |
| `converged`, `converged_at_sim`, `time_to_convergence_seconds` | Indicador, instante absoluto de convergencia y duración desde la referencia informada. Un instante nulo indica que no fue observado. |
| `retry_attempts_total` | Conteo agregado de la corrida. Los contadores `sender_retry_attempt_count` y `receiver_repair_attempt_count` describen el episodio dirigido. |
| `recovery.episodes` | Registros por pérdida, secuencia, disparadores, tiempos absolutos, duración entre hitos, estados y bytes por tramo. |
| `recovery_ack_bytes_earth_relay` y `recovery_ack_bytes_relay_mars` | Bytes de ACK por salto contabilizados por episodio. Un total no aporta un ID individual de transmisión. |
| `Δ = candidato − referencia` | Unidad original de la métrica. Para porcentajes la diferencia se expresa en pp. En sensibilidad `Δ = receptor − emisor`. |

<a id="anexo-f"></a>

### F. Árbol de módulos

~~~text
backend/
  cli/main.py, cli/bank.py, cli/present/bank.py       argumentos, publicación y presentación
  experiments/contact_plan.py, scenario_adapter.py   definición, huellas y adaptación
  experiments/experiment_campaign_loader.py         carga estricta y referencias relativas
  experiments/experiment_bank.py, spec.py           resolución E1/E2/E3 y ScientificRunSpec
  experiments/workload.py, generation.py             calendario, identidad y carga determinista
  experiments/offered_load.py, calibration.py       N, tasa de generación y tamaño objetivo
  experiments/execute.py, campaign.py                ejecución de corridas y familias
  experiments/experiment_bank_run_index.py           esquema, transiciones y verificación
  experiments/experiment_bank_result.py              formatos de resultados
  experiments/bank_result_spool.py, publication.py   composición y escritura
  core/simulation/, core/runtime/                    agenda y coordinación del modelo
  core/sync/, core/domain/                           agrupamiento, ACK y tipos
  core/transport/, core/contact/                     ventanas, cola y capacidad
  core/mars/, core/relay/, core/earth/, core/state/    nodos y persistencia lógica
  core/metrics/, core/trace/                         métricas y registros
  core/failure/, core/recovery/, core/stopping/        fallos, reparación y parada
tools/importers/cpd/                                 importador, validación y procedencia CPD
tools/rc1_regression/                                referencias y comparadores RC1
explorer/app.py, evidence.py, exports.py              interfaz, lector y exportación
~~~

<a id="anexo-g"></a>

### G. Matriz de experimentos

| Familia | Variable principal | Tratamientos | Artefacto | Interpretación |
|---|---|---|---|---|
| E1 | Estrategia/tamaño de lote | Individual + tamaños declarados. | `e1.json` | Agrupamiento, costo, P/C, frescura y convergencia. |
| E2 | Fracción de capacidad nominal y estrategia | Individual/Fixed Batch por fracción. | `e2.json` | Compará presión y volumen absoluto, y separá M de U. |
| E3 | Política y pérdida | A emisor control, B emisor pérdida, C receptor control, D receptor pérdida. | `e3.json` | Activación, disparadores, persistencia y conocimiento remoto. |
| Sensibilidad E3 | Posición y política | Emisor y receptor con pérdida por secuencia. | `e3_sensitivity.json` | Deltas comparables por secuencia y costo del episodio. |

<a id="anexo-h"></a>

### H. Procedencia e identidades

| Dato | Para qué sirve |
|---|---|
| SHA-256 de los bytes | Acredita el archivo concreto, incluidos codificación y orden de claves. |
| `contact_plan_fingerprint` | Coteja los contactos operativos del plan según la canonicalización nativa. |
| `contact_plan_definition_fingerprint` | Incluye la definición documental y la procedencia. |
| `dataset_identity` y `dataset_fingerprint` | Identidad del dataset y huella de eventos. Verificá ambos al emparejar estrategias. |
| `configuration_hash`, `execution_identity` | Identifican la configuración científica y la ejecución según su representación. |
| `campaign_id` y `campaign_identity` | Identidad de familia y del conjunto de tratamientos. |
| `software_provenance` y composición efectiva | Versión/revisión registrada y estado. Registrá imagen, dependencias, hashes y diffs efectivos fuera del artefacto cuando sean necesarios. |
| Huellas gzip y canónica | Identifican respectivamente el archivo comprimido y el flujo de registros. |

Los reportes de comparación deben declarar las fuentes y qué huellas o propiedades comprobaron. Un comparador de identidad, un verificador de hashes y una repetición real responden preguntas distintas.

<a id="validacion"></a>

## Validaciones del manual y límites vigentes

| Procedimiento | Comprobación realizada durante la preparación | Resultado |
|---|---|---|
| Construir banco y consultar ayuda | Build de `simulator`, ayuda real de `inspect/run/verify` y prueba de uso de `verify` sin ruta. | Build correcto. Se confirmó que la imagen local anterior no reconocía `verify`. El verificador actual devolvió 2 para uso inválido. |
| Procedencia externa de CPD | Ayuda web oficial y código/guía archivada. CLI instalada de la revisión e847f046. | Web accesible. El acceso directo al repositorio Inria desde el lector web estuvo limitado. Se usó la imagen local acreditada para comprobar la CLI, no un build externo nuevo. |
| YAML e importación | `cpd validate` sobre Orbit-A y CP1 STINT. `cpd run` geométrico de Orbit-A en directorio nuevo. Importación de nativo y carga TFI. | Ambos YAML válidos. 16 contactos, conflictos por interfaz y tiempo de luz 2 → 0, SHA-256 nativo histórico reproducido. Importación con huella operacional `9006983c…c8b9a`. |
| Configuraciones del banco | `inspect` y carga real de planes sobre Alessi mínimo, demo CPD, ORBIT-A científico y Alessi del repositorio. | 3, 15, 20 y 26 tratamientos respectivamente, con retorno 0. |
| Verificar evidencia existente | `verify` sobre directorio CP1, su índice final y su checkpoint inicial, montados en solo lectura. | Final `valid/complete`, retorno 0 en ambas formas. Checkpoint `valid/unclosed`, retorno 1. |
| Lectura grande y contraste E2 | Lector de encabezado V2 sobre E2 de ORBIT-A. Selección del par Individual al 75 % desde proyecciones auditadas de ambos escenarios. | 12 manifiestos leídos antes de `run_results`. G/P/C de Alessi = 123596/123596/123596 y de ORBIT-A = 744986/744986/657691. |
| RC1 | Inventario contra referencias locales y cotejo E1 del integral archivado con salidas en un directorio nuevo. | Inventario íntegro y E1 PASS, cero diferencias científicas e identitarias y 21 documentales. E2/E3/sensibilidad y pilotos se documentan con los informes preservados. |
| Explorador | `up --build --wait` y suite en Docker sobre la publicación integral. | Servicio saludable, 20 pruebas pasaron. Se utilizaron capturas existentes del cierre para la referencia visual. |
| PowerShell 5.1 y rutas | Parseo de los bloques, comprobaciones de rutas, importación con SHA de YAML e ID de imagen registrados, y lectura E1 de CP1 con el comando documentado. | Importación e `inspect` correctos sobre el plan regenerado. Tres manifiestos E1 extraídos en 5.1. El arnés histórico queda identificado como excepción PowerShell 7. |
| Publicar corridas nuevas o repetir integrales | Revisión de CLI, scripts, entradas y publicaciones preservadas. | El revisor automático rechazó la ejecución de nuevas corridas de demostración del banco. Las recetas de ejecución se sustentan en el contrato y en la evidencia histórica, y esta preparación no repitió las campañas científicas. |

| Capacidad vigente | Límite operativo |
|---|---|
| CPD web y CLI externa, con plan geométrico y diseño FCP | El importador V2 admite el perfil nativo estricto, tres roles y mapeo no colapsado. El despliegue web y sus derivados tienen otros contratos. |
| Importación, inspección y ejecución general de familias | Selección por bloques, sin selector CLI general de tratamientos individuales ni reanudación desde checkpoint. |
| Publicación indexada y `verify` documental | El código de salida no establece reproducibilidad dinámica o convergencia. |
| Auditorías históricas y cotejadores RC1 | Los arneses integrales usan referencias y montajes específicos. Deben mantenerse las cohortes y tamaños al reutilizarlos. |
| Explorador, filtros y exportaciones trazables | Consume el paquete integral acreditado. Una salida científica nueva verificada por la CLI no aparece automáticamente en Streamlit. |
| Trazabilidad de hitos y ACK donde hay registros | Los saltos y ventanas de un ACK individual siguen indeterminados con las trazas archivadas. |

Referencias locales complementarias: [guía experimental](banco-experimental-guia.md) · [guía E1](banco-e1-guia.md) · [contrato E3](banco-e3-contrato.md) · [JSON estricto](banco-v2-json-estricto.md) · [auditoría técnica V2](banco-v2-auditoria-tecnica.md) · [migración del lector de conjuntos](migracion-lector-campaign-run-set.md) · [retiro del escritor previo](retiro-escritor-run-set-v2.md).
