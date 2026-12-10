import os
import re
import duckdb
import pandas as pd

try:
    from google import genai
    HAS_GENAI = True
except ImportError:
    HAS_GENAI = False


FORBIDDEN_KEYWORDS = re.compile(
    r"\b(DROP|DELETE|UPDATE|INSERT|ALTER|TRUNCATE|CREATE|REPLACE|EXEC|ATTACH|DETACH|COPY)\b",
    re.IGNORECASE,
)


def get_database_schema(db_path: str = "data/finanzas_peru.duckdb") -> str:
    con = duckdb.connect(db_path, read_only=True)
    tables = con.execute("SHOW TABLES").fetchdf()["name"].tolist()
    schema_lines = []
    for table in tables:
        cols = con.execute(f"DESCRIBE {table}").fetchdf()
        col_defs = ", ".join(f"{r['column_name']} ({r['column_type']})" for _, r in cols.iterrows())
        schema_lines.append(f"- {table}: {col_defs}")
    con.close()
    return "\n".join(schema_lines)


def validate_read_only_sql(sql: str) -> tuple[bool, str]:
    cleaned = sql.strip().rstrip(";").strip()
    if not cleaned:
        return False, "La consulta SQL está vacía."
    if ";" in cleaned:
        return False, "Bloqueado por seguridad: no se permiten múltiples sentencias SQL."
    if not re.match(r"^(SELECT|WITH)\b", cleaned, re.IGNORECASE):
        return False, "Bloqueado por seguridad: solo se permiten consultas de lectura (SELECT / WITH)."
    match = FORBIDDEN_KEYWORDS.search(cleaned)
    if match:
        return False, f"Bloqueado por seguridad: palabra reservada prohibida ({match.group(1).upper()})."
    return True, cleaned


def execute_safe_sql(sql: str, db_path: str = "data/finanzas_peru.duckdb") -> pd.DataFrame:
    is_safe, result = validate_read_only_sql(sql)
    if not is_safe:
        raise ValueError(result)
    con = duckdb.connect(db_path, read_only=True)
    try:
        df = con.execute(result).fetchdf()
    finally:
        con.close()
    return df


def _fallback_semantic_sql(question: str) -> tuple[str, str]:
    q = question.lower()

    if "sucursal" in q or "ciudad" in q or "agencia" in q or "region" in q:
        sql = """
SELECT
    s.ciudad,
    s.nombre_sucursal,
    COUNT(t.transaccion_id) AS operaciones,
    ROUND(SUM(t.monto_pen), 2) AS volumen_total_pen,
    ROUND(SUM(t.comision_pen), 2) AS comisiones_pen
FROM fact_transacciones t
JOIN dim_clientes c ON t.cliente_id = c.cliente_id
JOIN dim_sucursales s ON c.sucursal_id = s.sucursal_id
WHERE t.estado = 'Completada'
GROUP BY s.ciudad, s.nombre_sucursal
ORDER BY volumen_total_pen DESC
""".strip()
        explanation = "Desempeño financiero por ciudad y agencia ordenando por volumen total colocado en soles (operaciones completadas)."

    elif "mora" in q or "riesgo" in q or "rechazada" in q or "estado" in q:
        sql = """
SELECT
    p.nombre_producto,
    COUNT(*) AS total_operaciones,
    SUM(CASE WHEN t.estado = 'En Mora' THEN 1 ELSE 0 END) AS operaciones_mora,
    ROUND(100.0 * SUM(CASE WHEN t.estado = 'En Mora' THEN 1 ELSE 0 END) / COUNT(*), 2) AS tasa_mora_pct,
    ROUND(SUM(CASE WHEN t.estado = 'En Mora' THEN t.monto_pen ELSE 0 END), 2) AS monto_en_mora_pen
FROM fact_transacciones t
JOIN dim_productos p ON t.producto_id = p.producto_id
GROUP BY p.nombre_producto
ORDER BY monto_en_mora_pen DESC
""".strip()
        explanation = "Análisis de morosidad por producto financiero mostrando tasa de mora porcentual y exposición monetaria en soles."

    elif "mes" in q or "evolucion" in q or "tendencia" in q or "mensual" in q:
        sql = """
WITH mensual AS (
    SELECT
        STRFTIME(fecha_operacion, '%Y-%m') AS periodo,
        COUNT(*) AS operaciones,
        ROUND(SUM(monto_pen) / 1e6, 2) AS volumen_millones_pen,
        ROUND(SUM(comision_pen), 2) AS comisiones_pen
    FROM fact_transacciones
    WHERE estado = 'Completada'
    GROUP BY 1
)
SELECT
    periodo,
    operaciones,
    volumen_millones_pen,
    comisiones_pen,
    ROUND(volumen_millones_pen - LAG(volumen_millones_pen) OVER (ORDER BY periodo), 2) AS var_mensual_millones
FROM mensual
ORDER BY periodo
""".strip()
        explanation = "Evolución mensual de colocaciones y comisiones utilizando CTE y función de ventana LAG() para variación intermensual."

    elif "canal" in q or "digital" in q or "app" in q or "segmento" in q:
        sql = """
SELECT
    c.segmento,
    t.canal,
    COUNT(*) AS transacciones,
    ROUND(AVG(t.monto_pen), 2) AS ticket_promedio_pen,
    ROUND(SUM(t.comision_pen), 2) AS comisiones_pen
FROM fact_transacciones t
JOIN dim_clientes c ON t.cliente_id = c.cliente_id
WHERE t.estado = 'Completada'
GROUP BY c.segmento, t.canal
ORDER BY comisiones_pen DESC
""".strip()
        explanation = "Cruce de segmento de cliente por canal transaccional evaluando ticket promedio y generación de comisiones."

    elif "cliente" in q or "quien" in q or "quién" in q or "gasto" in q or "top" in q:
        sql = """
SELECT
    c.cliente_id,
    c.segmento,
    s.ciudad,
    COUNT(t.transaccion_id) AS operaciones,
    ROUND(SUM(t.monto_pen), 2) AS monto_total_pen,
    ROUND(SUM(t.comision_pen), 2) AS comisiones_generadas_pen
FROM fact_transacciones t
JOIN dim_clientes c ON t.cliente_id = c.cliente_id
JOIN dim_sucursales s ON c.sucursal_id = s.sucursal_id
WHERE t.estado = 'Completada'
GROUP BY c.cliente_id, c.segmento, s.ciudad
ORDER BY monto_total_pen DESC
LIMIT 15
""".strip()
        explanation = "Top 15 clientes con mayor volumen transaccional completado en soles, incluyendo segmento y ciudad."

    else:
        sql = """
SELECT
    p.nombre_producto,
    p.categoria,
    COUNT(t.transaccion_id) AS operaciones_completadas,
    ROUND(SUM(t.monto_pen) / 1e6, 2) AS volumen_millones_pen,
    ROUND(SUM(t.comision_pen), 2) AS ingresos_comisiones_pen,
    ROUND(AVG(t.monto_pen), 2) AS ticket_promedio_pen
FROM fact_transacciones t
JOIN dim_productos p ON t.producto_id = p.producto_id
WHERE t.estado = 'Completada'
GROUP BY p.nombre_producto, p.categoria
ORDER BY ingresos_comisiones_pen DESC
""".strip()
        explanation = "Resumen ejecutivo por producto financiero ordenado por ingresos de comisiones y volumen colocado en millones de soles."

    return sql, explanation


