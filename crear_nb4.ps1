import json, nbformat as nbf

nb = nbf.v4.new_notebook()

c1 = nbf.v4.new_code_cell("""import numpy as np
import pandas as pd
import pyodbc
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.compose import ColumnTransformer
import xgboost as xgb
import matplotlib.pyplot as plt

print("Librerias cargadas correctamente.")
""")

c2 = nbf.v4.new_code_cell("""conn = pyodbc.connect(
    "DRIVER={ODBC Driver 18 for SQL Server};SERVER=.\\\\SQLEXPRESS;DATABASE=tfm;Trusted_Connection=yes;TrustServerCertificate=yes;"
)
ventas = pd.read_sql(
    "SELECT factura, codigo_producto, fecha_factura, importe_linea, es_devolucion, cliente_id, pais FROM dbo.ventas",
    conn
)
conn.close()
ventas["fecha_factura"] = pd.to_datetime(ventas["fecha_factura"])
ventas["anio_mes"] = ventas["fecha_factura"].dt.year * 100 + ventas["fecha_factura"].dt.month

def build_cutoff_df(df_ventas, cutoff_str):
    c = pd.Timestamp(cutoff_str)
    obs = df_ventas[(df_ventas["fecha_factura"] >= c - pd.Timedelta(days=365)) & (df_ventas["fecha_factura"] < c)]
    val = obs[obs["es_devolucion"] == 0]
    if val.empty:
        return pd.DataFrame()

    agg = val.groupby("cliente_id", as_index=False).agg(
        ultima_compra=("fecha_factura", "max"),
        num_compras=("factura", "nunique"),
        productos_distintos=("codigo_producto", "nunique"),
        meses_activos=("anio_mes", "nunique"),
    )
    gasto = obs.groupby("cliente_id", as_index=False)["importe_linea"].sum().rename(columns={"importe_linea": "gasto_neto"})
    dev = obs.groupby("cliente_id", as_index=False).agg(
        n_dev=("es_devolucion", "sum"),
        n_tot=("factura", "count")
    )
    dev["ratio_devoluciones"] = np.where(dev["n_tot"] > 0, dev["n_dev"] / dev["n_tot"], 0.0)

    primera = df_ventas[df_ventas["fecha_factura"] < c].groupby("cliente_id", as_index=False)["fecha_factura"].min().rename(columns={"fecha_factura": "primera_compra_hist"})

    pais_df = (
        obs.groupby(["cliente_id", "pais"], as_index=False)
        .agg(n=("factura", "count"), ult=("fecha_factura", "max"))
        .sort_values(["cliente_id", "n", "ult", "pais"], ascending=[True, False, False, True])
        .drop_duplicates("cliente_id")[["cliente_id", "pais"]]
    )

    fut = df_ventas[
        (df_ventas["fecha_factura"] >= c)
        & (df_ventas["fecha_factura"] < c + pd.Timedelta(days=90))
        & (df_ventas["es_devolucion"] == 0)
    ]
    vuelven = set(fut["cliente_id"].unique())

    out = agg.merge(gasto, on="cliente_id", how="left").merge(dev[["cliente_id", "ratio_devoluciones"]], on="cliente_id", how="left").merge(primera, on="cliente_id", how="inner").merge(pais_df, on="cliente_id", how="inner")
    out["recencia_dias"] = (c - out["ultima_compra"]).dt.days
    out["antiguedad_dias"] = (c - out["primera_compra_hist"]).dt.days
    out["ticket_medio"] = np.where(out["num_compras"] > 0, out["gasto_neto"] / out["num_compras"], 0.0)
    out["churn"] = (~out["cliente_id"].isin(vuelven)).astype(int)
    out["fecha_corte"] = cutoff_str

    cols = [
        "cliente_id", "fecha_corte", "recencia_dias", "num_compras", "gasto_neto",
        "ticket_medio", "productos_distintos", "meses_activos", "ratio_devoluciones",
        "antiguedad_dias", "pais", "churn"
    ]
    return out[cols]

df_train = pd.concat([
    build_cutoff_df(ventas, "2011-03-01"),
    build_cutoff_df(ventas, "2011-06-01"),
], ignore_index=True)

df_test = build_cutoff_df(ventas, "2011-09-09")

features_num = ["recencia_dias", "num_compras", "gasto_neto", "ticket_medio", "productos_distintos", "meses_activos", "ratio_devoluciones", "antiguedad_dias"]
features_cat = ["pais"]
target = "churn"

X_train, y_train = df_train[features_num + features_cat], df_train[target]
X_test, y_test = df_test[features_num + features_cat], df_test[target]

print(f"Train (2011-03-01 y 2011-06-01): {len(df_train)} filas | churn={y_train.mean():.2%}")
print(f"Test  (2011-09-09):              {len(df_test)} filas | churn={y_test.mean():.2%}")
""")

