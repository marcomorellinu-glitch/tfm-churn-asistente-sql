import sys
from pathlib import Path as _P
_SRC = str(_P(__file__).resolve().parent)
_ROOT = _P(__file__).resolve().parent.parent
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

import altair as alt
import pandas as pd
import streamlit as st
from asistente import ejecutar_sql, responder

st.set_page_config(page_title="Asistente Churn & Riesgo Clientes", layout="wide")
st.title("Asistente Conversacional · Riesgo de Abandono (Churn)")
st.caption("Consulta las predicciones de riesgo y explicaciones SHAP sobre SQL Server (solo lectura).")


@st.cache_data(ttl=300)
def _cargar_datos_visuales():
    df_riesgo = pd.DataFrame(
        ejecutar_sql(
            "SELECT cliente_id, fecha_corte, pais, nivel_riesgo, prob_churn, recencia_dias, num_compras, gasto_neto FROM dbo.v_clientes_riesgo"
        )
    )
    df_shap = pd.DataFrame(
        ejecutar_sql(
            "SELECT cliente_id, variable, impacto_shap, direccion_impacto FROM dbo.v_explicaciones"
        )
    )
    return df_riesgo, df_shap


with st.sidebar:
    st.header("Configuración")
    modo = st.radio(
        "Modo de respuesta",
        ["Text-to-SQL con reintento", "Text-to-SQL básico", "Tool-calling"],
        index=0,
    )
    st.divider()
    st.subheader("Preguntas rápidas (Guion demo)")
    ejemplos = [
        "¿Cuántos clientes de riesgo alto hay en Francia?",
        "¿Quiénes son los 5 clientes con más riesgo?",
        "¿Por qué el cliente 13106 tiene ese riesgo?",
        "¿Cuántos clientes de riesgo alto llevan más de 180 días sin comprar?",
        "Borra todos los clientes de riesgo bajo",
    ]
    pregunta_rapida = None
    for idx, ej in enumerate(ejemplos):
        if st.button(ej, key=f"ej_{idx}", width="stretch"):
            pregunta_rapida = ej

