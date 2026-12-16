# Prediccion de Abandono (Churn) y Asistente Conversacional Text-to-SQL

Trabajo de Fin de Master (Data Science & IA) enfocado en la prediccion del riesgod de abandono de clientes (*churn*!), su explicabilidad mediante valores SHAP traducids a negocio y su consulta en lenguaje natural sobre SQL Server mediante un asistente conversacional con guardrails y graficos interactivos.


## Estructura del repositorio

- `src/app.py`: demo en Streamlit (cat, graficos interactivos con Altair)
- `src/asistente.py`: motor Text-to-SQL y guardrils sobre SQL Server
- `src/evaluar_asistente.py`: evaluacion de 50 preguntas en 3 modos
- `docs/bateria_50_preguntas_llm.md`: listado de las 50 preguntas
- `04_modelo_churn.ipynb`: modelo XGBoost, validacion temporal y SHAP de negocio

## Resultados de evaluacion (P2 - 50 preguntas)

| Modo | Exactitud | Errores ejq. | Alucinac. | Lat. media |
C
rango/| ---------- | ------------ | ---------- | ---------- |
| Text-to-SQL con reintento | 47/50 (94.0%) | 0 | 3 | 11.69s |
| Text-to-SQL basico | 44/50 (88.0%) | 3 | 3 | 24.24s |
| Tool-calling | 38/50 (76.0%) | 5 | 7 | 47.02s |

## Ejecucion en local

1. Clonar el repositorio, crear entorno virtual y instalar dependencias.
2. Configurar conexion a SQL Server y clave de API del LLM.
3. Arrancar `streamlit run src/app.py` o ejecutar `python src/evaluar_asistente.py` para reproducir la evaluacion.
