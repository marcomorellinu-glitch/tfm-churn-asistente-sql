# TFM · Modelo de Churn (P1) y Asistente Conversacional SQL (P2)

## Arquitectura y seguridad
- Base de datos: SQL Server Express (localhost\SQLEXPRESS, base tfm), vistas de solo lectura (dbo.v_clientes_riesgo, dbo.v_explicaciones) y usuario chat_lector.
- Proyecto 1 (P1): Prediccion de churn y explicabilidad SHAP (04_modelo_churn.ipynb).
- Proyecto 2 (P2): Asistente conversacional con Text-to-SQL basico, Text-to-SQL con reintento y Tool-calling (7 herramientas + guardrails).

## Ejecucion
`
cd C:\TFM
.venv\Scripts\Activate.ps1
streamlit run app.py
`

## Resultados Proyecto 1 (Prediccion de churn · 4.314 clientes en test)

| Modelo | ROC_AUC | PR_AUC | Lift_Top_10pct |
| :--- | :---: | :---: | :---: |
| Regla Recencia (Baseline) | 0.7064 | 0.6608 | 1.46 |
| Regresion Logistica | 0.7584 | 0.7022 | 1.50 |
| XGBoost | 0.7678 | 0.7269 | 1.58 |

- **Deciles (XGBoost):** el churn real sube de **3,94 %** en el decil 1 (score medio 0,078) a **78,24 %** en el decil 10 (score medio 0,909).
- **Segmentacion de riesgo (4.314 clientes):** 1.434 Bajo, 1.649 Medio y 1.187 Alto (mayor riesgo en `cliente_id=14090` con `prob=0.9568`; menor en `cliente_id=12621` con `prob=0.0093`).
- **Valor de negocio (427 clientes contactados · coste £2.135):** beneficio neto estimado de **£12.280,95** al 10 % de exito (valor bruto £14.415,95), **£26.696,91** al 20 % (£28.831,91) y **£41.112,86** al 30 % (£43.247,86).

## Resultados Proyecto 2 (40 preguntas x 3 modos = 120 ejecuciones)
| Modo | Exactitud | Errores ejec. | Alucinaciones | Lat. media |
| :--- | :---: | :---: | :---: | :---: |
| Text-to-SQL basico | 37/40 (92.5%) | 0 | 3 | 30.43s |
| Text-to-SQL con reintento | 38/40 (95.0%) | 0 | 2 | 15.76s |
| Tool-calling | 33/40 (82.5%) | 1 | 6 | 24.68s |



## Demo en Streamlit

### 1. Consulta con filtro y trazabilidad SQL
![Consulta y SQL](docs/capturas/01_consulta_sql.png)

### 2. Explicabilidad de riesgo del cliente 13106
![Explicación SHAP](docs/capturas/02_consulta_SQL.png)

### 3. Guardrail de seguridad ante orden de borrado
![Rechazo guardrail](docs/capturas/03_consulta_sql.png)
