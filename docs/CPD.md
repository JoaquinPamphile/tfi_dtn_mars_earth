# Importar un ContactPlan desde CPD

Contact Plan Designer (CPD) es externo al motor. El flujo del banco empieza con el JSON nativo que CPD exporta. La solicitud de importación traduce los IDs de CPD a nodos del modelo. El importador escribe un `ContactPlanDefinition` que puede referenciar `scenario.contact_plan_file`.

```text
CPD → plan.json → solicitud y mapping → importador
    → ContactPlanDefinition → Scenario → banco
```

## Perfil admitido

El [importador](../tools/importers/cpd/native.py) admite `native-t1-fcp+rx@v1`. El objeto raíz contiene `scenario_name`, `epoch_s`, `design_method: "fcp+rx"`, `access_mode: "true"` como cadena y un array `contacts` con al menos una ventana.

- Cada contacto declara `tx_node`, `rx_node`, `start_s`, `end_s`, `rate_bps`, `range_km`, `start_cause` y `end_cause`. La tasa es un entero JSON positivo. Los tiempos en segundos se toman de la ventana de transmisión.
- `transit_only` es `false`. El perfil exige `null` en `owlt_s`, `rx_start_s`, `rx_end_s`, `sep_deg` y `shapiro_us`.
- El mapping usa claves decimales JSON para los IDs de CPD y los valores `MARS`, `RELAY` o `EARTH`. Debe identificar todos los extremos usados, sin colapsar dos IDs CPD en el mismo nodo lógico.

La definición conserva la dirección, la ventana y la tasa. El importador calcula un retardo constante `propagation_delay_s = range_km / 299792.458`. Es una conversión de rango en kilómetros a retardo en segundos. El cálculo orbital corresponde a la herramienta que produjo el plan. El importador valida perfil, campos, mapping, intervalos e identidades. Los metadatos declarados de CPD requieren cotejo aparte, incluso cuando la importación termina correctamente.

## Solicitud y comando

La [CLI de importación](../tools/importers/cpd/cli.py) recibe `--config` y `--output`. La solicitud declara `plan_path`, `node_mapping`, `contact_plan_id`, `cpd_revision` y `plan_artifact_ref`. La ruta `plan_path` se resuelve respecto de la solicitud. El YAML, su SHA-256 y la referencia de imagen pueden registrarse como procedencia declarada.

Este ejemplo usa el [plan nativo de ORBIT-A](../evidence/orbit-a/cpd-provenance/plan.json) para mostrar el formato de solicitud y la conversión. La salida es un archivo de trabajo con identidad propia. La definición científica congelada está en el [índice de evidencia](../evidence/README.md).

```powershell
$evidence = (Resolve-Path 'evidence').Path
$parent = Join-Path (Get-Location).Path 'workspace/inputs'
$cpdDemo = Join-Path $parent ('cpd-import-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
New-Item -ItemType Directory -Path $cpdDemo -Force | Out-Null

$request = @'
{
  "plan_path": "/source/orbit-a/cpd-provenance/plan.json",
  "node_mapping": {"21": "MARS", "120": "RELAY", "210": "EARTH"},
  "contact_plan_id": "ejemplo-orbit-a-importado",
  "cpd_revision": "e847f046d350dbf4cbbf4939282b740b279f2276",
  "plan_artifact_ref": "evidence/orbit-a/cpd-provenance/plan.json"
}
'@
[IO.File]::WriteAllText((Join-Path $cpdDemo 'import.json'), $request, [Text.UTF8Encoding]::new($false))

docker compose run --rm -T --entrypoint python simulator -m importers.cpd.cli --help
docker compose run --rm -T -v "${evidence}:/source:ro" -v "${cpdDemo}:/input" --entrypoint python simulator -m importers.cpd.cli --config /input/import.json --output /input/contact-plan.json
```

Construí primero la imagen como indica el [manual de uso](USO_BANCO.md). La CLI escribe el archivo en un destino nuevo, imprime su identidad y muestra los fingerprints del plan operativo y de la definición. La procedencia registra el SHA-256 del nativo leído. Las identidades de contacto se derivan con `cpd-cid-v1`.

Para usar la definición, guardá un banco en el mismo directorio y poné `"contact_plan_file": "contact-plan.json"` en su escenario. Montá ese directorio como entrada de solo lectura para `inspect` y ajustá horizonte, capacidad, carga y temporizadores según el plan.
