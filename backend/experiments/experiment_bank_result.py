"""Documentos autocontenidos de los resultados del banco configurable.

La construcción es puramente en memoria. ``run_results`` sigue por posición
el orden de ``campaign_manifest.runs`` y conserva solamente los campos de
``ScientificRunResult`` que ese manifiesto no serializa. E3 usa la forma
de E1: la capacidad nominal de E2 no entra en ese documento.
"""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

from experiments.campaign import (
    CampaignResult,
    CampaignSpec,
    present_result_spec_differences,
)
from experiments.canonical import jsonable
from experiments.publication import write_exclusive_canonical_json
from experiments.contact_plan import (
    contact_plan_definition_fingerprint,
    contact_plan_fingerprint,
)
from experiments.experiment_bank import (
    ResolvedCampaign,
    ResolvedE1Campaign,
    ResolvedE2Campaign,
    ResolvedE3Campaign,
    ResolvedE3SensitivityCampaign,
)
from experiments.manifest import campaign_manifest
from experiments.offered_load import ReferenceCapacity
from experiments.result import ScientificRunResult
from experiments.software_provenance import SoftwareProvenance, current_provenance

BANK_RESULT_SCHEMA_VERSION = 1
E1_CONFIGURABLE_BANK_RESULT = "e1_configurable_bank_result"
E2_CONFIGURABLE_BANK_RESULT = "e2_configurable_bank_result"
E3_CONFIGURABLE_BANK_RESULT = "e3_configurable_bank_result"
E3_SENSITIVITY_CONFIGURABLE_BANK_RESULT = "e3_sensitivity_configurable_bank_result"


def build_e1_bank_result(
    resolved: ResolvedE1Campaign,
    result: CampaignResult,
    provenance: SoftwareProvenance | None = None,
) -> dict[str, Any]:
    """Combina la entrada resuelta y su resultado sin ejecutar ni leer archivos.

    Materializar el manifiesto conserva su coste existente: calcula el hash de
    configuración y la huella del dataset esperado de cada corrida. Esta última
    puede generar en memoria todos los eventos esperados cuando aún no está en
    la caché de fingerprints.
    """
    if not isinstance(resolved, ResolvedE1Campaign):
        raise TypeError("resolved debe ser un ResolvedE1Campaign")
    return _build_bank_result(resolved, result, provenance, E1_CONFIGURABLE_BANK_RESULT)


def build_e2_bank_result(
    resolved: ResolvedE2Campaign,
    result: CampaignResult,
    provenance: SoftwareProvenance | None = None,
) -> dict[str, Any]:
    """Combina la campaña E2 resuelta y su resultado, sin ejecutar ni leer archivos.

    ``reference_capacity`` es la capacidad nominal ya resuelta Marte → relé:
    escenario, intervalo, bytes serializables y contactos que aportan. Se
    copia tal como quedó en la resolución. No se recalcula, no sale de un
    formateador y no se sustituye por una constante. No es capacidad extremo
    a extremo, utilización realizada ni garantía de entrega.

    Las fracciones, los conteos y las tasas quedan en las especificaciones
    del manifiesto. Las métricas tienen ahí su única copia. ``run_results``
    conserva los eventos observados y los demás campos de
    ``ScientificRunResult`` que el manifiesto no serializa. Un resultado
    parcial no tiene que cubrir el dataset esperado. No se exige
    convergencia, backlog cero ni motor COMPLETED.

    Cada pareja Individual/Batch puede compartir dataset. Cargas distintas
    pueden materializar datasets distintos.

    El manifiesto ya calcula el hash de configuración y la huella del
    dataset esperado de cada corrida. Esa huella puede generar en memoria
    los eventos esperados cuando aún no están en la caché, una vez por
    workload. El coste adicional son las dos huellas del plan de contacto
    y la serialización del documento, incluidos los eventos observados.
    Copiar la capacidad no genera eventos ni abre el archivo del plan.
    """
    if not isinstance(resolved, ResolvedE2Campaign):
        raise TypeError("resolved debe ser un ResolvedE2Campaign")
    return _build_bank_result(resolved, result, provenance, E2_CONFIGURABLE_BANK_RESULT)


