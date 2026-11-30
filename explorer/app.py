"""Explorador local de la evidencia experimental DTN-native V2."""

import os
import json
from html import escape
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from evidence import (CATALOG, LINKS, MILESTONES, READ_ERRORS, SCENARIOS, campaign, contact_plan,
                      family_summary, load_family, relative_byte_savings)
from exports import evidence_csv, references, unit

ROOT = Path(os.environ.get("DTN_EVIDENCE_ROOT", "/evidence"))
PAGES = ("Resumen", "ContactPlans", "E1 · Agrupamiento", "E2 · Carga", "E3 · Recuperación", "Comparar")
PALETTE = ("#0B827B", "#8254BB", "#A44E2D", "#3569A1", "#65772E")
COLORS = {name: PALETTE[i % len(PALETTE)] for i, name in enumerate(SCENARIOS)}
COUNTS = {"G": "G · Generados", "P": "P · Persistidos", "C": "C · Confirmados",
          "B": "B · Pendientes", "M": "M · No persistidos", "U": "U · Persistidos sin confirmar",
          "P/G": "P/G (%)", "C/G": "C/G (%)"}
E1_METRICS = {"syncunits": "SyncUnits", "bytes_red": "Bytes de red (B)", "P": "Persistidos", "C": "Confirmados",
              "p50_s": "Frescura p50 (s)", "p95_s": "Frescura p95 (s)", "convergencia_s": "Convergencia (s sim.)"}
E3_METRICS = {"G": "Generados", "P": "Persistidos", "C": "Confirmados", "B": "Pendientes",
              "reintentos": "Reintentos de toda la corrida", "convergencia_s": "Convergencia (s sim.)"}
CONTACT_COLUMNS = {"contacto": "Contacto", "enlace": "Enlace", "inicio_s": "Inicio (s sim.)",
                   "fin_s": "Fin (s sim.)", "duración_s": "Duración (s)", "tasa_bps": "Tasa (bit/s)",
                   "capacidad_B": "Capacidad nominal (B)", "propagación_s": "Propagación (s)"}
CONTACT_SUMMARY = {key: CONTACT_COLUMNS[key] for key in ("enlace", "inicio_s", "fin_s", "duración_s", "tasa_bps")}
RULES = {
    "e1": "Los bytes de red suman tráfico de aplicación en los cuatro enlaces. La frescura mide el tiempo entre "
          "generación y primera persistencia en Tierra. La convergencia usa el reloj absoluto de simulación.",
    "e2": "La fracción usa el volumen nominal con estrategia Individual dividido por la capacidad nominal "
          "Marte → Relé en el intervalo de referencia. A igual fracción, la demanda absoluta difiere entre planes.",
    "e3": "La reparación termina al persistir el evento en Tierra. Para que Marte conozca esa persistencia "
          "debe recibir el ACK. Los reintentos totales abarcan toda la carga.",
}

st.set_page_config(page_title="Explorador DTN-native V2", page_icon="🛰️", layout="wide")
st.markdown("""
<style>
[data-testid="stMainBlockContainer"] {max-width: 1240px; padding-top: 2.8rem;}
[data-testid="stSidebar"] {border-right: 1px solid #d7e3ef;}
.hero {padding: clamp(1.3rem, 3vw, 2.3rem); border-radius: 22px; margin-bottom: 1.2rem;
       background: radial-gradient(ellipse at 96% 0%, #1c6268 0, transparent 48%),
                   linear-gradient(125deg,#14263b,#173c54); color: #fff;}
.hero .eyebrow {color: #a4e0d8; font-size: .78rem; font-weight: 700; letter-spacing: .12em;}
.hero h1 {color: #fff; font-size: clamp(1.8rem, 4vw, 2.6rem); padding: .35rem 0 .25rem;}
.hero p {color: #e0edf4; margin: 0;}
[data-testid="stMetric"] {background: #fff; border-radius: 15px; padding: .8rem 1rem;}
[data-testid="stMetricValue"] {font-size: clamp(1rem, 3vw, 1.72rem);}
</style>
""", unsafe_allow_html=True)


@st.cache_data(ttl=600)
def cached_campaign(scenario):
    return campaign(ROOT, scenario)


@st.cache_data(ttl=600)
def cached_plan(scenario):
    return contact_plan(cached_campaign(scenario))