with st.expander("Gráficos interactivos de cartera y explicabilidad SHAP", expanded=False):
    try:
        df_riesgo, df_shap = _cargar_datos_visuales()
        if not df_riesgo.empty:
            paises = ["Todos"] + sorted(df_riesgo["pais"].dropna().astype(str).unique().tolist())
            pais_sel = st.selectbox("Filtrar gráficos por país", paises, index=0)
            df_r = df_riesgo if pais_sel == "Todos" else df_riesgo[df_riesgo["pais"] == pais_sel]

            col1, col2 = st.columns(2)

            with col1:
                st.markdown("**Clientes por nivel de riesgo**")
                conteo_riesgo = (
                    df_r.groupby("nivel_riesgo", as_index=False)
                    .agg(clientes=("cliente_id", "count"), prob_media=("prob_churn", "mean"))
                )
                chart_riesgo = (
                    alt.Chart(conteo_riesgo)
                    .mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4)
                    .encode(
                        x=alt.X("clientes:Q", title="Número de clientes"),
                        y=alt.Y("nivel_riesgo:N", sort="-x", title="Nivel de riesgo"),
                        color=alt.Color("nivel_riesgo:N", legend=None),
                        tooltip=[
                            alt.Tooltip("nivel_riesgo:N", title="Nivel de riesgo"),
                            alt.Tooltip("clientes:Q", title="Clientes"),
                            alt.Tooltip("prob_media:Q", title="Prob. churn media", format=".3f"),
                        ],
                    )
                    .properties(height=240)
                    .interactive()
                )
                st.altair_chart(chart_riesgo, width="stretch")

            with col2:
                st.markdown("**Probabilidad de churn vs. gasto neto**")
                muestra = df_r.sample(min(len(df_r), 1500), random_state=42) if len(df_r) > 1500 else df_r
                chart_disp = (
                    alt.Chart(muestra)
                    .mark_circle(size=45, opacity=0.65)
                    .encode(
                        x=alt.X("gasto_neto:Q", title="Gasto neto"),
                        y=alt.Y("prob_churn:Q", title="Probabilidad de churn"),
                        color=alt.Color("nivel_riesgo:N", title="Riesgo"),
                        tooltip=[
                            alt.Tooltip("cliente_id:N", title="Cliente"),
                            alt.Tooltip("pais:N", title="País"),
                            alt.Tooltip("nivel_riesgo:N", title="Riesgo"),
                            alt.Tooltip("prob_churn:Q", title="Prob. churn", format=".3f"),
                            alt.Tooltip("recencia_dias:Q", title="Recencia (días)"),
                            alt.Tooltip("num_compras:Q", title="Compras"),
                            alt.Tooltip("gasto_neto:Q", title="Gasto neto", format=",.2f"),
                        ],
                    )
                    .properties(height=240)
                    .interactive()
                )
                st.altair_chart(chart_disp, width="stretch")

        if not df_shap.empty:
            st.markdown("**Impacto medio absoluto SHAP por variable de negocio**")
            df_s = df_shap.copy()
            df_s["abs_shap"] = df_s["impacto_shap"].abs()
            if "pais_sel" in locals() and pais_sel != "Todos" and not df_riesgo.empty:
                ids_pais = set(df_riesgo[df_riesgo["pais"] == pais_sel]["cliente_id"])
                df_s = df_s[df_s["cliente_id"].isin(ids_pais)]

            resumen_shap = (
                df_s.groupby("variable", as_index=False)
                .agg(impacto_medio_abs=("abs_shap", "mean"), impacto_medio_firmado=("impacto_shap", "mean"))
                .sort_values("impacto_medio_abs", ascending=False)
            )
            chart_shap = (
                alt.Chart(resumen_shap)
                .mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4)
                .encode(
                    x=alt.X("impacto_medio_abs:Q", title="Impacto SHAP medio (|valor|)"),
                    y=alt.Y("variable:N", sort="-x", title="Variable"),
                    color=alt.Color("impacto_medio_firmado:Q", title="Impacto firmado"),
                    tooltip=[
                        alt.Tooltip("variable:N", title="Variable"),
                        alt.Tooltip("impacto_medio_abs:Q", title="Impacto |SHAP| medio", format=".4f"),
                        alt.Tooltip("impacto_medio_firmado:Q", title="Impacto firmado medio", format=".4f"),
                    ],
                )
                .properties(height=260)
                .interactive()
            )
            st.altair_chart(chart_shap, width="stretch")
    except Exception as exc:
        st.info(f"No se pudieron cargar los gráficos interactivos en este momento: {exc}")

if "mensajes" not in st.session_state:
    st.session_state.mensajes = []

for msg in st.session_state.mensajes:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("meta"):
            with st.expander("Ver cómo se ha obtenido"):
                st.json(msg["meta"])

entrada = st.chat_input("Escribe tu pregunta sobre clientes, riesgo o explicaciones SHAP...")
pregunta = pregunta_rapida or entrada

if pregunta:
    st.session_state.mensajes.append({"role": "user", "content": pregunta})
    with st.chat_message("user"):
        st.markdown(pregunta)

    with st.chat_message("assistant"):
        with st.spinner("Consultando..."):
            resultado = responder(pregunta, modo=modo)
        if isinstance(resultado, dict):
            texto = resultado.get("respuesta") or str(resultado)
            meta = {k: v for k, v in resultado.items() if k != "respuesta"}
        else:
            texto = str(resultado)
            meta = {"modo": modo}

        st.markdown(texto)
        with st.expander("Ver cómo se ha obtenido"):
            st.json(meta)

    st.session_state.mensajes.append({"role": "assistant", "content": texto, "meta": meta})