def build_e3_bank_result(
    resolved: ResolvedE3Campaign,
    result: CampaignResult,
    provenance: SoftwareProvenance | None = None,
) -> dict[str, Any]:
    """Combina la campaña E3 resuelta y su resultado, sin ejecutar ni leer archivos.

    El documento sigue la forma de E1. No lleva ``reference_capacity``.
    Las políticas, los timeouts y los fallos configurados quedan en las
    especificaciones del manifiesto. Las métricas y los episodios
    observados quedan en ``manifest.metrics``, que ya los anida en
    ``recovery``. ``run_results`` conserva los eventos y los demás campos
    de ``ScientificRunResult`` que el manifiesto no serializa.

    La correspondencia es la de ``campaign_manifest`` y
    ``_require_completed_results_match_specs``: identidad de campaña,
    cantidad, índices, rótulos y orden, y después los identificadores y
    parámetros que cada resultado presente guarda, contra su propia spec.
    El nombre histórico de ese helper habla de corrida terminada porque
    ``result`` no es ``None``. No consulta ``engine_status``. Una corrida
    sin resultado conserva el terminal con su error y ``result`` null.

    Esa comparación alcanza los campos que ``ScientificRunResult``
    conserva: escenario, workload, semilla, identidades, estrategia, lote,
    parada, horizonte, política de recuperación y fracción de carga. No
    alcanza el plan de fallos, el timeout de ACK, el timeout de
    GapRequest, la traza, el estado del motor, las métricas ni los
    episodios, porque el resultado no los guarda como campos contrastables
    con la spec. Esos datos entran por la spec del manifiesto o, si fueron
    observados, por ``metrics``.

    El constructor guarda lo observado. No exige convergencia, backlog
    cero, entrega o confirmación completas, dataset observado completo,
    activación de la pérdida, un episodio en B o D, ni ausencia de
    episodios en A o C. No evalúa, no compara celdas, no arma rankings y
    no declara equivalencia con RC1.

    El manifiesto calcula el hash de configuración de cada corrida y la
    huella del dataset esperado. Las cuatro celdas comparten workload, así
    que esa huella materializa los eventos esperados en memoria una sola
    vez por dataset cuando todavía no están en la caché. El coste adicional
    son las dos huellas del plan ya resuelto y la serialización del
    documento, incluidos los eventos observados. No abre
    ``contact_plan_file``, no ejecuta el motor y no recalcula resultados.
    """
    if not isinstance(resolved, ResolvedE3Campaign):
        raise TypeError("resolved debe ser un ResolvedE3Campaign")
    return _build_bank_result(resolved, result, provenance, E3_CONFIGURABLE_BANK_RESULT)


def build_e3_sensitivity_bank_result(
    resolved: ResolvedE3SensitivityCampaign,
    result: CampaignResult,
    provenance: SoftwareProvenance | None = None,
) -> dict[str, Any]:
    """Combina la sensibilidad resuelta y su resultado, sin ejecutar ni leer archivos.

    Reutiliza la estructura de E3. Las métricas y los episodios quedan en
    el manifiesto. No llama al evaluador histórico, no arma rankings y no
    exige un episodio, recuperación completa ni motor COMPLETED.
    """
    if not isinstance(resolved, ResolvedE3SensitivityCampaign):
        raise TypeError("resolved debe ser un ResolvedE3SensitivityCampaign")
    return _build_bank_result(resolved, result, provenance, E3_SENSITIVITY_CONFIGURABLE_BANK_RESULT)


def write_e1_bank_result(path: Path, document: dict[str, Any]) -> Path:
    """Publica un documento E1 nuevo sin reemplazar ninguna entrada existente.

    Acepta solamente ``e1_configurable_bank_result``.
    """
    return _publish_bank_result(path, document, E1_CONFIGURABLE_BANK_RESULT)


def write_e2_bank_result(path: Path, document: dict[str, Any]) -> Path:
    """Publica un documento E2 ya construido sin reemplazar ninguna entrada existente.

    Acepta solamente ``e2_configurable_bank_result``. Un resultado E1 se
    rechaza antes de crear archivos. No vuelve a validar campañas, capacidad,
    datasets ni métricas.
    """
    return _publish_bank_result(path, document, E2_CONFIGURABLE_BANK_RESULT)


