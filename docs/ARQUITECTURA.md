# Arquitectura del banco

El banco simula sincronización de telemetría entre Marte, relé y Tierra. El **ContactPlan pertenece al escenario**. E1, E2 y E3 son protocolos reutilizables que preparan tratamientos sobre ese escenario.

```text
ExperimentBankDocument + ContactPlanDefinition
    → cargador y adaptación del escenario
    → Scenario y ContactPlan de ejecución
    → CampaignSpec y especificaciones por tratamiento
    → SimulationStack / SimulationEngine
    → ScientificRunResult
    → CampaignManifest / BankRunIndex
```

## Entrada y ejecución

1. [El cargador](../backend/experiments/experiment_campaign_loader.py) valida el JSON del banco, resuelve la ruta del plan y lee un `ContactPlanDefinition`. En una publicación indexada registra la huella de los bytes de entrada.
2. [El adaptador](../backend/experiments/scenario_adapter.py) lleva los contactos a un `Scenario`, que incluye identidad y horizonte. El [`ContactPlan` de ejecución](../backend/core/contact/plan.py) contiene las ventanas dirigidas que utilizan el motor y el transporte. La definición documental también conserva identificador, nodos y procedencia.
3. [El banco experimental](../backend/experiments/experiment_bank.py) construye un `CampaignSpec` por protocolo, con tratamientos ordenados. Cada tratamiento fija estrategia, carga, semilla, política de recuperación y condiciones de fallo y parada. E1 cambia la agrupación, E2 la presión nominal y E3 la política frente a una pérdida dirigida.
4. [`SimulationStack`](../backend/core/runtime/stack.py) conecta los nodos, los repositorios de aplicación, la sincronización, la recuperación y el transporte emulado. [`SimulationEngine`](../backend/core/simulation/engine.py) procesa acciones en tiempo simulado a través del scheduler.
5. [`ScientificRunResult`](../backend/experiments/result.py) contiene el resultado de una corrida. [`CampaignManifest`](../backend/experiments/manifest.py) registra las especificaciones, identidades, estados y métricas. [`BankRunIndex`](../backend/experiments/experiment_bank_run_index.py) documenta el progreso de publicación y vincula archivos con tamaños y hashes.

Las ventanas son semiabiertas, `[inicio, fin)`. Cada dirección tiene su propia oportunidad. El transporte usa la duración, la tasa y el retardo declarados para el contacto.

## Estado de aplicación

**Persistencia** es la durabilidad lógica que representa el repositorio de Tierra. **Confirmación** es el conocimiento que adquiere la aplicación en Marte al procesar un ACK de aplicación. La vuelta requiere sus propias ventanas. Por eso puede haber persistencia terrestre con confirmación pendiente.

El emisor puede reintentar por temporizador y el receptor puede solicitar reparación al detectar huecos. La reparación recupera el evento en el extremo terrestre. La confirmación se registra cuando Marte llega a conocer esa persistencia.

## Determinismo y límites

El perfil de generación, la semilla, la configuración y el orden de acciones operan sobre tiempo simulado. El contrato reproducible se fija con la configuración científica completa y la composición efectiva del software. Los tiempos de cómputo del host y la procedencia documental se interpretan aparte de las métricas del experimento.

**SyncUnit ≠ Bundle** y **ApplicationAck ≠ BPv7 status report**. El banco modela la aplicación y su transporte emulado. BPv7, LTP, CGR e ION quedan fuera de su alcance. También quedan fuera el BER, la modulación y codificación, el link budget y la propagación orbital de alta fidelidad. [CPD](CPD.md) es una fuente externa de ventanas. [Explorer](../explorer/README.md) consume evidencia ya publicada.