@st.cache_data(ttl=600)
def cached_family(scenario, family):
    return load_family(cached_campaign(scenario), family)


def evidence_notice(title, detail):
    with st.container(border=True):
        st.markdown(f"**{title}**")
        st.write(detail)


def available(getter, scenario, *args):
    try:
        return getter(scenario, *args)
    except READ_ERRORS as exc:
        evidence_notice(f"{scenario} · Evidencia no disponible o no verificada", str(exc))
        return None


def fmt(value, digits=0):
    if value is None:
        return "—"
    return f"{value:,.{digits}f}".translate(str.maketrans(",.", ".,"))


def hero(title, description, section):
    st.markdown(f'<div class="hero"><div class="eyebrow">{escape(section)}</div>'
                f'<h1>{escape(title)}</h1><p>{escape(description)}</p></div>', unsafe_allow_html=True)


def table(rows, columns, *, export=None, column_config=None):
    frame = pd.DataFrame(rows, columns=list(columns))
    formats = {label: st.column_config.NumberColumn(label, format="%.3f")
               for key, label in columns.items() if key.endswith("_s")}
    formats |= {label: st.column_config.NumberColumn(label, format="%.2f")
                for key, label in columns.items() if key in {"P/G", "C/G", "ahorro_pct"}}
    st.dataframe(frame.rename(columns=columns), hide_index=True, column_config=formats | (column_config or {}))
    if export and rows:
        key, family, sources, *all_columns = export
        st.download_button("Descargar CSV con procedencia", evidence_csv(rows, all_columns[0] if all_columns else columns,
                                                                        family, sources),
                           file_name=f"{key}.csv", mime="text/csv", key=f"csv-{key}", on_click="ignore")


def provenance(sources, selection=None):
    with st.expander("Procedencia y huellas"):
        st.caption("La fuente consultada identifica el archivo leído. Las referencias archivadas documentan la "
                   "publicación original. Las rutas corresponden al contenedor.")
        st.json(sources, expanded=1)
        if selection is not None:
            st.caption("Exportá el PNG desde el icono de cámara del gráfico y guardá esta ficha junto a la imagen.")
            record = {"selección": selection, "fuentes": sources}
            st.download_button("Descargar ficha de procedencia del gráfico",
                               json.dumps(record, ensure_ascii=False, indent=2),
                               file_name="procedencia-dtn-v2.json", mime="application/json", on_click="ignore")


def figure(y="", x="", height=345):
    fig = go.Figure()
    fig.update_layout(height=height, margin=dict(l=60, r=24, t=36, b=56), paper_bgcolor="#FFFFFF",
                      plot_bgcolor="#FFFFFF", font=dict(color="#14263B", size=13),
                      legend=dict(orientation="h", y=1.04, yanchor="bottom"), hoverlabel=dict(namelength=-1))
    fig.update_xaxes(title=x, gridcolor="#e8eff6", zerolinecolor="#d2deea", showgrid=True,
                     ticks="outside", automargin=True)
    fig.update_yaxes(title=y, gridcolor="#e8eff6", zerolinecolor="#d2deea", ticks="outside", automargin=True)
    return fig


def chart(fig, **kwargs):
    return st.plotly_chart(fig, theme=None,
                           config={"displaylogo": False, "scrollZoom": True,
                                   "toImageButtonOptions": {"format": "png", "filename": kwargs.get("key", "dtn-v2")}},
                           **kwargs)


def summary(selected):
    hero("Banco experimental DTN-native V2", "Contactos, agrupamiento, carga y recuperación entre Marte y Tierra.",
         "EXPLORADOR EXPERIMENTAL")
    selected_info = None
    for column, scenario in zip(st.columns(2), SCENARIOS, strict=True):
        with column, st.container(border=True):
            st.subheader(scenario)
            data = available(cached_campaign, scenario)
            if data is None:
                continue
            if selected == scenario:
                selected_info = data
            total = sum(entry["Tratamientos"] for entry in family_summary(data))
            st.metric("Tratamientos académicos", total)
            st.success("Evidencia RC1 disponible" if scenario == "Alessi" else "Índice final disponible")
            st.caption(CATALOG[scenario]["scope"])
            st.code(data["scenario_id"], language=None)
    if selected_info is None:
        return
    config = selected_info["summary"]
    st.subheader(f"Configuración · {selected}")
    cols = st.columns(3)
    cols[0].metric("Horizonte", f"{fmt(config['horizon'] / 3600, 1)} h")
    cols[1].metric("Semilla", config["seed"])
    interval = config["event_interval"]
    cols[2].metric("Generación E1", f"{fmt(interval, 3)} s/evento" if interval is not None else "—")
    st.caption(config["description"])
    st.dataframe(family_summary(selected_info), hide_index=True)
    with st.expander("Parámetros por familia"):
        st.json(config["parameters"], expanded=1)
    provenance(selected_info["sources"])


