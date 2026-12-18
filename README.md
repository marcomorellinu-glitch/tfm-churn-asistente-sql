# Predicción de Abandono (Churn) y Asistente Conversacional Text-to-SQL

Trabajo de Fin de Máster (Data Science & IA) sobre datos de comercio electrónico ([Online Retail II](https://www.kaggle.com/datasets/mashlyn/online-retail-ii-uci), transacciones 2009–2011) para anticipar el abandono de clientes (*churn*, definido como 90 días sin compras válidas tras cada corte temporal con 365 días de historial). Mediante un modelo XGBoost explicado con valores SHAP sobre **9 variables** traducidas a negocio, el proyecto prioriza acciones de retención y expone los resultados en una aplicación interactiva en Streamlit con gráficos y un asistente conversacional sobre SQL Server (en acceso de solo lectura) con *guardrails* y comparativa de modos (Text-to-SQL y *tool-calling*).

Video Defensa Proyecto 1: [https://www.loom.com/share/fc882e04657f4f07a1c8c8c525b0fb15](https://www.loom.com/share/fc882e04657f4f07a1c8c8c525b0fb15)

Video Defensa Proyecto 2: [https://www.loom.com/share/aa28bff1b09d4b2dbb87bed23c24b042](https://www.loom.com/share/aa28bff1b09d4b2dbb87bed23c24b042)

Video Defensa Proyecto 3: [https://www.loom.com/share/39d206e8dff448c38bc8dd043a43f87d](https://www.loom.com/share/39d206e8dff448c38bc8dd043a43f87d)

## Del problema a la arquitectura técnica
En el comercio electrónico recurrente, esperar a que un cliente deje de comprar de forma definitiva encarece la recuperación y diluye el presupuesto comercial. Este TFM aborda el problema en dos bloques complementarios sobre el dataset [Online Retail II](https://www.kaggle.com/datasets/mashlyn/online-retail-ii-uci):

1. **Predicción de churn y valor de negocio (P1):** construcción de *snapshots* temporales (`build_cutoff_df` con 365 días de observación y ventana futura de 90 días), validación cruzada temporal *expanding window* (`2010-12-01`, `2011-03-01`, `2011-06-01`, `2011-09-09`), optimización de hiperparámetros en XGBoost, explicabilidad con valores SHAP sobre **9 variables** (`recencia_dias`, `num_compras`, `gasto_neto`, `ticket_medio`, `productos_distintos`, `meses_activos`, `ratio_devoluciones`, `antiguedad_dias` y `pais`) traducidas a acciones comerciales y simulación económica de campañas de retención.
2. **Consulta analítica en lenguaje natural (P2):** publicación del *scoring* y la explicabilidad al corte `2011-12-09` en SQL Server (`dbo.v_clientes_riesgo` con 4.270 clientes y 36 países, y `dbo.v_explicaciones` con 38.430 registros SHAP) bajo un usuario de solo lectura (`chat_lector`), consultados mediante un asistente con *guardrails* en tres modos (Text-to-SQL básico, Text-to-SQL con reintento y *tool-calling*) y visualizados en Streamlit con Altair.

### Justificación metodológica clave
- **Validación *expanding window* frente a K-Fold aleatorio:** en series transaccionales con estacionalidad y dependencia temporal, mezclar periodos provoca *data leakage* hacia el pasado; entrenar con el histórico acumulado previo y evaluar en cortes futuros refleja el comportamiento real en producción.
- **Lectura de métricas según estacionalidad:** en el corte `2011-09-09`, el `PR-AUC` (0,7381) es menor que en `2011-06-01` (0,8472) porque cae la prevalencia de *churn* al 49,58 % por la dinámica previa al Q4, mientras que el `Lift_Top_10pct` sube a 1,66, confirmando una mayor concentración de casos reales en el decil de mayor riesgo.
- **Enfoque de explicabilidad y seguridad:** traducir SHAP a palancas de negocio (reactivación, recurrencia, retención VIP o revisión de devoluciones) permite actuar con criterio comercial, mientras que las vistas de solo lectura, los *guardrails* y la trazabilidad de SQL/herramientas protegen la integridad de los datos.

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

## Esquema del sistema completo

```text
[Online Retail II (2009-2011)]
          \vert{}
          v
[Snapshots temporales (365d hist. / 90d churn) + Expanding Window]
          |
          v
[Modelo XGBoost + SHAP (9 variables traducidas a negocio)]
          \vert{}
          +-------------------------------------------+
          v                                           v
[Simulación de campañas y métricas]      [SQL Server (tfm): v_clientes_riesgo,
          |                               v_explicaciones · rol chat_lector]
          \vert{}                                           \vert{}
          |                                           v
          \vert{}                              [Asistente + Guardrails:
          |                               SQL básico / Reintento / Tool-calling]
          |                                           |
          +-----------------------+-------------------+
                                  v
                 [App Streamlit + Altair y Evaluación (60 preg. · 180 ejec.)]
```

## Dificultades encontradas y resolución
- **Riesgo de fuga temporal y lectura de métricas:** usar cortes aleatorios contaminaría el entrenamiento en series de compra; se aplicó *expanding window* y se interpretó el descenso de PR-AUC en septiembre junto al Lift_Top_10pct (1,66) por el cambio de prevalencia previo al Q4.
- **Diferencias de precisión, fallos de ejecución y alucinaciones por modo LLM:** en la evaluación de 60 preguntas (180 ejecuciones), SQL básico mantuvo 0 errores y 91,7 % de exactitud, mientras que los modos con reintento o *tool-calling* mostraron casos de redondeo decimal, fallos de conexión puntuales o atribuciones SHAP imprecisas al encadenar herramientas, lo que llevó a reforzar las vistas de solo lectura, los *guardrails* y la trazabilidad.

## Enfoque conceptual de despliegue en producción
De forma conceptual, el flujo se dividiría por responsabilidad operativa: un **proceso batch** (orquestado de forma programada) generaría los *snapshots* incrementales, ejecutaría el *scoring* y el cálculo SHAP por lotes con **control de versiones** del modelo y publicaría los resultados en **vistas de solo lectura**; una **API o capa de servicio** podría exponer bajo demanda el *scoring* o las explicaciones del asistente con **trazabilidad de consultas** y *guardrails*; y el **dashboard** (interfaz analítica y de consulta) consumiría esas salidas para visualizar riesgo, impacto SHAP y simulaciones.
- **Lotes frente a tiempo real:** en retención de clientes de comercio electrónico con *snapshots* temporales de **365 días** de historial previo y una ventana futura de **90 días** para el *churn* (evaluados con *expanding window*), un **proceso por lotes (*batch*)** programado resulta más eficiente y coherente que el tiempo real para reconstruir las agregaciones de un año por corte, calcular las *features* y generar las puntuaciones SHAP sobre toda la base.
- **Reentrenamiento y *data drift*:** se reentrenaría de forma periódica o ante **degradación de métricas** y **desviaciones de distribución (*data drift* / *concept drift*)**, validando siempre el nuevo modelo en cortes temporales antes de promocionarlo.
- **Actualización y estructura técnica:** las nuevas *features* o versiones se gestionarían con **control de versiones** de código, datos y modelo, apoyándose en una arquitectura con **pipeline** programado, **API** o capa de consulta si se requiere integración externa, **contenedores** para reproducibilidad y el **dashboard** para explotación, junto con **alertas** ante fallos del asistente.
- **Mejoras futuras:** ampliar fuentes de comportamiento y dinámicas estacionales previas al Q4, afinar el manejo de decimales y el encadenamiento de herramientas en los modos del asistente con menor precisión, y validar los supuestos económicos con datos reales de campaña.

## Limitaciones y conclusiones
- **Limitaciones:** los datos históricos de *Online Retail II* (2009–2011) corresponden a un comercio electrónico concreto y acotado en el tiempo; los supuestos financieros de campaña y la evaluación sobre 60 preguntas por modo (180 ejecuciones) son orientativos y requerirían validación adicional y controles de privacidad en datos sensibles en producción.
- **Conclusiones:** el proyecto une predicción de *churn* temporalmente validada, explicabilidad SHAP accionable sobre 9 variables y consulta conversacional segura sobre SQL Server. XGBoost con ajuste temporal mejora la priorización frente a *baselines* y deciles, y en el asistente conversacional **Text-to-SQL básico** destaca en exactitud (91,7 %) y estabilidad (0 errores), mientras que **tool-calling** evidencia mayor margen de mejora en agregaciones y explicaciones SHAP complejas.

## Ejecución en local
1. Clonar el repositorio, crear entorno virtual e instalar dependencias.
2. Configurar conexión a SQL Server y clave de API del LLM.
3. Arrancar streamlit run src/app.py o ejecutar python src/evaluar_asistente.py para reproducir la evaluación.

## Capturas de la aplicación

### Gráficos interactivos por país (riesgo, dispersión y SHAP)
![Gráficos en United Kingdom](docs/capturas/graficos_uk_riesgo_shap.png)
![Gráficos en Spain con Tool-calling](docs/capturas/graficos_spain_tool_calling.png)
![Gráficos en Italy con Text-to-SQL básico](docs/capturas/graficos_italy_sql_basico.png)

### Consultas conversacionales y explicabilidad SHAP
![Explicación SHAP por cliente](docs/capturas/chat_explicacion_cliente.png)
![Pregunta de mayor impacto SHAP en Francia](docs/capturas/pregunta_mayor_impacto_shap_francia.png)
![Comparativa de impacto SHAP entre modos](docs/capturas/chat_comparativa_modos_shap.png)