c3 = nbf.v4.new_code_cell("""pre = ColumnTransformer([
    ("num", StandardScaler(), features_num),
    ("cat", OneHotEncoder(handle_unknown="ignore"), features_cat),
])
print("Preprocesador listo.")
""")

c4 = nbf.v4.new_code_cell("""def lift_top_k(y_true, y_score, k=0.10):
    n = len(y_true)
    top_n = max(1, int(np.ceil(n * k)))
    order = np.argsort(-np.asarray(y_score))
    tasa_top = np.mean(np.asarray(y_true)[order[:top_n]])
    tasa_base = np.mean(y_true)
    return tasa_top / tasa_base if tasa_base > 0 else np.nan

def evaluar_modelo(nombre, y_true, y_score):
    return {
        "Modelo": nombre,
        "ROC_AUC": round(roc_auc_score(y_true, y_score), 4),
        "PR_AUC": round(average_precision_score(y_true, y_score), 4),
        "Lift_Top_10pct": round(lift_top_k(y_true, y_score, 0.10), 2),
    }

print("Funciones de metricas listas.")
""")

c5 = nbf.v4.new_code_cell("""# Baseline 1: Regla de recencia (mas dias sin comprar = mayor puntuacion de riesgo)
score_recencia = X_test["recencia_dias"].astype(float).values

# Baseline 2: Regresion logistica
clf_lr = make_pipeline(pre, LogisticRegression(max_iter=1000, random_state=42))
clf_lr.fit(X_train, y_train)
score_lr = clf_lr.predict_proba(X_test)[:, 1]

print("Baselines entrenados.")
""")

c6 = nbf.v4.new_code_cell("""# Modelo 3: XGBoost
X_train_xgb = pd.get_dummies(X_train, columns=features_cat, drop_first=False)
X_test_xgb = pd.get_dummies(X_test, columns=features_cat, drop_first=False)
X_test_xgb = X_test_xgb.reindex(columns=X_train_xgb.columns, fill_value=0)

clf_xgb = xgb.XGBClassifier(
    n_estimators=200,
    max_depth=4,
    learning_rate=0.05,
    subsample=0.8,
    colsample_bytree=0.8,
    eval_metric="logloss",
    random_state=42,
)
clf_xgb.fit(X_train_xgb, y_train)
score_xgb = clf_xgb.predict_proba(X_test_xgb)[:, 1]

comparativa = pd.DataFrame([
    evaluar_modelo("Regla Recencia (Baseline)", y_test.values, score_recencia),
    evaluar_modelo("Regresion Logistica", y_test.values, score_lr),
    evaluar_modelo("XGBoost", y_test.values, score_xgb),
])
display(comparativa)
""")

c7 = nbf.v4.new_code_cell("""# Tabla y grafico de deciles usando el mejor modelo (o XGBoost)
df_dec = pd.DataFrame({
    "y_true": y_test.values,
    "score_xgb": score_xgb,
    "score_lr": score_lr,
    "score_rec": score_recencia,
})
df_dec["decil"] = pd.qcut(df_dec["score_xgb"].rank(method="first"), q=10, labels=range(1, 11))

tabla_deciles = df_dec.groupby("decil", observed=False).agg(
    clientes=("y_true", "count"),
    churn_tasa=("y_true", "mean"),
    score_medio_xgb=("score_xgb", "mean"),
).reset_index()
tabla_deciles["churn_pct"] = (tabla_deciles["churn_tasa"] * 100).round(2)
display(tabla_deciles[["decil", "clientes", "churn_pct", "score_medio_xgb"]])

plt.figure(figsize=(8, 4))
plt.bar(tabla_deciles["decil"].astype(str), tabla_deciles["churn_pct"])
plt.xlabel("Decil de riesgo (1 = mayor riesgo, 10 = menor riesgo)")
plt.ylabel("Tasa real de churn (%)")
plt.title("Churn real por decil de riesgo (Test: 2011-09-09)")
plt.tight_layout()
plt.show()
""")

nb.cells = [c1, c2, c3, c4, c5, c6, c7]
with open(r"C:\TFM\04_modelo_churn.ipynb", "w", encoding="utf-8") as f:
    nbf.write(nb, f)
print("Notebook 04_modelo_churn.ipynb creado.")