def contact_differences(plans):
    stats = {}
    for scenario, plan in plans.items():
        stats[scenario] = {}
        for link in LINKS.values():
            windows = [row for row in plan["rows"] if row["enlace"] == link]
            stats[scenario][link] = {
                "ventanas": len(windows),
                "primera_apertura": min((row["inicio_s"] for row in windows), default=None),
                "duración": sum(row["duración_s"] for row in windows),
                "capacidad": sum(row["capacidad_B"] for row in windows),
                "tasas": ", ".join(fmt(t / 1e6, 3) for t in sorted({row["tasa_bps"] for row in windows})),
            }
    st.subheader("Diferencias por enlace")
    left, right = plans
    st.caption(f"Δ = {right} − {left}. La capacidad suma ventanas completas y se obtiene de duración × tasa ÷ 8.")
    rows, exported = [], []
    sources = {name: plan["sources"] for name, plan in plans.items()}
    related = {name: references(source, {}) for name, source in sources.items()}
    for link in LINKS.values():
        a, b = (stats[scenario][link] for scenario in plans)
        rows.append({"Enlace": link, f"Ventanas {left}": a["ventanas"], f"Ventanas {right}": b["ventanas"],
                     "Δ primera apertura (s)": None if None in (a["primera_apertura"], b["primera_apertura"])
                     else round(b["primera_apertura"] - a["primera_apertura"], 3),
                     "Δ duración total (s)": round(b["duración"] - a["duración"], 3),
                     "Δ capacidad (MB)": round((b["capacidad"] - a["capacidad"]) / 1e6, 3),
                     f"Tasas {left} (Mbit/s)": a["tasas"], f"Tasas {right} (Mbit/s)": b["tasas"]})
        exported.extend({"escenario": right, "métrica": f"{field} · {link}", "unidad": unit_name,
                         "valor": rows[-1][field], "fuentes_relacionadas": related} for field, unit_name in (
                             ("Δ primera apertura (s)", "s"), ("Δ duración total (s)", "s"), ("Δ capacidad (MB)", "MB")))
    st.dataframe(rows, hide_index=True)
    st.download_button("Descargar CSV de diferencias", evidence_csv(exported, {"valor": "Valor"}, "ContactPlan", sources),
                       file_name="contactplans-deltas.csv", mime="text/csv", on_click="ignore")


