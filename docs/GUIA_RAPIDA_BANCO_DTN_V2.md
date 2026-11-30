# Guía rápida del banco DTN-native V2

Usá **Windows PowerShell 5.1** desde la raíz del repositorio, con Docker Desktop iniciado en modo Linux. El [manual operativo](MANUAL_OPERATIVO_BANCO_DTN_V2.md) incluye el esquema, las diez recetas, la procedencia y la matriz de validaciones. `workspace/runs/` es evidencia local que puede necesitar restaurarse desde el archivo del TFI.

## 1. Preparar y comprobar

~~~powershell
Test-Path .\docker-compose.yml
docker version
docker info --format '{{.OSType}}'
docker compose version
docker compose -p tfi-manual build simulator
if ($LASTEXITCODE -ne 0) { throw 'Falló el build' }
docker compose -p tfi-manual run --rm -T simulator --help
docker compose -p tfi-manual run --rm -T simulator verify --help
docker compose -p tfi-manual run --rm -T simulator inspect --config /app/configs/experiments/alessi-bank-v2.json
~~~

Esperá `linux` y una CLI con `inspect`, `run` y `verify`. `inspect` prepara Alessi y muestra 4 + 12 + 4 + 6 tratamientos sin simular. Una imagen antigua puede mostrar una ayuda distinta. [Preparación completa](MANUAL_OPERATIVO_BANCO_DTN_V2.md#entorno).

## 2. Publicación mínima de E1

~~~powershell
$rel = 'workspace/scratch/guia-e1-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')
New-Item -ItemType Directory -Path "$rel/inputs","$rel/out" | Out-Null
$work = (Resolve-Path $rel).Path
Copy-Item docs/manual-dtn-v2-ejemplos/banco-alessi-minimo.json "$work/inputs/"
Copy-Item configs/contact-plans/alessi-baseline.json "$work/inputs/contact-plan.json"
docker compose -p tfi-manual run --rm -T -v "${work}/inputs:/in:ro" simulator inspect --config /in/banco-alessi-minimo.json
if ($LASTEXITCODE -ne 0) { throw 'Inspect falló' }
docker compose -p tfi-manual run --rm -T -v "${work}/inputs:/in:ro" -v "${work}/out:/out" simulator run --config /in/banco-alessi-minimo.json --output /out/primera
if ($LASTEXITCODE -ne 0) { throw 'Run falló' }
docker compose -p tfi-manual run --rm -T -v "${work}/out:/out:ro" simulator verify /out/primera
if ($LASTEXITCODE -ne 0) { throw 'Publicación incompleta' }
Get-ChildItem "$work/out/primera"
~~~

Entrada `banco-alessi-minimo.json` y plan Alessi. Salida `e1.json`, checkpoints e índice final bajo `out/primera`. Esperá Individual, Batch 2 y Batch 3. `verify` comprueba completitud e integridad documental. [Ejecución y artefactos](MANUAL_OPERATIVO_BANCO_DTN_V2.md#ejecucion).

## 3. CPD → importación → experimentos

1. Construí o recuperá la imagen registrada para CPD `e847f046d350dbf4cbbf4939282b740b279f2276` siguiendo [CPD desde cero](MANUAL_OPERATIVO_BANCO_DTN_V2.md#cpd). El YAML editable está en [orbit-a-demo.yaml](manual-dtn-v2-ejemplos/orbit-a-demo.yaml).
2. Validá el YAML y ejecutá `cpd run` con diseño FCP, fidelidad geométrica, reserva de recepción, refinamiento y mínimo de 300 s. Usá `native/plan.json` para la importación. La [solicitud completa](manual-dtn-v2-ejemplos/import-orbit-a-demo.json) mapea 21/120/210 a MARS/RELAY/EARTH. [Comandos y campos de importación](MANUAL_OPERATIVO_BANCO_DTN_V2.md#importacion).
3. Usá [banco-cpd-demo.json](manual-dtn-v2-ejemplos/banco-cpd-demo.json) junto al plan importado. Inspeccioná antes de publicar en un hijo nuevo. [Solo E1](MANUAL_OPERATIVO_BANCO_DTN_V2.md#r3) · [E2, E3 y sensibilidad](MANUAL_OPERATIVO_BANCO_DTN_V2.md#r4) · [Contraste con Alessi](MANUAL_OPERATIVO_BANCO_DTN_V2.md#r6).

## 4. Verificar, comparar y diagnosticar

~~~powershell
$hist = (Resolve-Path 'workspace/runs/cp1-stint-mars-tgo-20261121/run-01').Path
docker compose -p tfi-manual run --rm -T -v "${hist}:/hist:ro" simulator verify /hist
$LASTEXITCODE
docker compose -p tfi-manual run --rm -T -v "${hist}:/hist:ro" simulator verify /hist/bank-index-0000.json
$LASTEXITCODE
~~~

`0` indica publicación documental completa, `1` indica otro estado y `2` uso inválido. Un checkpoint inicial válido puede estar `unclosed`. Los campos de estado del motor y convergencia se leen aparte. Si faltan artefactos históricos usá una publicación propia y su archivo verificado.

| Pregunta | Receta |
|---|---|
| ¿Cómo comparo la entrega entre escenarios? | Alineá fracción o volumen según la hipótesis. `G` generados, `P` persistidos únicos y `C` confirmados. `B=G−C=(G−P)+(P−C)`. [Contraste integral](MANUAL_OPERATIVO_BANCO_DTN_V2.md#r5) |
| ¿Cómo repito con otra salida? | Misma imagen, inputs y recorrido, hijo nuevo. Compará hashes y manifiestos. [Repetición](MANUAL_OPERATIVO_BANCO_DTN_V2.md#r7) |
| ¿Cómo verifico RC1? | Usá inventario y cotejador con la referencia preservada. [Alessi contra RC1](MANUAL_OPERATIVO_BANCO_DTN_V2.md#rc1) |
| ¿Cómo detecto un problema de montaje o BOM? | Revisá ruta de host, ruta de contenedor, UTF-8 sin BOM e índice. [Diagnóstico](MANUAL_OPERATIVO_BANCO_DTN_V2.md#diagnostico) |

## 5. Abrir y cerrar el explorador

~~~powershell
docker compose -f docker-compose.explorer.yml up --build --wait explorer
docker compose -f docker-compose.explorer.yml ps
docker compose -f docker-compose.explorer.yml logs --tail 30 explorer
~~~

Abrí [localhost:8501](http://localhost:8501). Elegí escenario y vista. Usá filtros, zoom, CSV y cámara PNG. Guardá junto a la imagen la ficha JSON. Para cerrar, ejecutá `docker compose -f docker-compose.explorer.yml down`. El servicio trabaja con la publicación integral montada en solo lectura. Las salidas nuevas se leen con [manifiestos e índice](MANUAL_OPERATIVO_BANCO_DTN_V2.md#verificacion) hasta que tengan un cierre acreditado compatible con [el catálogo del explorador](MANUAL_OPERATIVO_BANCO_DTN_V2.md#explorador).
