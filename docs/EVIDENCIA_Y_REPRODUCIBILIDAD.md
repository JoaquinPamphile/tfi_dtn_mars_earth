# Evidencia y reproducibilidad

**La misma configuración científica completa y la misma composición efectiva del software reproducen los resultados científicos.** Conservá el banco, el plan, la semilla, la revisión, las dependencias y la identidad de la imagen cuando corresponda. Una revisión observada por sí sola puede omitir cambios locales efectivos. Un cambio explícito de ContactPlan requiere una nueva campaña, con sus propias identidades, hashes, manifiestos y evidencia. Publicá siempre en un destino nuevo y preservá las publicaciones anteriores.

## Identidades y artefactos

| Elemento | Alcance |
| --- | --- |
| UUID de campaña, `campaign_identity` | UUID v5 que el código deriva de `campaign_id`, la descripción y los tratamientos en orden. |
| Manifiesto | Relaciona configuración, dataset, ejecución, estado y métricas por tratamiento. La publicación general lo lleva embebido. |
| `BankRunIndex` | Índice documental del conjunto. Registra identidades, procedencia, estados, tamaños y SHA-256 de los archivos publicados. Un checkpoint captura el estado en un punto de la publicación. |
| Identificador y fingerprints del ContactPlan | `contact_plan_id` identifica el plan declarado. La huella operativa caracteriza la representación del plan en el runtime. La huella de la definición incluye también su contexto documental. El SHA-256 del archivo verifica sus bytes. |
| Publicación primaria y proyección científica | La publicación primaria conserva el cuerpo y su manifiesto. La proyección verificada permite consultar métricas y reconstruir derivados con insumos compactos. |

La [verificación de publicaciones](USO_BANCO.md#verificar-una-publicación) comprueba integridad documental mediante `verify`. Para un cotejo científico, alineá los tratamientos y revisá configuración efectiva, identidad de dataset, métricas y las condiciones de comparabilidad. Las comparaciones deterministas describen los escenarios y cargas ejecutados.

## Las dos campañas del TFI

- **Alessi RC1** es la referencia científica canónica de Alessi. Su release es `v1.0.0-rc1` y su revisión fuente es `86597493672d2ebd445993999e1940b5471222b2`. E1, E2 y E3 reúnen **4 + 12 + 4 = 20** tratamientos. El ContactPlan ejecutado está en las especificaciones embebidas. La sensibilidad histórica queda fuera de ese total.
- **ORBIT-A** es la segunda campaña científica. El escenario `orbit-a-scientific` usa el ContactPlan `cpd-orbit-a-fcp-rx-e847f046`. E1, E2 y E3 reúnen **4 + 12 + 4 = 20** tratamientos.
- **Validación Alessi → RC1.** Acredita que la composición efectiva de ORBIT-A reprodujo el Alessi canónico en E1, E2 y E3. RC1 conserva su carácter de fuente primaria. Los controles documentan continuidad entre composiciones.

El [índice científico](../evidence/README.md) identifica las campañas y sus archivos. Los [controles de continuidad](../evidence/validation/README.md) registran los valores y huellas aceptados. Las herramientas [`rc1_regression.inventory_rc1`](../tools/rc1_regression/inventory_rc1.py) y [`rc1_regression.compare_to_rc1`](../tools/rc1_regression/compare_to_rc1.py) permiten inspeccionar la referencia y cotejar un resultado Alessi compatible. Su ayuda puede consultarse desde la imagen del banco:

```powershell
docker compose run --rm -T --entrypoint python simulator -m rc1_regression.inventory_rc1 --help
docker compose run --rm -T --entrypoint python simulator -m rc1_regression.compare_to_rc1 --help
```

El cotejo usa comparación decimal exacta en su alcance declarado y distingue `PASS`, `FAIL` e `INCONCLUSIVE`. Usá un destino independiente para los informes.

## Dónde se conserva la evidencia

| Capa | Contenido |
| --- | --- |
| Git · `evidence/` | Paquetes y manifiestos oficiales RC1, proyecciones e índice ORBIT-A, entradas congeladas, procedencia y controles compactos. |
| `workspace/` | Área local ignorada para ejecutar, guardar publicaciones y montar el paquete compacto de análisis. |
| `D:\PROYECTOS\TFI-DTN\resultados-rc1-orbita\` | Carpeta local de consulta consolidada. Reúne paquetes RC1, publicación primaria ORBIT-A, trazas, controles y figuras del TFI. La autoridad de cada archivo proviene de la publicación y su procedencia. |
| `D:\PROYECTOS\TFI-DTN\backup\` | Destino oficial de respaldos. El respaldo científico conserva `compact/`, `raw/` y su registro de verificación. |

Los tres [brutos ORBIT-A](../evidence/orbit-a/RAW_ARTIFACTS.md) se distribuyen fuera de Git. Para auditar la publicación completa con el verificador del banco, montá un directorio de consulta con el índice final y los tres brutos juntos en solo lectura. Para revisar su integridad por separado, cotejá el SHA-256 de cada bruto con el registro acreditado.

<a id="preparar-explorer"></a>

## Preparar Explorer desde un clon

Obtené una copia verificada del paquete compacto del TFI. El montaje predeterminado espera su contenido en `workspace/final-scientific-evidence/`, con los subdirectorios `alessi-rc1/` y `orbit-a/`. Podés obtenerlo del directorio `compact/` del respaldo, o indicar otro directorio con la misma estructura mediante `DTN_EVIDENCE_DIR`. Conservá su `manifest.json`, las sumas de verificación y la estructura original. El índice que consume Explorer está en `orbit-a/publicacion/bank-index.json` dentro de ese paquete.

Los brutos externos se usan para la auditoría completa. El montaje de [Explorer](../explorer/README.md) y la lectura de las figuras académicas usan el paquete compacto.
