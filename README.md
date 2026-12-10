# FinQuery AI — Agente Analítico Text-to-SQL (DuckDB + GenAI)

Asistente de Business Intelligence e IA Generativa que permite a usuarios de negocio consultar un Data Warehouse financiero en lenguaje natural. Traduce preguntas a **SQL analítico**, aplica **gobernanza estricta de solo lectura (`SELECT / WITH`)** y genera visualizaciones interactivas automáticamente.

## Arquitectura y Capacidades Técnicas
* **Data Warehouse Relacional (`data/finanzas_peru.duckdb`):** Esquema estrella (*Star Schema*) en **DuckDB** con 60,000 operaciones financieras (`fact_transacciones`) y dimensiones de clientes (`dim_clientes`), sucursales en Perú (`dim_sucursales`) y productos (`dim_productos`).
* **Motor Text-to-SQL Híbrido (`src/02_sql_agent.py`):**
  * **Introspección dinámica de esquema:** Extrae tablas y tipos de datos en tiempo real desde DuckDB.
  * **Guardrails de seguridad:** Validación léxica mediante expresiones regulares que bloquea comandos DML/DDL (`DROP`, `DELETE`, `UPDATE`, `INSERT`, `ALTER`) y ejecuta consultas bajo conexión `read_only=True`.
  * **Modo Dual:** Integración con **Gemini 2.5 Flash** mediante API Key y motor semántico local con consultas avanzadas (`JOIN`, `CTE`, `LAG()`) para demostración sin dependencias externas.
* **Dashboard Interactivo (`app.py`):** Interfaz en **Streamlit** con auditoría de código SQL generado, gráficos automáticos en **Plotly** y Sandbox SQL protegido.

## Ejecución Local
```bash
pip install -r requirements.txt
python src/01_build_warehouse.py
python -m streamlit run app.py