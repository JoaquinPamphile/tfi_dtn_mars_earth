# Explorador experimental DTN-native

## Arranque

Desde la raíz del repositorio, con Docker Desktop iniciado, ejecutá el comando de Compose.

```powershell
docker compose -f docker-compose.explorer.yml up --build --wait explorer
```

Abrí [http://localhost:8501](http://localhost:8501) y elegí **Alessi** u **ORBIT-A** en la barra lateral. Compose monta la [evidencia compacta del repositorio](../evidence/README.md) desde `evidence/` en `/evidence` en modo de solo lectura.

## Evidencia

El [catálogo](catalog.json) fija los directorios, las identidades de escenario y los UUID de campaña admitidos. Cada escenario tiene **20 tratamientos académicos** (4 de E1, 12 de E2 y 4 de E3).

**Alessi RC1.** Explorer lee los paquetes oficiales `official/<familia>/<UUID>.json`, sus manifiestos `manifests/<UUID>.json` y la identidad de la release en `validation/rc1-inventory.json`. El ContactPlan proviene de la especificación científica RC1.

| Protocolo | UUID de campaña |
| --- | --- |
| E1 | `efe47dd9-61f4-50d5-a2ba-11144c800493` |
| E2 | `d66bf23b-6392-5e01-b9c5-c0531c098d9d` |
| E3 | `b0228a7c-cd9a-515a-b799-96aaed75841a` |

**ORBIT-A.** Bajo `orbit-a/`, Explorer lee la campaña final `orbit-a-scientific` mediante `bank-index.json`, `index-closure.json`, `bank-index-verification.json` y las proyecciones `science-e1.json`, `science-e2.json` y `science-e3.json`. El plan `cpd-orbit-a-fcp-rx-e847f046` y su configuración congelada se leen desde `inputs/contact-plan.json` e `inputs/bank-v2.json`.

## Vistas académicas

- **Resumen** muestra la identidad del escenario, los protocolos disponibles, sus tratamientos y la procedencia.
- **ContactPlans** muestra 32 contactos dirigidos de Alessi y 16 de ORBIT-A. Activá **Superponer ambos planes** para comparar las ventanas por enlace.
- **E1 · Agrupamiento** compara estrategias por SyncUnits creadas, tráfico de aplicación, frescura en Tierra (p50 y p95), persistencia, confirmación e instante simulado de convergencia. El ahorro de bytes usa la estrategia Individual del mismo escenario como referencia.
- **E2 · Carga** muestra persistencia y confirmación respecto de los eventos generados, además del desglose de pendientes. La fracción relaciona el volumen nominal con estrategia Individual y la capacidad nominal de referencia Marte → Relé. Una misma fracción puede representar cantidades absolutas distintas entre planes.
- **E3 · Recuperación** muestra, cuando están publicados, la pérdida, la detección del hueco, el disparador, la persistencia recuperada en Tierra, la confirmación en Marte y el estado final. Separa los reintentos de toda la corrida de los envíos del episodio y muestra los bytes de ACK por enlace. La generación determinista se etiqueta como reconstrucción. El fin de ejecución y el horizonte configurado se distinguen en la cronología.
- **Comparar** alinea E1 por estrategia, E2 por fracción y estrategia, y E3 por tratamiento.

### Cómo leer G, P y C

| Símbolo | Significado al cierre |
| --- | --- |
| G | Eventos generados |
| P | Eventos únicos persistidos en Tierra |
| C | Eventos cuya confirmación conoce Marte |
| M = G − P | Eventos sin persistencia en Tierra |
| U = P − C | Eventos persistidos en Tierra cuya confirmación Marte aún desconoce |
| B = G − C = M + U | Eventos pendientes de confirmación en Marte |

**Tierra posee ≠ Marte conoce.** P/G y C/G expresan ambas proporciones sobre el mismo total G.

## Procedencia y alcance

Las tablas exportables incluyen un CSV con un registro por valor y su unidad cuando corresponde. El CSV identifica el escenario, el protocolo y, cuando aplica, la campaña, el tratamiento y su configuración. Incluye la ruta en el contenedor y el SHA-256 del archivo compacto consultado. Las diferencias entre escenarios incluyen ambas referencias. Para acompañar un PNG del gráfico, descargá la ficha JSON de **Procedencia y huellas**.

Explorer analiza y visualiza resultados archivados con acceso de solo lectura. Los manifiestos siguen siendo la fuente científica. La ejecución de campañas, la implementación de BPv7, LTP o CGR y la inferencia estadística quedan fuera de su alcance. Las comparaciones son deterministas y corresponden a las condiciones archivadas de cada escenario.

## Validación

Con el servicio iniciado, ejecutá la suite de **9 tests**.

```powershell
docker compose -f docker-compose.explorer.yml exec -T explorer python -m unittest -v test_explorer
```

Para cerrar el servicio, ejecutá `docker compose -f docker-compose.explorer.yml down`.
