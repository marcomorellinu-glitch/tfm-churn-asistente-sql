import pandas as pd
import pyodbc

df = pd.read_csv(r"C:\TFM\data\online_retail_II.csv", dtype=str, keep_default_na=False)
print("Filas raw:", len(df))

for col in df.columns:
    df[col] = df[col].str.replace('"', "", regex=False).str.strip()

col_cliente = "Customer ID" if "Customer ID" in df.columns else "Customer_ID"

df["factura"] = df["Invoice"]
df["codigo_producto"] = df["StockCode"].str.upper()
df["descripcion"] = df["Description"]
df["cantidad"] = pd.to_numeric(df["Quantity"], errors="coerce")
df["fecha_factura"] = pd.to_datetime(df["InvoiceDate"], errors="coerce")
df["precio_unitario"] = pd.to_numeric(df["Price"], errors="coerce")
df["cliente_id"] = df[col_cliente].str.replace(r"\.0$", "", regex=True)
df["pais"] = df["Country"]

codigos_excluir = {"POST", "D", "M", "BANK CHARGES", "B", "PADS", "DOT", "CRUK", "TEST001", "TEST002"}
palabras_excluir = ("POSTAGE", "COMMISSION", "ADJUST", "MANUAL", "CARRIAGE", "BANK CHARGES")

mask = (
    (df["cliente_id"] != "")
    & df["cantidad"].notna()
    & df["fecha_factura"].notna()
    & df["precio_unitario"].notna()
    & (df["precio_unitario"] > 0)
    & (~df["codigo_producto"].isin(codigos_excluir))
    & (~df["descripcion"].str.upper().str.contains("|".join(palabras_excluir), regex=True, na=False))
)

ventas = df.loc[mask, [
    "factura", "codigo_producto", "descripcion", "cantidad",
    "fecha_factura", "precio_unitario", "cliente_id", "pais"
]].copy()
ventas["cantidad"] = ventas["cantidad"].astype(int)
ventas["importe_linea"] = (ventas["cantidad"] * ventas["precio_unitario"]).round(4)
ventas["es_devolucion"] = ventas["factura"].str.upper().str.startswith("C").astype(int)
ventas = ventas.drop_duplicates().reset_index(drop=True)

ventas = ventas[[
    "factura", "codigo_producto", "descripcion", "cantidad",
    "fecha_factura", "precio_unitario", "importe_linea",
    "es_devolucion", "cliente_id", "pais"
]]

por_cliente = ventas.groupby("cliente_id", as_index=False).agg(
    primera_compra=("fecha_factura", "min"),
    ultima_compra=("fecha_factura", "max"),
    num_facturas=("factura", "nunique"),
    num_lineas=("factura", "count"),
    num_lineas_devolucion=("es_devolucion", "sum"),
    gasto_total=("importe_linea", "sum"),
)

pais_cliente = (
    ventas.groupby(["cliente_id", "pais"], as_index=False)
    .agg(n=("factura", "count"), ult=("fecha_factura", "max"))
    .sort_values(["cliente_id", "n", "ult", "pais"], ascending=[True, False, False, True])
    .drop_duplicates("cliente_id")[["cliente_id", "pais"]]
)

clientes = por_cliente.merge(pais_cliente, on="cliente_id", how="inner")
clientes = clientes[[
    "cliente_id", "pais", "primera_compra", "ultima_compra",
    "num_facturas", "num_lineas", "num_lineas_devolucion", "gasto_total"
]]

print(f"Ventas limpias: {len(ventas)} | Clientes: {len(clientes)} | Hasta: {ventas['fecha_factura'].max()}")

conn = pyodbc.connect(
    "DRIVER={ODBC Driver 18 for SQL Server};SERVER=.\\SQLEXPRESS;DATABASE=tfm;Trusted_Connection=yes;TrustServerCertificate=yes;",
    autocommit=False
)
cur = conn.cursor()

cur.execute("IF OBJECT_ID('dbo.ventas', 'U') IS NOT NULL DROP TABLE dbo.ventas;")
cur.execute("""
CREATE TABLE dbo.ventas (
    factura VARCHAR(50),
    codigo_producto VARCHAR(50),
    descripcion VARCHAR(500),
    cantidad INT,
    fecha_factura DATETIME2,
    precio_unitario DECIMAL(18, 4),
    importe_linea DECIMAL(18, 4),
    es_devolucion INT,
    cliente_id VARCHAR(50),
    pais VARCHAR(100)
);
""")
conn.commit()

rows_v = [
    (
        str(r.factura), str(r.codigo_producto), str(r.descripcion)[:500],
        int(r.cantidad), r.fecha_factura.to_pydatetime(),
        float(r.precio_unitario), float(r.importe_linea),
        int(r.es_devolucion), str(r.cliente_id), str(r.pais)[:100]
    )
    for r in ventas.itertuples(index=False)
]

lote = 50000
for i in range(0, len(rows_v), lote):
    cur.executemany("INSERT INTO dbo.ventas VALUES (?,?,?,?,?,?,?,?,?,?)", rows_v[i:i+lote])
    conn.commit()
    print(f"Insertadas {min(i+lote, len(rows_v))}/{len(rows_v)} filas en dbo.ventas")

cur.execute("IF OBJECT_ID('dbo.clientes', 'U') IS NOT NULL DROP TABLE dbo.clientes;")
cur.execute("""
CREATE TABLE dbo.clientes (
    cliente_id VARCHAR(50),
    pais VARCHAR(100),
    primera_compra DATETIME2,
    ultima_compra DATETIME2,
    num_facturas INT,
    num_lineas INT,
    num_lineas_devolucion INT,
    gasto_total DECIMAL(18, 4)
);
""")
conn.commit()

rows_c = [
    (
        str(r.cliente_id), str(r.pais)[:100],
        r.primera_compra.to_pydatetime(), r.ultima_compra.to_pydatetime(),
        int(r.num_facturas), int(r.num_lineas),
        int(r.num_lineas_devolucion), float(r.gasto_total)
    )
    for r in clientes.itertuples(index=False)
]
cur.executemany("INSERT INTO dbo.clientes VALUES (?,?,?,?,?,?,?,?)", rows_c)
conn.commit()

cur.close()
conn.close()
print("Subida a SQL Server completada.")
