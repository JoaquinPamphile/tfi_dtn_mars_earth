# Explorador experimental DTN-native V2

Abrí una terminal en la raíz del repositorio con Docker Desktop iniciado.

```powershell
docker compose -f docker-compose.explorer.yml up --build --wait explorer
```

Abrí [http://localhost:8501](http://localhost:8501). Elegí **Alessi** u **ORBIT-A** en la barra lateral. Para comparar ventanas, activá **Superponer ambos planes** en ContactPlans. Para comparar tratamientos alineados, usá **Comparar** y elegí el protocolo.

`--wait` espera a que el servicio web responda. La disponibilidad de los artefactos se comprueba al abrir cada vista.

En **E3 · Recuperación**, elegí A–D. La escala común muestra los cuatro enlaces, los hitos del evento dirigido y el horizonte configurado. Podés ocultar las ventanas o acercar el intervalo al episodio. El **fin de ejecución** proviene de la métrica `time_sim` y puede preceder al horizonte. Las marcas llenas corresponden a registros de traza y las abiertas a valores de manifiesto o reconstrucciones. Los hitos sin instante respaldado figuran en la tabla sin posición temporal. El gráfico muestra ventanas planificadas. El orden relativo entre un hito y una ventana describe el calendario y la verificación de un ACK requiere los registros de retorno correspondientes.

### Trazabilidad del ACK

El panel de E3 usa el `event_id` dirigido para localizar ingestas de Tierra y registros `MARS_EVENT_CONFIRMED`. Este último registra la aplicación del ACK en Marte con `ack_id` y la identidad de su SyncUnit. La traza también emite `CONFIRMED` para el mismo hecho. El panel cuenta solamente `MARS_EVENT_CONFIRMED` y permite elegir entre recepciones distintas, como en Alessi B.

En estrategia Individual, cuando la identidad nativa del ACK coincide exactamente con una única ingesta registrada, el panel identifica ese vínculo como reconstruido. La traza científica omite `APPLICATION_ACK_GENERATED` y los registros de transmisión completa con sus `transmission_id` y `contact_id`. Por eso quedan indeterminados los instantes de transmisión y las ventanas de cada ACK. Los bytes por salto son sumas publicadas del episodio, separadas de los registros individuales. Por ejemplo, ORBIT-A D tiene 323 B contabilizados en Tierra → Relé y 0 B en Relé → Marte, con persistencia terrestre observada y sin confirmación registrada para el evento.

El selector de Alessi B distingue la ingesta de persistencia de la ingesta duplicada. Los reintentos de toda la corrida incluyen eventos ajenos al episodio. El bloque del evento dirigido muestra por separado los reintentos del emisor y los envíos de reparación del receptor publicados por el manifiesto.

### Lectura de resultados

**E3 · Sensibilidad** usa el manifiesto propio de la sensibilidad de Alessi. Filtrá las secuencias y compará ambas políticas. Las diferencias son receptor menos emisor en segundos. Los bytes corresponden al tráfico de recuperación contabilizado por episodio. ORBIT-A muestra el estado sin publicación para esta familia.

En **E1** el ahorro relativo usa los bytes de red del brazo Individual del mismo escenario como referencia. En **E2**, **Desglose de B** separa M, los eventos sin persistencia terrestre, de U, los persistidos en Tierra cuya confirmación Marte aún desconoce. En **ContactPlans**, la tabla compacta puede ampliarse horizontalmente y mantiene fijos el escenario y el enlace. El CSV conserva todas las columnas.
El servicio solo se publica en la interfaz local. Monta la publicación integral de `workspace/runs/alessi-orbit-a-integral-20261122` como solo lectura. Si moviste la publicación a otro directorio, establecé `DTN_EVIDENCE_DIR` en la terminal antes de iniciar Compose. Ese directorio debe contener `inputs/`, `alessi/` y `orbit-a/` con la estructura archivada.

```powershell
docker compose -f docker-compose.explorer.yml exec -T explorer python -m unittest -v test_explorer
docker compose -f docker-compose.explorer.yml down
```

## De dónde salen los datos

La configuración de trabajo de Alessi está en `configs/experiments/alessi-bank-v2.json` y su plan en `configs/contact-plans/alessi-baseline.json`. La aplicación usa las copias congeladas enlazadas por cada índice integral. El índice de Alessi remite a `inputs/alessi/configs/` y el de ORBIT-A a `inputs/orbit-a/`, donde se encuentran `bank-v2.json` y `contact-plan.json`.

| Evidencia | Lectura del explorador |
| --- | --- |
| `publicacion/bank-index.json` y cierre archivado | Valida el esquema del índice con el lector V2 y coteja la identidad, la completitud y el inventario documental con los informes archivados. |
| Configuración y ContactPlan congelados | Coteja el SHA-256 con el índice y reutiliza el lector y las huellas del plan del banco. |
| `publicacion/e1.json`, `e2.json`, `e3.json` | Lee el encabezado hasta `run_results`, coteja su manifiesto con `science-*.json` y lo cruza con las identidades de tratamiento del índice. Las métricas provienen del manifiesto publicado. |
| Trazas gzip de E3 y sensibilidad | Lee la traza en flujo, comprueba la huella canónica descomprimida y busca hitos del evento dirigido. Incluye envíos de reintento y reparación, y conserva el cierre cuando aparece en la traza. La detección sin un `GAP_OBSERVED` correspondiente queda marcada como inferida. |

La generación individual se toma de la traza cuando existe. Si la traza científica omite ese registro, el adaptador reutiliza el perfil determinista del manifiesto y presenta la reconstrucción solo cuando el identificador calculado coincide con el del episodio. La configuración del horizonte viene de la especificación de la corrida incluida en el manifiesto.

Los datos derivados para la interfaz incluyen capacidad por ventana, P/G y C/G expresados en porcentaje, particiones de entrega y deltas. Los paneles de procedencia muestran rutas, identidades y huellas. La caché en memoria dura hasta diez minutos y se puede limpiar con **Volver a leer evidencia**.

## Exportaciones y catálogo

**Descargar CSV con procedencia** exporta las filas del filtro activo, en formato largo UTF‑8 y con una unidad por valor. Incluye escenario, identidad de campaña y de configuración cuando corresponden, experimento, tratamiento, origen y SHA-256. Las diferencias que combinan dos tratamientos o planes llevan las dos referencias en `fuentes_relacionadas`. Los hitos directos identifican la huella del flujo descomprimido. La cámara de Plotly exporta PNG en el navegador. Guardá junto al PNG la ficha JSON del panel **Procedencia y huellas**.

La columna `origen` identifica el tipo de dato. Un vínculo reconstruido puede apuntar a una traza que aporta los registros usados para cotejarlo. Si una traza falta o su huella difiere, la vista muestra el error y conserva los tiempos publicados como datos del manifiesto.

`catalog.json` registra las publicaciones admitidas y sus contrastes científicos. Para incorporar otra, agregá una entrada con directorio relativo y compuerta de verificación. La publicación debe conservar el contrato integral V2, el cierre documental, el contraste científico y las proyecciones auditadas. El adaptador obtiene del índice las familias y los tratamientos disponibles. Las vistas muestran las ausencias de cobertura y conservan vacías las métricas opcionales.

## Alcance y validación

- El adaptador trabaja con la estructura y formato de la publicación integral. La verificación histórica de los cuerpos completos se muestra con el SHA-256 archivado. La aplicación comprueba tamaños, encabezados, identidades y los archivos pequeños usados en cada vista.
- El gráfico distingue el calendario planificado del fin de ejecución. La atribución de un ACK individual a una ventana requeriría incorporar sus registros de transporte.
- Los paneles de E1 muestran frescura en Tierra y el instante absoluto de convergencia. E2 compara presión nominal relativa sobre el primer salto, con volúmenes absolutos diferentes. E3 separa persistencia de conocimiento del ACK en Marte.
- Los resultados corresponden a las condiciones archivadas de cada campaña. Diferencias de calendario, duración y tasa pueden coexistir entre escenarios.

La inspección de las cuatro trazas E3 B/D archivadas deja los saltos individuales y sus ventanas fuera de la trazabilidad demostrable. El panel de procedencia distingue la huella de la traza descomprimida del SHA-256 archivado de la publicación con el manifiesto.
