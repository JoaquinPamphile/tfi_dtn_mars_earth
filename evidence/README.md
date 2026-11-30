# Índice de evidencia científica

El conjunto académico tiene dos escenarios y **40 tratamientos** en total. Cada escenario reúne 4 de E1, 12 de E2 y 4 de E3.

## Alessi RC1

Escenario `research-alessi-baseline`, ContactPlan `alessi-baseline` con 32 ventanas. La fuente primaria del plan es `campaign_manifest.runs[].manifest.specification.scenario.contacts` en los paquetes oficiales. Release `v1.0.0-rc1`, revisión `86597493672d2ebd445993999e1940b5471222b2`.

| Protocolo | UUID de campaña | Tratamientos | Fuente primaria | Orden de corridas |
| --- | --- | ---: | --- | --- |
| E1 | `efe47dd9-61f4-50d5-a2ba-11144c800493` | 4 | [Paquete E1](official/e1/efe47dd9-61f4-50d5-a2ba-11144c800493.json) | [Manifiesto E1](manifests/efe47dd9-61f4-50d5-a2ba-11144c800493.json) |
| E2 | `d66bf23b-6392-5e01-b9c5-c0531c098d9d` | 12 | [Paquete E2](official/e2/d66bf23b-6392-5e01-b9c5-c0531c098d9d.json) | [Manifiesto E2](manifests/d66bf23b-6392-5e01-b9c5-c0531c098d9d.json) |
| E3 | `b0228a7c-cd9a-515a-b799-96aaed75841a` | 4 | [Paquete E3](official/e3/b0228a7c-cd9a-515a-b799-96aaed75841a.json) | [Manifiesto E3](manifests/b0228a7c-cd9a-515a-b799-96aaed75841a.json) |

El [manifiesto de sensibilidad E3](manifests/05409804-725d-5f2d-9994-bac39ea41974.json) queda fuera del conjunto académico.

## ORBIT-A

Escenario `orbit-a-scientific`, [ContactPlan congelado](orbit-a/inputs/contact-plan.json) `cpd-orbit-a-fcp-rx-e847f046` con 16 ventanas. La [configuración ejecutada](orbit-a/inputs/bank-v2.json) conserva los parámetros del banco.

| Protocolo | UUID de campaña | Tratamientos | Proyección compacta |
| --- | --- | ---: | --- |
| E1 | `4e8a1c74-a5f3-5bcf-829c-7f702bf53fbd` | 4 | [science-e1.json](orbit-a/science-e1.json) |
| E2 | `c2ebf4fd-4ca8-521b-9116-3eb77d472aeb` | 12 | [science-e2.json](orbit-a/science-e2.json) |
| E3 | `4299b796-ae7e-5d4b-9ff2-c6bbb83f6486` | 4 | [science-e3.json](orbit-a/science-e3.json) |

El [índice final](orbit-a/bank-index.json) identifica los tratamientos y la publicación primaria. Las proyecciones incluyen manifiestos y métricas. Los tres brutos completos se distribuyen fuera de Git. Sus tamaños, UUID y SHA-256 se consultan en [RAW_ARTIFACTS.md](orbit-a/RAW_ARTIFACTS.md). El [catálogo ORBIT-A](orbit-a/README.md) reúne también el cierre, las verificaciones y las entradas CPD.

## Validación de continuidad

Los [controles Alessi → RC1](validation/README.md) acreditan que la composición efectiva de ORBIT-A reprodujo Alessi RC1 en E1, E2 y E3. RC1 sigue siendo la referencia científica de Alessi. Consultá [Evidencia y reproducibilidad](../docs/EVIDENCIA_Y_REPRODUCIBILIDAD.md) para distinguir la publicación primaria, el paquete de consulta y el respaldo.
