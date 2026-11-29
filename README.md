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
![Explicación SHAP](docs/capturas/02_explicacion_shap.png)

### 3. Guardrail de seguridad ante orden de borrado
![Rechazo guardrail](docs/capturas/03_rechazo_guardrail.png)