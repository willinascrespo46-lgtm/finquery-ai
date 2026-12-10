import os
import duckdb
import numpy as np
import pandas as pd


def build_financial_warehouse(db_path: str = "data/finanzas_peru.duckdb", seed: int = 42):
    rng = np.random.default_rng(seed)
    os.makedirs(os.path.dirname(db_path), exist_ok=True)

    # 1. Dimension Sucursales
    sucursales = pd.DataFrame([
        {"sucursal_id": 1, "nombre_sucursal": "Agencia San Isidro", "ciudad": "Lima", "region": "Costa"},
        {"sucursal_id": 2, "nombre_sucursal": "Agencia Miraflores", "ciudad": "Lima", "region": "Costa"},
        {"sucursal_id": 3, "nombre_sucursal": "Agencia Los Olivos", "ciudad": "Lima", "region": "Costa"},
        {"sucursal_id": 4, "nombre_sucursal": "Agencia SJL", "ciudad": "Lima", "region": "Costa"},
        {"sucursal_id": 5, "nombre_sucursal": "Agencia Yanahuara", "ciudad": "Arequipa", "region": "Sur"},
        {"sucursal_id": 6, "nombre_sucursal": "Agencia El Golf", "ciudad": "Trujillo", "region": "Norte"},
        {"sucursal_id": 7, "nombre_sucursal": "Agencia Grau", "ciudad": "Piura", "region": "Norte"},
        {"sucursal_id": 8, "nombre_sucursal": "Agencia Wanchaq", "ciudad": "Cusco", "region": "Sur"},
    ])

    # 2. Dimension Productos Financieros
    productos = pd.DataFrame([
        {"producto_id": 101, "nombre_producto": "Préstamo Personal", "categoria": "Crédito Consumo", "tasa_interes_anual": 0.285},
        {"producto_id": 102, "nombre_producto": "Tarjeta de Crédito", "categoria": "Crédito Consumo", "tasa_interes_anual": 0.420},
        {"producto_id": 103, "nombre_producto": "Crédito MYPE", "categoria": "Banca Empresa", "tasa_interes_anual": 0.240},
        {"producto_id": 104, "nombre_producto": "Crédito Hipotecario", "categoria": "Largo Plazo", "tasa_interes_anual": 0.089},
        {"producto_id": 105, "nombre_producto": "Depósito a Plazo", "categoria": "Pasivos", "tasa_interes_anual": 0.055},
    ])

    # 3. Dimension Clientes (5,000 clientes)
    n_clientes = 5000
    clientes = pd.DataFrame({
        "cliente_id": np.arange(10001, 10001 + n_clientes),
        "segmento": rng.choice(["Retail", "Pyme", "Corporativo"], size=n_clientes, p=[0.65, 0.25, 0.10]),
        "edad": rng.integers(21, 70, size=n_clientes),
        "sucursal_id": rng.choice(sucursales["sucursal_id"], size=n_clientes),
        "fecha_alta": pd.to_datetime("2022-01-01") + pd.to_timedelta(rng.integers(0, 1100, size=n_clientes), unit="D")
    })

    # 4. Tabla de Hechos: Transacciones / Operaciones (60,000 registros)
    n_tx = 60000
    fechas_tx = pd.date_range("2025-01-01", "2026-11-30", freq="h")
    tx_cliente = rng.choice(clientes["cliente_id"], size=n_tx)
    tx_producto = rng.choice(productos["producto_id"], size=n_tx, p=[0.30, 0.35, 0.18, 0.05, 0.12])
    tx_canal = rng.choice(["App Móvil", "Agencia", "Web", "Billetera Digital"], size=n_tx, p=[0.48, 0.20, 0.17, 0.15])
    tx_estado = rng.choice(["Completada", "En Mora", "Rechazada"], size=n_tx, p=[0.84, 0.10, 0.06])

    # Montos coherentes por tipo de producto (en Soles PEN)
    base_monto = np.where(
        tx_producto == 104, rng.uniform(120000, 480000, size=n_tx),
        np.where(tx_producto == 103, rng.uniform(8000, 95000, size=n_tx),
                 np.where(tx_producto == 101, rng.uniform(1500, 35000, size=n_tx),
                          rng.uniform(250, 15000, size=n_tx)))
    )
    monto_pen = np.round(base_monto, 2)
    comision_pen = np.round(monto_pen * rng.uniform(0.002, 0.015, size=n_tx), 2)

    transacciones = pd.DataFrame({
        "transaccion_id": np.arange(1, n_tx + 1),
        "fecha_operacion": np.sort(rng.choice(fechas_tx, size=n_tx)),
        "cliente_id": tx_cliente,
        "producto_id": tx_producto,
        "canal": tx_canal,
        "estado": tx_estado,
        "monto_pen": monto_pen,
        "comision_pen": comision_pen
    })

    if os.path.exists(db_path):
        os.remove(db_path)

    con = duckdb.connect(db_path)
    con.execute("CREATE TABLE dim_sucursales AS SELECT * FROM sucursales")
    con.execute("CREATE TABLE dim_productos AS SELECT * FROM productos")
    con.execute("CREATE TABLE dim_clientes AS SELECT * FROM clientes")
    con.execute("CREATE TABLE fact_transacciones AS SELECT * FROM transacciones")

    summary = con.execute("""
        SELECT
            COUNT(*) AS total_operaciones,
            ROUND(SUM(monto_pen) / 1e6, 2) AS volumen_millones_pen,
            ROUND(SUM(comision_pen), 2) AS ingresos_comisiones_pen
        FROM fact_transacciones
        WHERE estado = 'Completada'
    """).fetchdf()
    con.close()

    print(f"Data Warehouse creado en: {db_path}")
    print(summary.to_string(index=False))


if __name__ == "__main__":
    build_financial_warehouse()