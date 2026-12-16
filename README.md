# Predicción de Abandono (Churn) y Asistente Conversacional Text-to-SQL

Trabajo de Fin de Máster (Data Science & IA) enfocado en la predicción del riesgo de abandono de clientes (*churn*), su explicabilidad mediante valores SHAP traducidos a negocio y su consulta en lenguaje natural sobre SQL Server mediante un asistente conversacional con guardrails y gráficos interactivos.

## Estructura del repositorio

- `src/app.py`: demo en Streamlit (chat, selector de modo, preguntas rápidas y gráficos interactivos con Altair)
- `src/asistente.py`: motor Text-to-SQL (básico, con reintento y tool-calling) y guardrails sobre SQL Server
- `src/evaluar_asistente.py`: evaluación de 50 preguntas en 3 modos
- `docs/bateria_50_preguntas_llm.md`: listado de las 50 preguntas de evaluación
- `04_modelo_churn.ipynb`: modelo XGBoost, validación temporal, optimización de hiperparámetros y SHAP de negocio

## Resultados de evaluación (P2 - 50 preguntas)

| Modo | Exactitud | Errores ejq. | Alucinac. | Lat. media |
| :--- | :---: | :---: | :---: | :---: |
| Text-to-SQL con reintento | 47/50 (94.0%) | 0 | 3 | 11.69s |
| Text-to-SQL básico | 44/50 (88.0%) | 3 | 3 | 24.24s |
| Tool-calling | 38/50 (76.0%) | 5 | 7 | 47.02s |

## Ejecución en local

1. Clonar el repositorio, crear entorno virtual e instalar dependencias.
2. Configurar conexión a SQL Server y clave de API del LLM.
3. Arrancar `streamlit run src/app.py` o ejecutar `python src/evaluar_asistente.py` para reproducir la evaluación.