def generate_sql_from_question(
    question: str,
    api_key: str | None = None,
    db_path: str = "data/finanzas_peru.duckdb"
) -> dict:
    effective_key = (api_key or os.getenv("GEMINI_API_KEY", "")).strip()

    if effective_key and HAS_GENAI:
        schema = get_database_schema(db_path)
        prompt = f"""
Eres un Arquitecto de Datos Senior en un banco en Perú. Convierte la pregunta del usuario en una consulta SQL válida para DuckDB.
Reglas estrictas:
1. Devuelve ÚNICAMENTE la consulta SQL (sin bloques markdown ```sql ni texto adicional).
2. Usa exclusivamente sentencias SELECT o WITH (solo lectura).
3. Todas las cifras monetarias están en Soles (PEN). Usa alias claros en español.

Esquema disponible:
{schema}

Pregunta de negocio: {question}
""".strip()
        try:
            client = genai.Client(api_key=effective_key)
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt
            )
            raw_sql = response.text.strip().removeprefix("```sql").removeprefix("```").removesuffix("```").strip()
            df = execute_safe_sql(raw_sql, db_path)
            return {
                "mode": "LLM en Vivo (Gemini 2.5 Flash)",
                "sql": raw_sql,
                "explanation": "Consulta SQL generada dinámicamente mediante introspección de esquema y validada por el guardrail de solo lectura.",
                "data": df
            }
        except Exception as exc:
            sql, explanation = _fallback_semantic_sql(question)
            df = execute_safe_sql(sql, db_path)
            return {
                "mode": f"Motor Analítico Local (Fallback por error API: {exc})",
                "sql": sql,
                "explanation": explanation,
                "data": df
            }

    sql, explanation = _fallback_semantic_sql(question)
    df = execute_safe_sql(sql, db_path)
    return {
        "mode": "Motor Semántico SQL (Modo Demo sin API Key)",
        "sql": sql,
        "explanation": explanation,
        "data": df
    }


if __name__ == "__main__":
    print("=== ESQUEMA DETECTADO EN DUCKDB ===")
    print(get_database_schema())

    print("\n=== PRUEBA DE CONSULTA ANALÍTICA (TOP CLIENTES) ===")
    res = generate_sql_from_question("¿Quién gastó más?")
    print(f"Modo: {res['mode']}")
    print(res["sql"])
    print("\nResultado (primeras 5 filas):")
    print(res["data"].head().to_string(index=False))

    print("\n=== PRUEBA DE GUARDRAIL DE SEGURIDAD ===")
    ok, msg = validate_read_only_sql("DROP TABLE fact_transacciones;")
    print(f"Validación DROP TABLE -> Permitido: {ok} | Mensaje: {msg}")