# Evidencia científica del TFI

El conjunto académico reúne dos escenarios, cada uno con **20 tratamientos**.

| Escenario | E1 | E2 | E3 | Evidencia |
| --- | ---: | ---: | ---: | --- |
| Alessi RC1 | 4 | 12 | 4 | Paquetes oficiales y manifiestos RC1 de este directorio |
| ORBIT-A | 4 | 12 | 4 | [Índice, proyecciones y entradas de la campaña final](orbit-a/README.md) |

## Alessi RC1

Referencia científica canónica de Alessi. Release `v1.0.0-rc1`, revisión fuente `86597493672d2ebd445993999e1940b5471222b2`.

| Protocolo | UUID de campaña | Paquete oficial | Manifiesto |
| --- | --- | --- | --- |
| E1 | `efe47dd9-61f4-50d5-a2ba-11144c800493` | [E1](official/e1/efe47dd9-61f4-50d5-a2ba-11144c800493.json) | [E1](manifests/efe47dd9-61f4-50d5-a2ba-11144c800493.json) |
| E2 | `d66bf23b-6392-5e01-b9c5-c0531c098d9d` | [E2](official/e2/d66bf23b-6392-5e01-b9c5-c0531c098d9d.json) | [E2](manifests/d66bf23b-6392-5e01-b9c5-c0531c098d9d.json) |
| E3 | `b0228a7c-cd9a-515a-b799-96aaed75841a` | [E3](official/e3/b0228a7c-cd9a-515a-b799-96aaed75841a.json) | [E3](manifests/b0228a7c-cd9a-515a-b799-96aaed75841a.json) |

El ContactPlan científico de Alessi se consulta en `campaign_manifest.runs[].manifest.specification.scenario.contacts`. La especificación embebida conserva el plan y los parámetros ejecutados por tratamiento. El [manifiesto de sensibilidad E3](manifests/05409804-725d-5f2d-9994-bac39ea41974.json) se conserva por compatibilidad histórica y queda fuera del conjunto académico.

## ORBIT-A

La campaña final `orbit-a-scientific` usa el ContactPlan `cpd-orbit-a-fcp-rx-e847f046`. El [índice final](orbit-a/bank-index.json) registra identidades, tratamientos y huellas. Las proyecciones compactas contienen los manifiestos y las métricas publicadas. Los [tres resultados primarios](orbit-a/RAW_ARTIFACTS.md) se distribuyen fuera de Git y se verifican por SHA-256.

## Continuidad científica

Los [controles de validación](validation/README.md) acreditan que la composición efectiva utilizada para ORBIT-A reprodujo Alessi RC1 en E1, E2 y E3. Se presentan como controles de continuidad.
