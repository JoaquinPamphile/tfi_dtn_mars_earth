# ORBIT-A · Campaña científica final

Escenario `orbit-a-scientific`, ContactPlan `cpd-orbit-a-fcp-rx-e847f046`.

| Protocolo | UUID de campaña | Tratamientos | Proyección |
| --- | --- | ---: | --- |
| E1 | `4e8a1c74-a5f3-5bcf-829c-7f702bf53fbd` | 4 | [science-e1.json](science-e1.json) |
| E2 | `c2ebf4fd-4ca8-521b-9116-3eb77d472aeb` | 12 | [science-e2.json](science-e2.json) |
| E3 | `4299b796-ae7e-5d4b-9ff2-c6bbb83f6486` | 4 | [science-e3.json](science-e3.json) |

El [índice](bank-index.json) registra los resultados primarios y sus huellas. El [cierre](index-closure.json) conserva los hashes de las instantáneas y la [verificación archivada](bank-index-verification.json) acredita la publicación completa. Cada proyección contiene el manifiesto y las métricas de su protocolo.

Las entradas ejecutadas son el [banco científico](inputs/bank-v2.json) y el [ContactPlan](inputs/contact-plan.json). La procedencia CPD conserva el [YAML](cpd-provenance/orbit-a-candidate.yaml), la [solicitud](cpd-provenance/import.json) y el [plan nativo](cpd-provenance/plan.json). Sus referencias de ruta originales se preservan como parte del documento acreditado.

Los [monolíticos primarios](RAW_ARTIFACTS.md) se preservan fuera de Git. Su nombre, tamaño y SHA-256 permiten comprobar cada copia. Para ejecutar el verificador documental del banco sobre ellos, colocá los tres junto a una copia del índice final.
