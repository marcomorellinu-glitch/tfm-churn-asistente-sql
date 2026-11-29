import pandas as pd
import pyodbc

conn = pyodbc.connect(
    "DRIVER={ODBC Driver 18 for SQL Server};SERVER=.\\SQLEXPRESS;DATABASE=tfm;Trusted_Connection=yes;TrustServerCertificate=yes;"
)
ventas = pd.read_sql(
    "SELECT factura, codigo_producto, fecha_factura, importe_linea, es_devolucion, cliente_id, pais FROM dbo.ventas",
    conn
)
conn.close()

ventas["fecha_factura"] = pd.to_datetime(ventas["fecha_factura"])
ventas["anio_mes"] = ventas["fecha_factura"].dt.year * 100 + ventas["fecha_factura"].dt.month

cortes = [
    pd.Timestamp("2011-03-01"),
    pd.Timestamp("2011-06-01"),
    pd.Timestamp("2011-09-09"),
]

print("=== CHURN POR FECHA DE CORTE ===")
for c in cortes:
    obs = ventas[(ventas["fecha_factura"] >= c - pd.Timedelta(days=365)) & (ventas["fecha_factura"] < c)]
    val = obs[obs["es_devolucion"] == 0]
    clientes_activos = val["cliente_id"].unique()

    fut = ventas[
        (ventas["fecha_factura"] >= c)
        & (ventas["fecha_factura"] < c + pd.Timedelta(days=90))
        & (ventas["es_devolucion"] == 0)
    ]
    vuelven = set(fut["cliente_id"].unique())

    total = len(clientes_activos)
    churn_1 = sum(1 for cid in clientes_activos if cid not in vuelven)
    churn_0 = total - churn_1
    pct = 100.0 * churn_1 / total if total else 0.0
    print(f"{c.strftime('%Y-%m-%d')} | activos_0: {churn_0} | churn_1: {churn_1} | total: {total} | pct_churn: {pct:.2f}%")

print("\n=== INTERVALOS ENTRE COMPRAS (REGLA 90 DIAS) ===")
pedidos = (
    ventas[ventas["es_devolucion"] == 0]
    .groupby(["cliente_id", "factura"], as_index=False)["fecha_factura"]
    .min()
    .sort_values(["cliente_id", "fecha_factura", "factura"])
)
pedidos["prev_fecha"] = pedidos.groupby("cliente_id")["fecha_factura"].shift(1)
pedidos["dias"] = (pedidos["fecha_factura"] - pedidos["prev_fecha"]).dt.days
recompras = pedidos[pedidos["dias"].notna() & (pedidos["dias"] >= 0)]

media_dias = recompras["dias"].mean()
menos_90 = int((recompras["dias"] < 90).sum())
total_r = len(recompras)
pct_90 = 100.0 * menos_90 / total_r if total_r else 0.0
print(f"Total recompras: {total_r} | Media dias: {media_dias:.2f} | <90d: {menos_90} ({pct_90:.2f}%)")