def write_e3_bank_result(path: Path, document: dict[str, Any]) -> Path:
    """Publica un documento E3 ya construido sin reemplazar ninguna entrada existente.

    Acepta la versión 1 y solamente ``e3_configurable_bank_result``. Un
    resultado E1 o E2 se rechaza antes de crear archivos. No vuelve a
    validar la campaña, sus episodios ni su correspondencia científica.
    """
    return _publish_bank_result(path, document, E3_CONFIGURABLE_BANK_RESULT)


def write_e3_sensitivity_bank_result(path: Path, document: dict[str, Any]) -> Path:
    """Publica sensibilidad ya construida sin reemplazar un archivo existente.

    Acepta la versión 1 y solamente ``e3_sensitivity_configurable_bank_result``.
    Un resultado E1, E2 o E3 se rechaza antes de crear archivos. No amplía
    los marcadores de esos escritores.
    """
    return _publish_bank_result(
        path,
        document,
        E3_SENSITIVITY_CONFIGURABLE_BANK_RESULT,
    )


def _publish_bank_result(
    path: Path,
    document: dict[str, Any],
    artifact_type: str,
) -> Path:
    """Comprueba el marcador del banco y publica con creación exclusiva.

    ``jsonable`` recorre el árbol y rechaza tipos ajenos al contrato y
    flotantes no finitos antes de crear el temporal. No construye el texto.
    El marcador y la versión se comprueban después, también antes del
    temporal, sobre el documento original. La escritura es
    ``write_exclusive_canonical_json``; E1, E2 y E3 no aceptan otro marcador.

    El texto lo emite ``json.JSONEncoder.iterencode`` con las opciones de
    ``canonical_json_text``: ``sort_keys=True``, ``indent=2``,
    ``ensure_ascii=True`` y ``allow_nan=False``. Esas opciones se repiten
    aquí para no tocar el serializador histórico. Cada fragmento se escribe
    al temporal y el salto de línea final va aparte. El enlace se hace
    recién cuando el temporal está cerrado.

    Si el codificador o la escritura fallan, el destino no se publica y el
    temporal se elimina. El enlace duro publica el inode con creación
    exclusiva: si ``path`` ya existe, ``os.link`` falla y el destino queda
    intacto. El temporal se elimina al terminar, también si el enlace falla.
    No hay ``os.replace`` ni fallback para filesystems sin enlaces duros, ni
    se crean directorios padre. No promete durabilidad ante un corte de
    energía ni limpieza si el proceso termina de golpe.
    """
    if not isinstance(path, Path):
        raise TypeError("path debe ser un Path")
    if not isinstance(document, dict):
        raise TypeError("document debe ser un dict")

    serialized = jsonable(document)
    if document.get("artifact_type") != artifact_type:
        bank = {
            E1_CONFIGURABLE_BANK_RESULT: "E1",
            E2_CONFIGURABLE_BANK_RESULT: "E2",
            E3_CONFIGURABLE_BANK_RESULT: "E3",
            E3_SENSITIVITY_CONFIGURABLE_BANK_RESULT: "sensibilidad de E3",
        }[artifact_type]
        raise ValueError(
            f"artifact_type no corresponde a un resultado del banco {bank}"
        )
    version = document.get("bank_result_schema_version")
    if isinstance(version, bool) or version != BANK_RESULT_SCHEMA_VERSION:
        raise ValueError(
            "bank_result_schema_version no soportada: "
            f"se requiere {BANK_RESULT_SCHEMA_VERSION}"
        )
    return write_exclusive_canonical_json(path, serialized)


def _build_bank_result(
    resolved: ResolvedCampaign,
    result: CampaignResult,
    provenance: SoftwareProvenance | None,
    artifact_type: str,
) -> dict[str, Any]:
    """Construye un artefacto completo; los adaptadores tipados fijan su marcador.

    Una sola procedencia y un solo manifiesto por documento. La capacidad E2
    se copia de la resolución; no se recalcula. Los resultados parciales son
    válidos: resultado presente no significa motor COMPLETED ni convergencia.
    """
    if not isinstance(result, CampaignResult):
        raise TypeError("result debe ser un CampaignResult")
    if provenance is not None and not isinstance(provenance, SoftwareProvenance):
        raise TypeError("provenance debe ser una SoftwareProvenance")

    observed = current_provenance() if provenance is None else provenance
    manifest = campaign_manifest(resolved.campaign, result, provenance=observed).to_dict()
    _require_completed_results_match_specs(resolved.campaign, result)
    serialized = bank_result_metadata(resolved, manifest, observed, artifact_type)
    serialized["run_results"] = [
        {"result": None if run.result is None else _result_remainder(run.result)}
        for run in result.runs
    ]
    return serialized


