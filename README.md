# Predicción de Abandono (Churn) y Asistente Conversacional Text-to-SQL

Trabajo de Fin de Máster (Data Science & IA) sobre datos de comercio electrónico (Online Retail II, transacciones 2009–2011) para anticipar el abandono de clientes (churn, definido como 90 días sin compras válidas tras cada corte temporal con 365 días de historial). Mediante un modelo XGBoost explicado con valores SHAP sobre 9 variables traducidas a negocio, el proyecto prioriza acciones de retención y expone los resultados en una aplicación interactiva en Streamlit con gráficos y un asistente conversacional sobre SQL Server (en acceso de solo lectura) con guardrails y comparativa de modos (Text-to-SQL y tool-calling).

## Enfoque técnico y validación
- **Contexto de negocio y datos (e-commerce):** análisis transaccional sobre el dataset [Online Retail II](https://www.kaggle.com/datasets/mashlyn/online-retail-ii-uci) (2009–2011), con cortes históricos (`build_cutoff_df` con ventana de observación de 365 días y etiqueta de *churn* a 90 días).
- **9 variables del modelo y SHAP:** 
`recencia_dias`: días transcurridos desde la última compra válida
`num_compras`: número de compras válidas en la ventana de observación
`gasto_neto`: importe neto acumulado de compras
`ticket_medio`: gasto neto medio por compra
`productos_distintos`: variedad de referencias distintas adquiridas
`meses_activos`: número de meses con actividad de compra
`ratio_devoluciones`: proporción de devoluciones respecto a la actividad del cliente 
`antiguedad_dias`: antigüedad del cliente desde su primera compra observada
`pais`: país predominante del cliente
- **Snapshots temporales y validación cruzada temporal:** entrenamiento multi-corte (`2011-03-01` y `2011-06-01`), validación cruzada temporal *expanding window* (`2010-12-01`, `2011-03-01`, `2011-06-01`, `2011-09-09`) y test temporal en `2011-09-09`.
- **Modelo y explicabilidad:** XGBoost con optimización de hiperparámetros y las 9 variables explicativas traducidas a términos de negocio mediante valores SHAP.
- **Datos y visualización:** exportación del *scoring* y explicabilidad al corte `2011-12-09` en SQL Server (`dbo.v_clientes_riesgo` con 4.270 clientes y 36 países, y `dbo.v_explicaciones` con 38.430 registros SHAP) y gráficos interactivos en Streamlit con Altair.

## Estructura del repositorio
- [`src/app.py`](src/app.py): demo en Streamlit (chat, selector de modo, preguntas rápidas y gráficos interactivos con Altair).
- [`src/asistente.py`](src/asistente.py): motor Text-to-SQL (básico, con reintento y *tool-calling*) y *guardrails* sobre SQL Server.
- [`src/evaluar_asistente.py`](src/evaluar_asistente.py): evaluación automatizada de preguntas en los 3 modos.
- [`sql/`](sql/): scripts SQL (`01_carga_datos.sql`, `02_dataset_churn.sql`, `05_preparar_chat.sql`).
- [`docs/bateria_50_preguntas_llm.md`](docs/bateria_50_preguntas_llm.md): batería de preguntas de evaluación.
- [`docs/capturas/`](docs/capturas/): capturas de pantalla de la aplicación y de las consultas.
- [`04_modelo_churn.ipynb`](04_modelo_churn.ipynb): *snapshots* temporales, validación cruzada temporal, optimización de hiperparámetros, XGBoost y análisis SHAP.
- [`_archive_old/`](_archive_old/): scripts auxiliares previos (`agregar_paso5.py`, `comprobar_churn.py`, `hacer_nb4.py`, `limpiar_y_subir.py`).

## Resultados de evaluación (60 preguntas · 180 ejecuciones)

| Modo | Exactitud | Errores de ejecución | Alucinaciones | Latencia media |
| :--- | :---: | :---: | :---: | :---: |
| Text-to-SQL básico | 55/60 (91.7%) | 0 | 5 | 10.25s |
| Text-to-SQL con reintento | 53/60 (88.3%) | 1 | 6 | 9.38s |
| Tool-calling | 40/60 (66.7%) | 4 | 16 | 9.80s |

### Análisis de resultados y ejemplos reales por modo
- **Text-to-SQL básico (91.7% · 0 errores · 5 alucinaciones · 10.25s):** logra la mayor exactitud y cero errores de ejecución al consultar directamente las vistas SQL en un paso. Sus marcas de `alucinacion` en esta evaluación incluyen discrepancias de redondeo/precisión decimal frente al valor esperado pese a ejecutarse con SQL correcta (por ejemplo, ID 12: *"¿Cuál es la prob_churn máxima registrada en dbo.v_clientes_riesgo?"* -> ejecuta `SELECT MAX(prob_churn) ...` y responde `0.9537` frente a `0.95` esperado; ID 31: gasto medio en `France` con `nivel_riesgo = 'Alto'` -> `306.775` frente a `306.78`).
- **Text-to-SQL con reintento (88.3% · 1 error · 6 alucinaciones · 9.38s):** mejora ligeramente la latencia media, pero suma 1 error de ejecución y 6 alucinaciones. Presenta tanto fallos técnicos puntuales de conexión/resolución en la ejecución (por ejemplo, ID 27: *"¿Cuántos clientes con riesgo medio hay en Alemania?"* -> `Error: [Errno 11001] getaddrinfo failed`, `0.76s`) como diferencias de redondeo o desviaciones frente al valor esperado (ID 9: `391.697733` frente a `391.70` esperado en `gasto_neto` promedio de riesgo `Alto`).
- **Tool-calling (66.7% · 4 errores · 16 alucinaciones · 9.80s):** es el modo más propenso a errores y alucinaciones. Además de fallos de ejecución al encadenar herramientas (por ejemplo, ID 14 pidiendo los 3 clientes con mayor `prob_churn` usando `top_clientes_en_riesgo` y `explicar_cliente`, con `27.96s`), presenta alucinaciones de contenido en explicabilidad SHAP (por ejemplo, ID 17 sobre el cliente `13106`: atribuye el riesgo a `Gasto neto`, `Número de compras` y `Días desde última compra` en lugar de las variables SHAP reales `Ratio de devoluciones`, `Meses activos` y `Productos distintos`).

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