def contacts(selected):
    hero("Ventanas de contacto", "Explorá la secuencia de enlaces dirigidos en segundos simulados.", "CONTACTPLANS")
    compare = st.toggle("Superponer ambos planes", key="contact_compare")
    others = [name for name in SCENARIOS if name != selected]
    pair = tuple(name for name in SCENARIOS if name in (selected, others[0])) if compare and others else (selected,)
    if compare and len(others) > 1:
        pair = (selected, st.selectbox("Segundo plan", others))
    plans = {scenario: plan for scenario in pair
             if (plan := available(cached_plan, scenario)) is not None}
    if not plans:
        return
    links = st.multiselect("Enlaces", list(LINKS.values()), default=list(LINKS.values()))
    rows = [row | {"escenario": scenario} for scenario, plan in plans.items()
            for row in plan["rows"] if row["enlace"] in links]
    if rows:
        fig = figure(x="Tiempo simulado (s)", height=390)
        for ordinal, scenario in enumerate(plans):
            windows = [(i, row) for i, row in enumerate(rows) if row["escenario"] == scenario]
            fig.add_bar(name=scenario, orientation="h", offsetgroup=scenario, marker_color=COLORS[scenario],
                        y=[row["enlace"] for _, row in windows],
                        x=[row["duración_s"] for _, row in windows], base=[row["inicio_s"] for _, row in windows],
                        width=0.28 if compare else 0.42,
                        offset=(-0.30 if ordinal == 0 else 0.02) if compare else -0.21,
                        customdata=[[i, row["contacto"], row["inicio_s"], row["fin_s"], row["tasa_bps"],
                                     row["capacidad_B"], row["duración_s"]] for i, row in windows],
                        hovertemplate=("%{customdata[1]}<br>Inicio %{customdata[2]:,.3f} s · Fin %{customdata[3]:,.3f} s"
                                       "<br>Duración %{customdata[6]:,.3f} s<br>Tasa %{customdata[4]:,} bit/s"
                                       "<br>Capacidad %{customdata[5]:,.2f} B<extra>%{fullData.name}</extra>"))
        fig.update_layout(barmode="overlay", dragmode="zoom", clickmode="event+select")
        fig.update_yaxes(categoryorder="array", categoryarray=links, autorange="reversed")
        st.caption("Hacé clic en una ventana para ver su detalle. Arrastrá sobre el gráfico para ampliar el intervalo.")
        event = chart(fig, key=f"contacts-{tuple(plans)}-{tuple(links)}", on_select="rerun", selection_mode="points")
        points = event.selection.points
        if points and points[0].get("customdata"):
            window = rows[int(points[0]["customdata"][0])]
            with st.container(border=True):
                st.markdown(f"**Ventana seleccionada · {window['escenario']} · {window['enlace']}**")
                st.code(window["contacto"], language=None)
                st.write(f"Inicio {fmt(window['inicio_s'], 3)} s · Fin {fmt(window['fin_s'], 3)} s · "
                         f"Duración {fmt(window['duración_s'], 3)} s · Tasa {fmt(window['tasa_bps'])} bit/s")
                st.caption(f"Capacidad {fmt(window['capacidad_B'], 2)} B · Propagación {fmt(window['propagación_s'], 3)} s")
        with st.expander("Tabla de ventanas filtradas"):
            detailed = st.toggle("Mostrar ID, capacidad y propagación")
            columns = {"escenario": "Escenario"} | CONTACT_SUMMARY
            if detailed:
                columns |= {key: CONTACT_COLUMNS[key] for key in ("capacidad_B", "propagación_s", "contacto")}
                st.caption("Desplazá la tabla horizontalmente para ver el ID completo. Escenario y enlace quedan fijos.")
            table(rows, columns, export=("ventanas", "ContactPlan",
                  {name: plan["sources"] for name, plan in plans.items()}, {"escenario": "Escenario"} | CONTACT_COLUMNS),
                  column_config={"Escenario": st.column_config.TextColumn(width=100, pinned=True),
                                 "Enlace": st.column_config.TextColumn(width=134, pinned=True),
                                 "Contacto": st.column_config.TextColumn(width=265)})
    else:
        st.info("Seleccioná al menos un enlace.")
    if len(plans) == 2:
        contact_differences(plans)
    st.caption(" · ".join(f"{scenario} · {plan['id']} ({plan['type']})" for scenario, plan in plans.items()))
    provenance({scenario: plan["sources"] for scenario, plan in plans.items()},
               {"escenarios": list(plans), "experimento": "ContactPlan", "enlaces": links, "unidades": CONTACT_COLUMNS})


def family_view(scenario, family):
    return available(cached_family, scenario, family)


