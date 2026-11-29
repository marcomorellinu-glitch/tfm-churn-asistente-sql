import streamlit as st
from asistente import responder

st.set_page_config(page_title="Asistente Churn & Riesgo Clientes", layout="wide")
st.title("Asistente Conversacional · Riesgo de Abandono (Churn)")
st.caption("Consulta las predicciones de riesgo y explicaciones SHAP sobre SQL Server (solo lectura).")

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
        if st.button(ej, key=f"ej_{idx}", use_container_width=True):
            pregunta_rapida = ej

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