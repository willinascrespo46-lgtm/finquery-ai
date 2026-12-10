import os
import sys
import pandas as pd
import plotly.express as px
import streamlit as st

sys.path.append(os.path.join(os.path.dirname(__file__), "src"))
from importlib import import_module

agent_module = import_module("02_sql_agent")
get_database_schema = agent_module.get_database_schema
generate_sql_from_question = agent_module.generate_sql_from_question
execute_safe_sql = agent_module.execute_safe_sql

st.set_page_config(
    page_title="FinQuery AI | Agente Analítico Text-to-SQL",
    page_icon="🤖",
    layout="wide"
)


def render_auto_chart(df: pd.DataFrame):
    if df.empty or len(df.columns) < 2:
        return

    num_cols = df.select_dtypes(include="number").columns.tolist()
    cat_cols = [c for c in df.columns if c not in num_cols]

    if not num_cols or not cat_cols:
        return

    x_col = cat_cols[0]
    y_col = num_cols[0]

    if "periodo" in x_col.lower() or "fecha" in x_col.lower():
        fig = px.line(
            df,
            x=x_col,
            y=y_col,
            markers=True,
            title=f"Evolución de {y_col} por {x_col}"
        )
    else:
        fig = px.bar(
            df.head(15),
            x=x_col,
            y=y_col,
            color=cat_cols[1] if len(cat_cols) > 1 else None,
            text_auto=".2s",
            title=f"Comparativa de {y_col} por {x_col}"
        )

    fig.update_layout(height=380, margin=dict(l=20, r=20, t=45, b=20))
    st.plotly_chart(fig, use_container_width=True)


st.title("🤖 FinQuery AI — Agente Analítico Text-to-SQL (DuckDB)")
st.markdown(
    "Asistente de Business Intelligence que traduce preguntas de negocio a **SQL analítico**, "
    "aplica gobernanza estricta de solo lectura (`SELECT / WITH`) y genera visualizaciones automáticas."
)

# Sidebar: Configuración y Esquema de Base de Datos
st.sidebar.header("⚙️ Configuración del Motor")
api_key_input = st.sidebar.text_input(
    "Gemini API Key (Opcional)",
    type="password",
    help="Si se deja vacío, utiliza el motor semántico SQL local con consultas analíticas preconstruidas."
)

st.sidebar.header("🗄️ Esquema Data Warehouse")
with st.sidebar.expander("Ver tablas en DuckDB", expanded=True):
    st.code(get_database_schema(), language="text")

st.sidebar.info(
    "**Gobernanza Activa:** Todas las consultas pasan por validación léxica y conexión `read_only=True`."
)

tab1, tab2 = st.tabs(["💬 Consultas en Lenguaje Natural", "🛡️ Sandbox SQL & Guardrails"])

with tab1:
    st.subheader("Preguntas Rápidas de Negocio")
    presets = [
        "¿Cuál es el resumen de volumen y comisiones por producto financiero?",
        "Muéstrame la evolución mensual de colocaciones y variación intermensual",
        "¿Qué sucursales y ciudades generan mayor volumen colocado?",
        "Analiza la tasa de mora y el monto en mora por producto",
        "Compara el ticket promedio y comisiones por segmento y canal"
    ]

    cols_btn = st.columns(len(presets))
    selected_preset = None
    for idx, label in enumerate(["Por Producto", "Evolución Mensual", "Por Sucursal", "Análisis Mora", "Segmento / Canal"]):
        if cols_btn[idx].button(label, use_container_width=True):
            selected_preset = presets[idx]

    question = st.text_input(
        "Escribe tu pregunta sobre la cartera financiera (en Soles PEN):",
        value=selected_preset or presets[0]
    )

    if st.button("Ejecutar Consulta Analítica", type="primary") or selected_preset:
        result = generate_sql_from_question(question, api_key=api_key_input)
        st.caption(f"**Motor activo:** {result['mode']} | {result['explanation']}")

        col_sql, col_chart = st.columns([1, 1.2])
        with col_sql:
            st.markdown("**SQL Generado y Auditado:**")
            st.code(result["sql"], language="sql")

        with col_chart:
            render_auto_chart(result["data"])

        st.markdown("**Resultados Extraídos de DuckDB:**")
        st.dataframe(result["data"], use_container_width=True, hide_index=True)

with tab2:
    st.subheader("Prueba de Gobernanza y Ejecución Directa SQL")
    st.markdown("Escribe cualquier consulta `SELECT` o intenta ejecutar `DROP TABLE fact_transacciones;` para verificar el bloqueo.")
    custom_sql = st.text_area(
        "Editor SQL (Solo Lectura):",
        value="SELECT canal, COUNT(*) AS operaciones, ROUND(SUM(monto_pen), 2) AS total_pen FROM fact_transacciones GROUP BY 1 ORDER BY 3 DESC;",
        height=130
    )
    if st.button("Ejecutar SQL Manual"):
        try:
            df_manual = execute_safe_sql(custom_sql)
            st.success(f"Consulta ejecutada correctamente ({len(df_manual)} filas).")
            st.dataframe(df_manual, use_container_width=True, hide_index=True)
        except Exception as err:
            st.error(f"Ejecución rechazada: {err}")