def e1(scenario):
    hero("E1 · Agrupamiento", "Compará el costo de red, la entrega y el tiempo por estrategia.", scenario)
    data = family_view(scenario, "e1")
    if data is None:
        return
    rows = relative_byte_savings(data["rows"])
    metrics = E1_METRICS.copy()
    columns = {"estrategia": "Estrategia"} | E1_METRICS
    has_savings = any(row["ahorro_pct"] is not None for row in rows)
    if has_savings:
        metrics["ahorro_pct"] = "Ahorro vs. Individual (%)"
        columns = {"estrategia": "Estrategia", **dict(list(E1_METRICS.items())[:2]),
                   "ahorro_pct": metrics["ahorro_pct"], **dict(list(E1_METRICS.items())[2:])}
    metric = st.selectbox("Métrica del gráfico", list(metrics), format_func=metrics.get)
    fig = figure(y=metrics[metric])
    fig.add_bar(x=[r["estrategia"] for r in rows], y=[r[metric] for r in rows], marker_color=COLORS[scenario],
                hovertemplate="%{x}<br>%{y:,.3~f}<extra></extra>")
    chart(fig, key="e1-metric")
    sources = data["sources"]
    if has_savings:
        base = next(row for row in rows if row["estrategia"] == "Individual")
        reference = references(sources, base) | {"tratamiento": base["tratamiento"], "bytes_red": base["bytes_red"]}
        rows = [row | {"fuentes_por_métrica": {"ahorro_pct": {"referencia Individual": reference}}} for row in rows]
        sources = sources | {"Referencia de ahorro": reference}
        st.caption("Ahorro = (bytes de Individual − bytes de la estrategia) ÷ bytes de Individual × 100.")
    table(rows, columns, export=("e1", "e1", {scenario: sources}))
    st.caption(RULES["e1"])
    provenance(sources, {"escenario": scenario, "experimento": "e1", "métrica": metrics[metric],
                                 "unidad": unit(metric), "tratamientos": [r["tratamiento"] for r in rows]})


def capacity_caption(name, data):
    item = data["capacity"]
    if item is None:
        st.caption(f"{name} · Capacidad de referencia sin evidencia disponible.")
        return
    st.caption(f"{name} · Capacidad de referencia Marte → Relé de {fmt(float(item['serialized_capacity_bytes']), 2)} B "
               f"en [{fmt(float(item['interval_start_sim']), 3)}, {fmt(float(item['interval_end_sim']), 3)}) s simulados.")


def e2(scenario):
    hero("E2 · Carga", "Explorá qué se genera, qué llega a Tierra y qué llega a conocer Marte.", scenario)
    data = family_view(scenario, "e2")
    if data is None:
        return
    capacity_caption(scenario, data)
    rows = data["rows"]
    strategies = list(dict.fromkeys(row["estrategia"] for row in rows))
    left, right = st.columns(2)
    strategies = left.multiselect("Estrategias", strategies, default=strategies)
    mode = right.radio("Gráfico", ("Entrega y confirmación", "Desglose de B", "Composición de G"), horizontal=True)
    rows = [row for row in rows if row["estrategia"] in strategies]
    if not rows:
        st.info("Seleccioná al menos una estrategia.")
        return
    levels = sorted({row["fracción_pct"] for row in rows})
    with st.container(border=True):
        st.markdown("**P/G** · Persistencia única en Tierra. **C/G** · Confirmación conocida en Marte.")
        st.markdown("**B = M + U** · Pendientes en Marte = **M** sin persistir en Tierra + **U** persistidos sin confirmar.")
    if mode == "Entrega y confirmación":
        fig = figure(y="Proporción de G (%)", x="Fracción de capacidad nominal (%)", height=370)
        colors = {strategy: PALETTE[i % len(PALETTE)] for i, strategy in enumerate(dict.fromkeys(
            row["estrategia"] for row in data["rows"]))}
        for strategy in strategies:
            color = colors[strategy]
            series = sorted((row for row in rows if row["estrategia"] == strategy), key=lambda row: row["fracción_pct"])
            for ratio, dash, symbol in (("P/G", "solid", "circle"), ("C/G", "dash", "diamond")):
                endpoint = "Tierra" if ratio == "P/G" else "Marte"
                fig.add_scatter(name=f"{strategy} · {ratio} {endpoint}", x=[r["fracción_pct"] for r in series],
                                y=[r[ratio] for r in series], mode="lines+markers", line=dict(color=color, dash=dash),
                                marker=dict(symbol=symbol, size=8), hovertemplate="%{x}% de carga<br>%{y:.2f}%")
        fig.update_yaxes(range=[0, 104], ticksuffix="%")
        fig.update_xaxes(tickvals=levels, ticksuffix="%")
    else:
        pending = mode == "Desglose de B"
        fig = figure(y="Eventos pendientes (B)" if pending else "Eventos generados (G)",
                     x="Fracción de capacidad nominal · Estrategia", height=370)
        for key, color in (("C", "#0B827B"), ("U", "#8254BB"), ("M", "#BA542D")):
            if pending and key == "C":
                continue
            fig.add_bar(name=COUNTS[key], x=[f"{r['fracción_pct']:g}% · {r['estrategia']}" for r in rows],
                        y=[r[key] for r in rows], marker_color=color, customdata=[r["B"] for r in rows],
                        hovertemplate="%{x}<br>%{y:,} eventos<br>B total %{customdata:,}")
        fig.update_layout(barmode="stack")
    chart(fig, key=f"e2-{scenario}-{mode}")
    chosen = st.multiselect("Fracciones en la tabla", levels, default=levels, format_func=lambda v: f"{v:g} %")
    table([r for r in rows if r["fracción_pct"] in chosen],
          {"fracción_pct": "Fracción (%)", "estrategia": "Estrategia"} | COUNTS,
          export=("e2-filtrado", "e2", {scenario: data["sources"]}))
    st.caption("G = C + U + M. B = G − C. Compará ambos escenarios a igual fracción en la vista Comparar.")
    provenance(data["sources"], {"escenario": scenario, "experimento": "e2", "modo": mode,
                                 "métricas": {"Entrega y confirmación": ["P/G", "C/G"], "Desglose de B": ["B", "M", "U"],
                                              "Composición de G": ["C", "U", "M"]}[mode],
                                 "unidad": "%" if mode == "Entrega y confirmación" else "eventos",
                                 "tratamientos": [r["tratamiento"] for r in rows]})


