# Predicción de Abandono (Churn) y Asistente Conversacional Text-to-SQL

Trabajo de Fin de Máster (Data Science & IA) enfocado en la predicción del riesgo de abandono de clientes (churn a 90 días), su explicabilidad mediante 9 variables con valores SHAP traducidos a negocio y su consulta en lenguaje natural sobre SQL Server (en acceso de solo lectura) mediante un asistente conversacional con guardrails y gráficos interactivos.

## Enfoque técnico y validación
- **Snapshots temporales y validación cruzada temporal:** construcción de cortes históricos (`build_cutoff_df` con ventana de observación de 365 días y etiqueta de churn a 90 días), entrenamiento multi-corte (`2011-03-01` y `2011-06-01`), validación cruzada temporal *expanding window* (`2010-12-01`, `2011-03-01`, `2011-06-01`, `2011-09-09`) y test temporal en `2011-09-09`.
- **Modelo y explicabilidad:** XGBoost con optimización de hiperparámetros y 9 variables explicativas traducidas a términos de negocio mediante valores SHAP.
- **Datos y visualización:** exportación del scoring y explicabilidad al corte `2011-12-09` en SQL Server (`dbo.v_clientes_riesgo` con 4.270 clientes y 36 países, y `dbo.v_explicaciones` con 38.430 registros SHAP) y gráficos interactivos en Streamlit con Altair.

## Estructura del repositorio
- `src/app.py`: demo en Streamlit (chat, selector de modo, preguntas rápidas y gráficos interactivos con Altair).
- `src/asistente.py`: motor Text-to-SQL (básico, con reintento y tool-calling) y guardrails sobre SQL Server.
- `src/evaluar_asistente.py`: evaluación automatizada de preguntas en los 3 modos.
- `docs/bateria_50_preguntas_llm.md`: batería de preguntas de evaluación.
- `docs/capturas/`: capturas de pantalla de la aplicación y de las consultas.
- `04_modelo_churn.ipynb`: snapshots temporales, validación cruzada temporal, optimización de hiperparámetros, XGBoost y análisis SHAP.

## Resultados de evaluación (60 preguntas · 180 ejecuciones)

| Modo | Exactitud | Errores de ejecución | Alucinaciones | Latencia media |
| :--- | :---: | :---: | :---: | :---: |
| Text-to-SQL básico | 55/60 (91.7%) | 0 | 5 | 10.25s |
| Text-to-SQL con reintento | 53/60 (88.3%) | 1 | 6 | 9.38s |
| Tool-calling | 40/60 (66.7%) | 4 | 16 | 9.80s |

### Análisis de resultados por modo
- **Text-to-SQL básico (91.7% · 0 errores · 5 alucinaciones · 10.25s):** logra la mayor exactitud y cero errores de ejecución al consultar directamente las vistas SQL en un paso. Las 5 alucinaciones se concentran en consultas analíticas o de agregación SHAP donde la interpretación semántica del cálculo puede desviarse pese a ejecutarse sin error.
- **Text-to-SQL con reintento (88.3% · 1 error · 6 alucinaciones · 9.38s):** mejora ligeramente la latencia media, pero no supera al modo básico en esta batería (1 error y 6 alucinaciones), ya que un reintento no corrige por sí solo consultas que ejecutan sin error SQL pero responden con una lógica o filtro distinto al solicitado.
- **Tool-calling (66.7% · 4 errores · 16 alucinaciones · 9.80s):** muestra mayor fragilidad (4 errores y 16 alucinaciones) ante preguntas de agregación o cruce SHAP que no encajan de forma directa en las herramientas predefinidas (por ejemplo, cálculos de impacto SHAP promedio agrupado por variable para un segmento como los clientes de riesgo alto).

## Capturas de la aplicación

### Gráficos interactivos por país (riesgo, dispersión y SHAP)
![Gráficos en United Kingdom](docs/capturas/graficos_uk_riesgo_shap.png)
![Gráficos en Spain con Tool-calling](docs/capturas/graficos_spain_tool_calling.png)
![Gráficos en Italy con Text-to-SQL básico](docs/capturas/graficos_italy_sql_basico.png)

### Consultas conversacionales y explicabilidad SHAP
![Explicación SHAP por cliente](docs/capturas/chat_explicacion_cliente.png)
![Pregunta de mayor impacto SHAP en Francia](docs/capturas/pregunta_mayor_impacto_shap_francia.png)
![Comparativa de impacto SHAP entre modos](docs/capturas/chat_comparativa_modos_shap.png)

## Ejecución en local
1. Clonar el repositorio, crear entorno virtual e instalar dependencias.
2. Configurar conexión a SQL Server y clave de API del LLM.
3. Arrancar `streamlit run src/app.py` o ejecutar `python src/evaluar_asistente.py` para reproducir la evaluación.
