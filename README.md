# Banco experimental DTN Marte–Tierra

Banco DTN-native configurable, determinista y reproducible para evaluar cómo los ContactPlans condicionan la sincronización de telemetría Marte–Relé–Tierra desde la perspectiva de la aplicación.

El modelo usa transporte emulado. BPv7, LTP, CGR e ION quedan fuera de su alcance. **SyncUnit ≠ Bundle** y **ApplicationAck ≠ BPv7 status report**.

```text
ContactPlan + configuración → Scenario → E1 / E2 / E3
    → SimulationStack / SimulationEngine → resultados
    → manifiestos e índice → análisis y Explorer
```

## Inicio rápido

Desde la raíz del repositorio, con Docker iniciado, construí la imagen e inspeccioná el ejemplo E1.

```powershell
docker compose build simulator
docker compose run --rm -T simulator inspect --config /app/configs/examples/alessi-e1-minimo.json
```

`inspect` resuelve el escenario y sus tres tratamientos sin iniciar la simulación. Para ejecutar y verificar una publicación, seguí el [manual de uso](docs/USO_BANCO.md).

## Documentación

- [Uso del banco](docs/USO_BANCO.md) · Configuración, ejecución, resultados y verificación.
- [Arquitectura](docs/ARQUITECTURA.md) · Escenario, motor y modelo de aplicación.
- [Evidencia y reproducibilidad](docs/EVIDENCIA_Y_REPRODUCIBILIDAD.md) · Identidades, controles, resultados y preparación de Explorer.
- [Importación CPD](docs/CPD.md) · Preparar otro ContactPlan a partir de un plan nativo.
- [Índice científico](evidence/README.md) · Alessi RC1 y ORBIT-A final, con 20 tratamientos cada uno.
- [Explorer](explorer/README.md) · Visualización del paquete compacto de ambos escenarios.