def recovery_chart(points, windows, focus):
    fig = figure(x="Tiempo simulado (s)", height=488 if windows else 380)
    links = list(LINKS.values()) if windows else []
    if windows:
        fig.add_bar(name="Ventanas planificadas", orientation="h", width=0.52, marker_color="#6489B3",
                    y=[r["enlace"] for r in windows], base=[r["inicio_s"] for r in windows],
                    x=[r["duración_s"] for r in windows],
                    customdata=[[r["contacto"], r["inicio_s"], r["fin_s"], r["tasa_bps"]] for r in windows],
                    hovertemplate="%{customdata[0]}<br>%{customdata[1]:,.3f}–%{customdata[2]:,.3f} s"
                                  "<br>%{customdata[3]:,} bit/s<extra></extra>")
    order = ["Generación", *MILESTONES.values(), "Fin de ejecución", "Horizonte configurado"]
    for origin, symbol, color in (
        ("Manifiesto", "diamond", "#007B74"), ("Reconstrucción", "diamond-open", "#934522"),
    ):
        series = [p for p in points if p["origen"] == origin and p["tiempo_s"] is not None]
        if series:
            fig.add_scatter(name=origin, x=[p["tiempo_s"] for p in series], y=[p["hito"] for p in series],
                            mode="markers", marker=dict(size=10, symbol=symbol, color=color),
                            hovertemplate="%{y}<br>%{x:,.6f} s<extra>%{fullData.name}</extra>")
    categories = links + [name for name in order if any(p["hito"] == name for p in points)]
    fig.update_yaxes(tickvals=categories, categoryorder="array", categoryarray=categories, autorange="reversed")
    fig.update_layout(barmode="overlay", dragmode="zoom")
    if focus:
        fig.update_xaxes(range=focus)
    return fig


def ack_panel(scenario, treatment, episode, sources):
    evidence = episode.get("ack")
    if evidence is None:
        return
    with st.expander("ACK · Bytes por enlace"):
        st.caption("Totales publicados del episodio. La vista académica no reconstruye ACK individuales.")
        rows = [{"hito": link, "bytes_ack": evidence[key], "tratamiento": treatment}
                for link, key in (("Tierra → Relé", "bytes_earth_relay"), ("Relé → Marte", "bytes_relay_mars"))]
        table(rows, {"hito": "Enlace", "bytes_ack": "Bytes del episodio (B)"},
              export=("e3-ack-bytes", "e3", {scenario: sources}))


