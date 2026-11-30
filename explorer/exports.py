"""Serialización de las filas visibles con unidades y referencias a sus fuentes."""

import csv
import io
import json

from evidence import SCENARIOS

DERIVED_METRICS = {"B", "M", "U", "P/G", "C/G", "fracción_pct", "ahorro_pct", "duración_s", "capacidad_B"}


def unit(key):
    if key.startswith("Δ ") and ("P/G" in key or "C/G" in key):
        return "pp"
    if key.endswith(("_s", "_at_sim")) or "(s)" in key:
        return "s"
    if key in {"P/G", "C/G", "fracción_pct", "ahorro_pct"}:
        return "%"
    if key.endswith("_B") or key.startswith("bytes_"):
        return "B"
    if key.endswith("_bps"):
        return "bit/s"
    if key in {"G", "P", "C", "B", "M", "U"}:
        return "eventos"
    if key in {"syncunits", "reintentos"}:
        return "unidades"
    return ""


def references(sources, row):
    publication = sources.get("Publicación", {})
    manifest = sources.get("Manifiesto embebido", {})
    identities = {item["label"]: item for item in sources.get("Tratamientos", [])}
    identity = identities.get(row.get("tratamiento"), {})
    if row.get("origen") == "Traza":
        path, digest = identity.get("traza"), identity.get("sha256_traza_canónica_archivado")
        hash_scope = "flujo descomprimido"
    else:
        artifact = publication or sources.get("ContactPlan congelado") or sources.get("Índice final", {})
        path, digest = artifact.get("ruta"), artifact.get("sha256_archivado", artifact.get("sha256"))
        hash_scope = "archivo"
    configuration = sources.get("Configuración congelada", {})
    return {
        "campaña_id": manifest.get("campaign_id"), "campaña_identidad": manifest.get("campaign_identity"),
        "configuración_id": identity.get("configuration_hash", configuration.get("sha256")),
        "fuente": path, "sha256": digest, "alcance_sha256": hash_scope,
    }


def evidence_csv(rows, columns, family, sources_by_scenario):
    """Un registro por valor para mantener la unidad junto a cada métrica."""
    stream = io.StringIO(newline="")
    fields = ("escenario", "escenario_id", "campaña_id", "campaña_identidad", "experimento",
              "tratamiento", "contacto", "hito", "métrica", "unidad", "valor", "origen", "configuración_id",
              "fuente", "sha256", "alcance_sha256", "fuentes_relacionadas")
    writer = csv.DictWriter(stream, fieldnames=fields)
    writer.writeheader()
    for row in rows:
        scenario = row.get("escenario") or next(iter(sources_by_scenario))
        sources = sources_by_scenario[scenario]
        ref = references(sources, row)
        for key, label in columns.items():
            if key in {"escenario", "tratamiento", "contacto", "hito"}:
                continue
            related = row.get("fuentes_por_métrica", {}).get(key, row.get("fuentes_relacionadas", {}))
            value = row.get(key)
            metric = row.get("métrica", label)
            origin = row.get("origen_por_métrica", {}).get(key)
            if origin is None:
                if value is None:
                    origin = "Sin evidencia"
                elif key in DERIVED_METRICS or metric.startswith("Δ "):
                    origin = "Derivado"
                else:
                    default = "ContactPlan" if family == "ContactPlan" else "Manifiesto"
                    origin = row.get("origen", default)
            writer.writerow({
                "escenario": scenario, "escenario_id": sources.get("escenario_id", SCENARIOS.get(scenario)),
                "experimento": family, "tratamiento": row.get("tratamiento"), "contacto": row.get("contacto"),
                "hito": row.get("hito"), "métrica": metric, "unidad": row.get("unidad", unit(key)),
                "valor": value, "origen": origin,
                "fuentes_relacionadas": json.dumps(related, ensure_ascii=False) if related else "",
                **ref,
            })
    return stream.getvalue().encode("utf-8-sig")