def bank_result_metadata(resolved, manifest, observed, artifact_type) -> dict[str, Any]:
    """Encabezado común, independiente de dónde se retienen los resultados."""
    configuration = resolved.bank_document.model_dump(mode="json")
    reference_capacity = (
        _nominal_mars_to_relay_capacity(resolved.reference_capacity)
        if isinstance(resolved, ResolvedE2Campaign) else None
    )
    definition = resolved.contact_plan_definition
    document: dict[str, Any] = {
        "bank_result_schema_version": BANK_RESULT_SCHEMA_VERSION,
        "artifact_type": artifact_type,
        "configuration": configuration,
        "contact_plan_definition": definition.model_dump(mode="json"),
        "contact_plan_fingerprint": contact_plan_fingerprint(definition),
        "contact_plan_definition_fingerprint": contact_plan_definition_fingerprint(definition),
    }
    if reference_capacity is not None:
        document["reference_capacity"] = reference_capacity
    document["software_provenance"] = {
        "software_version": observed.software_version,
        "source_revision": observed.source_revision,
        "source_state": observed.source_state,
    }
    document["campaign_manifest"] = manifest
    serialized = jsonable(document)
    if not isinstance(serialized, dict):
        raise RuntimeError("el resultado del banco debe ser un objeto JSON")
    return serialized

def _nominal_mars_to_relay_capacity(capacity: ReferenceCapacity) -> dict[str, Any]:
    """Copia la capacidad nominal Marte → relé ya resuelta.

    No vuelve a sumar contactos ni lee un formateador. El valor es el
    efectivo de la resolución: bytes serializables sobre el intervalo, no
    una constante ni la utilización realizada.
    """
    if not isinstance(capacity, ReferenceCapacity):
        raise TypeError("reference_capacity debe ser una ReferenceCapacity")
    return {
        "scenario_id": capacity.scenario_id,
        "interval_start_sim": capacity.interval_start_sim,
        "interval_end_sim": capacity.interval_end_sim,
        "serialized_capacity_bytes": capacity.serialized_capacity_bytes,
        "contact_count": capacity.contact_count,
    }


def _require_completed_results_match_specs(
    campaign: CampaignSpec,
    result: CampaignResult,
) -> None:
    """Verifica los vínculos que existen en una corrida terminada.

    Los vínculos de campaña, cantidad, índice y rótulo ya fueron verificados por
    ``campaign_manifest``. Una corrida fallida no contiene un resultado del que
    puedan contrastarse identidades; queda vinculada por esos campos. La
    comparación es contra la especificación de esa posición: no exige el
    mismo dataset entre cargas ni un motor COMPLETED.
    """
    for planned, finished in zip(campaign.runs, result.runs, strict=True):
        completed = finished.result
        if completed is None:
            continue
        differences = present_result_spec_differences(completed, planned.spec)
        if differences:
            raise ValueError(
                "el resultado de la corrida no coincide con su especificación: "
                f"label={planned.label}, campo={differences[0][0]}"
            )


def _result_remainder(
    result: ScientificRunResult, *, include_events: bool = True,
) -> dict[str, Any]:
    """Campos JSON observados, sin retener otro árbol completo de eventos.

    Cada evento conserva la copia de dataclasses y la normalización de tipos;
    su diccionario intermedio se libera antes de procesar el siguiente.
    """
    body = {
        "offered_load_fraction": jsonable(result.offered_load_fraction),
        "simulation_time": jsonable(result.simulation_time),
    }
    if include_events:
        body["events"] = [jsonable(asdict(event)) for event in result.events]
    body.update({
        "events_persisted_earth": jsonable(result.events_persisted_earth),
        "events_confirmed_mars": jsonable(result.events_confirmed_mars),
        "trace_entry_count": jsonable(result.trace_entry_count),
    })
    return body