def e3(scenario):
    hero("E3 · Recuperación", "Seguí el evento dirigido desde la pérdida hasta su confirmación.", scenario)
    data = family_view(scenario, "e3")
    if data is None:
        return
    rows = data["rows"]
    selected = st.radio("Tratamiento", [r["tratamiento"] for r in rows], horizontal=True)
    row = next(r for r in rows if r["tratamiento"] == selected)
    episode = row["recuperación"]
    points = [p | {"tratamiento": selected} for p in episode["context"] + episode["timeline"]]
    points.sort(key=lambda p: (p["tiempo_s"] is None, p["tiempo_s"] or 0))
    plan = available(cached_plan, scenario)
    sources = data["sources"] | ({"Ventanas planificadas": plan["sources"]} if plan else {})
    st.caption("Instantes y estado publicados en el manifiesto del tratamiento.")
    st.subheader(episode["status"])
    if episode.get("event_id"):
        st.caption(f"Política {row['política'].lower()} · Secuencia {episode['sequence']} · Evento {episode['event_id']}")
        if episode["trigger"]:
            st.caption(f"Disparador publicado · {episode['trigger']}")
        st.write(f"**Envíos del evento dirigido (manifiesto)** · Reintentos del emisor "
                 f"{fmt(episode['sender_retries'])} · Reparaciones del receptor {fmt(episode['receiver_repairs'])}. "
                 f"**Reintentos de toda la corrida** · {fmt(row['reintentos'])}.")
    else:
        st.info("La pérdida configurada no se activó." if episode["configured"] else "Control sin pérdida configurada.")
    controls = st.columns(2)
    show = controls[0].toggle("Mostrar ventanas planificadas", value=True, disabled=plan is None)
    focus = None
    timed_episode = [p["tiempo_s"] for p in episode["timeline"]]
    if timed_episode and controls[1].toggle("Acercar al episodio de recuperación"):
        lo, hi = min(timed_episode), max(timed_episode)
        padding = max(60, (hi - lo) * .1)
        focus = [max(0, lo - padding), hi + padding]
    windows = plan["rows"] if plan and show else []
    chart(recovery_chart(points, windows, focus), key=f"episode-{scenario}-{selected}-{show}-{bool(focus)}")
    missing = [p["hito"] for p in points if p["origen"] == "Sin evidencia"]
    if missing:
        st.caption("Sin instante respaldado · " + " · ".join(missing))
    last_return = max((r["fin_s"] for r in windows if r["enlace"] == "Relé → Marte"), default=None)
    persistence = next((p["tiempo_s"] for p in episode["timeline"] if p["hito"] == "Persistencia en Tierra"), None)
    if last_return is not None and persistence is not None and persistence > last_return:
        st.info(f"La persistencia en Tierra ocurrió {fmt(persistence - last_return, 3)} s después del último "
                "cierre planificado Relé → Marte. Ese orden describe el calendario. Para verificar un ACK "
                "hay que seguir sus registros por ambos saltos de retorno.")
    table(points, {"hito": "Hito", "tiempo_s": "Tiempo simulado (s)", "origen": "Origen"},
          export=("e3-cronología", "e3", {scenario: sources}))
    ack_panel(scenario, selected, episode, data["sources"])
    st.subheader("Resultados por tratamiento")
    table([r | {"estado": r["recuperación"]["status"]} for r in rows],
          {"tratamiento": "Tratamiento", "política": "Política", "estado": "Estado"} | E3_METRICS,
          export=("e3-resultados", "e3", {scenario: data["sources"]}))
    st.caption(RULES["e3"])
    provenance(sources, {"escenario": scenario, "experimento": "e3", "tratamiento": selected,
                         "métricas": ["Tiempo simulado", "Ventanas planificadas"], "unidad": "s",
                         "ventanas": bool(windows), "intervalo": focus})


def compare():
    names = list(SCENARIOS)
    hero(" y ".join(names) if len(names) == 2 else "Comparación entre escenarios",
         "Alineá tratamientos y consultá las diferencias en la misma unidad.", "COMPARACIÓN")
    if len(names) < 2:
        st.info("Se requieren dos campañas en el catálogo.")
        return
    if len(names) > 2:
        names = st.multiselect("Escenarios a comparar", names, default=names[:2], max_selections=2)
        if len(names) != 2:
            st.info("Seleccioná dos campañas del catálogo.")
            return
    left, right = names
    family = st.radio("Protocolo", ("e1", "e2", "e3"), format_func=str.upper, horizontal=True)
    results = {name: family_view(name, family) for name in names}
    if any(data is None for data in results.values()):
        return
    first, second = (results[scenario]["rows"] for scenario in names)
    if family == "e2":
        for name, data in results.items():
            capacity_caption(name, data)
        columns = st.columns(2)
        levels = sorted({row["fracción_pct"] for row in first} & {row["fracción_pct"] for row in second})
        if not levels:
            st.info("Los escenarios no comparten fracciones publicadas para E2.")
            return
        level = columns[0].selectbox("Fracción de capacidad", levels, format_func=lambda v: f"{v:g} %")
        first, second = ([r for r in rows if r["fracción_pct"] == level] for rows in (first, second))
        key = "estrategia"
        choices = shared(first, second, key)
        field = columns[1].selectbox("Estrategia", choices) if choices else None
        metrics = COUNTS
    else:
        key = "estrategia" if family == "e1" else "tratamiento"
        choices = shared(first, second, key)
        field = st.selectbox("Estrategia" if family == "e1" else "Tratamiento", choices) if choices else None
        metrics = E1_METRICS if family == "e1" else E3_METRICS
    if field is None:
        st.info("Los escenarios no comparten tratamientos para esta selección.")
        return
    a, b = (next(row for row in rows if row[key] == field) for rows in (first, second))
    st.caption(RULES[family])
    if family == "e2":
        st.info(f"A {level:g} %, {left} generó {fmt(a['G'])} eventos y {right} generó {fmt(b['G'])}. "
                "P/G mide persistencia en Tierra y C/G mide confirmación conocida en Marte.")
    if family == "e3":
        for column, name, row in zip(st.columns(2), names, (a, b)):
            with column, st.container(border=True):
                st.markdown(f"**{name}**")
                st.write(row["recuperación"]["status"])
    comparison, exported = [], []
    sources = {name: data["sources"] for name, data in results.items()}
    related = {name: references(sources[name], row) | {"tratamiento": row["tratamiento"]}
               for name, row in zip(names, (a, b))}
    for key, label in metrics.items():
        av, bv = a[key], b[key]
        digits = 2 if key in {"P/G", "C/G"} else (3 if key.endswith("_s") else 0)
        difference = None if av is None or bv is None else bv - av
        delta = fmt(difference, digits)
        if key in {"P/G", "C/G"} and delta != "—":
            delta += " pp"
        comparison.append({"Métrica": label, left: fmt(av, digits), right: fmt(bv, digits),
                           f"Δ {right} − {left}": delta})
        exported.extend({"escenario": name, "tratamiento": row["tratamiento"], "métrica": label,
                         "unidad": unit(key), "valor": row[key]} for name, row in zip(names, (a, b)))
        exported.append({"escenario": right, "tratamiento": b["tratamiento"], "métrica": f"Δ {label} ({right} − {left})",
                         "unidad": "pp" if key in {"P/G", "C/G"} else unit(key),
                         "valor": difference, "fuentes_relacionadas": related})
    st.dataframe(comparison, hide_index=True)
    st.download_button("Descargar CSV con procedencia", evidence_csv(exported, {"valor": "Valor"}, family, sources),
                       file_name="comparador.csv", mime="text/csv", on_click="ignore")
    metric = st.selectbox("Métrica del gráfico", list(metrics), format_func=metrics.get, key=f"compare-{family}")
    fig = figure(y=metrics[metric], height=275)
    for name, row in zip(names, (a, b)):
        if row[metric] is not None:
            fig.add_bar(x=[name], y=[row[metric]], name=name, marker_color=COLORS[name],
                        showlegend=False, hovertemplate="%{x}<br>%{y:,.3~f}<extra></extra>")
    if fig.data:
        chart(fig)
    else:
        st.info("La métrica seleccionada no tiene un valor observado para este par.")
    provenance(sources, {"escenarios": names, "experimento": family, "tratamientos": related,
                         "métrica": metrics[metric], "unidad": unit(metric)})


def shared(first, second, key):
    options = {r[key] for r in second}
    return [r[key] for r in first if r[key] in options]


with st.sidebar:
    st.title("DTN-native V2")
    scenario = st.selectbox("Campaña", list(SCENARIOS))
    page = st.radio("Explorar", PAGES)
    st.divider()
    st.caption("Evidencia experimental · solo lectura")
    if st.button("Volver a leer evidencia"):
        st.cache_data.clear()

if page == PAGES[5]:
    compare()
else:
    {PAGES[0]: summary, PAGES[1]: contacts, PAGES[2]: e1, PAGES[3]: e2, PAGES[4]: e3}[page](scenario)
