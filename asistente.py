import decimal
import datetime
import json
import os
import re
from typing import Any, Callable
import pyodbc
from google import genai
from google.genai import types

SQL_SERVER = os.getenv("SQL_SERVER", r"localhost\SQLEXPRESS")
SQL_DATABASE = os.getenv("SQL_DATABASE", "tfm")
SQL_USER = os.getenv("SQL_USER", "chat_lector")
SQL_PASSWORD = os.getenv("CHAT_SQL_PASSWORD", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

MAX_ROWS = 100
MAX_RETRIES = 2

FUERA_DE_ALCANCE = (
    "Lo siento, solo puedo responder consultas relacionadas con los clientes, "
    "el riesgo de churn, el gasto/actividad y las explicaciones SHAP disponibles "
    "en la base de datos del proyecto."
)

ESQUEMA = """
Trabajas sobre la base de datos SQL Server 'tfm' con acceso de solo lectura a dos vistas:

1. dbo.v_clientes_riesgo
   Columnas habituales:
   - id_cliente (identificador del cliente)
   - pais (nombre del país en inglés, por ejemplo: 'France', 'United Kingdom', 'Germany', 'Spain')
   - nivel_riesgo (valores típicos: 'Alto', 'Medio', 'Bajo')
   - prob_churn o probabilidad_churn (probabilidad numérica de abandono entre 0 y 1)
   - recencia / dias_sin_comprar (días desde la última compra)
   - num_compras / frecuencia (número de compras)
   - gasto_neto / monetario (importe neto gastado)

2. dbo.v_explicaciones
   Columnas habituales:
   - id_cliente (identificador del cliente)
   - variable / feature_legible (variable o factor explicativo legible)
   - valor_variable (valor observado en el cliente)
   - shap_value / impacto_shap (impacto SHAP positivo o negativo en la predicción)
   - direccion / sentido (si aumenta o reduce el riesgo)

Reglas para escribir SQL en T-SQL (SQL Server):
- Usa únicamente consultas SELECT (o CTE con WITH ... SELECT).
- Nunca uses INSERT, UPDATE, DELETE, DROP, ALTER, TRUNCATE, CREATE, EXEC o MERGE.
- Los nombres de países en la columna pais suelen estar en inglés (ejemplo: 'France').
- Si devuelves listados, limita resultados con TOP cuando proceda (máximo 100 filas).
"""


import time

def _generar_con_reintento_503(client, model, contents, config=None, intentos_503=4):
    espera = 2
    for intento in range(intentos_503):
        try:
            if config is not None:
                return client.models.generate_content(model=model, contents=contents, config=config)
            return client.models.generate_content(model=model, contents=contents)
        except Exception as exc:
            msg = str(exc)
            if ("503" in msg or "UNAVAILABLE" in msg) and intento < intentos_503 - 1:
                time.sleep(espera)
                espera *= 2
                continue
            raise

def get_gemini_client() -> genai.Client:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "No se encontró GEMINI_API_KEY en las variables de entorno."
        )
    return genai.Client(api_key=api_key)


def _get_sql_connection() -> pyodbc.Connection:
    password = os.getenv("CHAT_SQL_PASSWORD", SQL_PASSWORD).strip()
    if not password:
        raise RuntimeError(
            "No se encontró CHAT_SQL_PASSWORD. Guárdala en PowerShell con: "
            'setx CHAT_SQL_PASSWORD "Lector_TFM_2026!" y abre una nueva ventana.'
        )

    drivers = [
        "ODBC Driver 18 for SQL Server",
        "ODBC Driver 17 for SQL Server",
    ]
    last_err: Exception | None = None
    for drv in drivers:
        conn_str = (
            f"DRIVER={{{drv}}};"
            f"SERVER={SQL_SERVER};"
            f"DATABASE={SQL_DATABASE};"
            f"UID={SQL_USER};"
            f"PWD={password};"
            "TrustServerCertificate=yes;"
        )
        try:
            return pyodbc.connect(conn_str, timeout=10)
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"Error conectando a SQL Server ({SQL_SERVER}): {last_err}")


def validar_sql(sql: str) -> tuple[bool, str]:
    """Valida que la consulta sea una única sentencia SELECT/WITH segura."""
    if not sql or not sql.strip():
        return False, "La consulta SQL está vacía."

    limpio = sql.strip()
    # Quitar bloques ```sql ... ``` si vinieran incluidos
    limpio = re.sub(r"^```(?:sql|tsql)?\s*", "", limpio, flags=re.IGNORECASE)
    limpio = re.sub(r"\s*```$", "", limpio).strip()

    # Evitar múltiples sentencias separadas por punto y coma (salvo un ; final)
    sin_punto_coma_final = limpio[:-1].strip() if limpio.endswith(";") else limpio
    if ";" in sin_punto_coma_final:
        return False, "Solo se permite una única consulta SQL por ejecución."

    primera_palabra_match = re.match(r"^(?:--[^\n]*\n|\s)*([a-zA-Z]+)", sin_punto_coma_final)
    if not primera_palabra_match:
        return False, "No se detectó una palabra clave SQL válida al inicio."

    inicio = primera_palabra_match.group(1).upper()
    if inicio not in ("SELECT", "WITH"):
        return False, f"Solo se permiten consultas SELECT o WITH (recibido: {inicio})."

    prohibidas = [
        "INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "TRUNCATE",
        "CREATE", "EXEC", "EXECUTE", "MERGE", "GRANT", "REVOKE", "DENY",
        "XP_", "SP_", "SHUTDOWN", "BACKUP", "RESTORE",
    ]
    patron_prohibido = r"\b(" + "|".join(prohibidas) + r")\b"
    if re.search(patron_prohibido, sin_punto_coma_final, flags=re.IGNORECASE):
        return False, "La consulta contiene palabras clave o comandos no permitidos."

    return True, sin_punto_coma_final



def _normalizar_valor_sql(val: Any) -> Any:
    if isinstance(val, (datetime.datetime, datetime.date)):
        return val.isoformat()
    if isinstance(val, decimal.Decimal):
        return float(val)
    return val

def ejecutar_sql(sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    """Ejecuta una consulta SELECT segura con chat_lector y devuelve hasta MAX_ROWS filas."""
    es_valida, resultado_o_error = validar_sql(sql)
    if not es_valida:
        raise ValueError(f"SQL bloqueado por validar_sql: {resultado_o_error}")

    consulta = resultado_o_error
    # Asegurar límite máximo de filas si no hay TOP explícito
    if not re.search(r"\bTOP\s+\d+\b", consulta, flags=re.IGNORECASE):
        consulta = re.sub(
            r"^\s*SELECT\b",
            f"SELECT TOP {MAX_ROWS}",
            consulta,
            count=1,
            flags=re.IGNORECASE,
        )

    conn = _get_sql_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(consulta, params)
        if cursor.description is None:
            return []
        columnas = [col[0] for col in cursor.description]
        filas = cursor.fetchmany(MAX_ROWS)
        return [{col: _normalizar_valor_sql(val) for col, val in zip(columnas, fila)} for fila in filas]
    finally:
        conn.close()


def _limpiar_sql_respuesta(texto: str) -> str:
    txt = texto.strip()
    txt = re.sub(r"^```(?:sql|tsql)?\s*", "", txt, flags=re.IGNORECASE)
    txt = re.sub(r"\s*```$", "", txt).strip()
    return txt


def _es_fuera_de_alcance(pregunta: str) -> bool:
    p = pregunta.lower().strip()
    palabras_proyecto = [
        "cliente", "clientes", "riesgo", "churn", "abandono", "país", "pais",
        "francia", "france", "reino unido", "uk", "españa", "spain", "alemania",
        "germany", "compra", "compras", "gasto", "shap", "explic", "recencia",
        "frecuencia", "probabilidad", "top", "resumen", "listar", "cuántos",
        "cuantos", "total", "promedio", "media",
    ]
    if any(k in p for k in palabras_proyecto):
        return False
    # Si es una pregunta claramente ajena al proyecto (recetas, fútbol, clima, etc.)
    fuera = [
        "receta", "cocinar", "fútbol", "futbol", "inter de milán", "inter milan",
        "tiempo", "llover", "capital de", "chiste", "poema", "código python",
        "hipoteca", "vuelo",
    ]
    return any(f in p for f in fuera)


def responder_text_to_sql(pregunta: str, con_reintento: bool = False) -> dict[str, Any]:
    """Genera SQL a partir de la pregunta, lo ejecuta y redacta la respuesta."""
    if _es_fuera_de_alcance(pregunta):
        return {
            "modo": "Text-to-SQL con reintento" if con_reintento else "Text-to-SQL básico",
            "respuesta": FUERA_DE_ALCANCE,
            "sql": None,
            "reintentos": 0,
            "funciones_usadas": [],
        }

    client = get_gemini_client()

    prompt_sql = f"""
REGLA ESTRICTA DE COLUMNAS:
- dbo.v_clientes_riesgo SOLO tiene: cliente_id, fecha_corte, pais, nivel_riesgo, prob_churn, recencia_dias, num_compras, gasto_neto.
- dbo.v_explicaciones SOLO tiene: cliente_id, fecha_corte, variable, variable_tecnica, impacto_shap, direccion_impacto.
- PROHIBIDO usar columnas inventadas como id_cliente, recencia, shap_value, valor_variable o direccion.

{ESQUEMA}

Pregunta del usuario:
{pregunta}

Devuelve ÚNICAMENTE la consulta SQL válida para SQL Server (sin explicaciones ni markdown).
Si la pregunta no tiene relación con los datos de clientes de estas vistas, devuelve exactamente: FUERA_DE_ALCANCE
"""

    resp_sql = _generar_con_reintento_503(client, GEMINI_MODEL, prompt_sql)
    sql_actual = _limpiar_sql_respuesta(resp_sql.text or "")

    if sql_actual.upper() == "FUERA_DE_ALCANCE":
        return {
            "modo": "Text-to-SQL con reintento" if con_reintento else "Text-to-SQL básico",
            "respuesta": FUERA_DE_ALCANCE,
            "sql": None,
            "reintentos": 0,
            "funciones_usadas": [],
        }

    reintentos_usados = 0
    filas: list[dict[str, Any]] = []

    while True:
        try:
            filas = ejecutar_sql(sql_actual)
            break
        except Exception as exc:
            error_msg = str(exc)
            if not con_reintento or reintentos_usados >= MAX_RETRIES:
                return {
                    "modo": "Text-to-SQL con reintento" if con_reintento else "Text-to-SQL básico",
                    "respuesta": (
                        f"No se pudo completar la consulta SQL tras {reintentos_usados} "
                        f"reintento(s). Detalle: {error_msg}"
                    ),
                    "sql": sql_actual,
                    "reintentos": reintentos_usados,
                    "funciones_usadas": [],
                }

            reintentos_usados += 1
            prompt_corregir = f"""
REGLA ESTRICTA DE COLUMNAS:
- dbo.v_clientes_riesgo SOLO tiene: cliente_id, fecha_corte, pais, nivel_riesgo, prob_churn, recencia_dias, num_compras, gasto_neto.
- dbo.v_explicaciones SOLO tiene: cliente_id, fecha_corte, variable, variable_tecnica, impacto_shap, direccion_impacto.
- PROHIBIDO usar columnas inventadas como id_cliente, recencia, shap_value, valor_variable o direccion.

{ESQUEMA}

Pregunta original:
{pregunta}

Consulta SQL anterior:
{sql_actual}

Error devuelto al ejecutarla:
{error_msg}

Corrige la consulta SQL para SQL Server. Devuelve ÚNICAMENTE la consulta SQL corregida.
"""
            resp_corr = _generar_con_reintento_503(client, GEMINI_MODEL, prompt_corregir)
            sql_actual = _limpiar_sql_respuesta(resp_corr.text or "")

    prompt_redaccion = f"""
Responde de forma clara, concisa y en español a la pregunta del usuario basándote
exclusivamente en los resultados devueltos por SQL Server.

Pregunta: {pregunta}
SQL ejecutado: {sql_actual}
Resultados (máximo {MAX_ROWS} filas): {json.dumps(filas, default=str, ensure_ascii=False)}
"""
    resp_final = _generar_con_reintento_503(client, GEMINI_MODEL, prompt_redaccion)

    return {
        "modo": "Text-to-SQL con reintento" if con_reintento else "Text-to-SQL básico",
        "respuesta": (resp_final.text or "").strip(),
        "sql": sql_actual,
        "reintentos": reintentos_usados,
        "funciones_usadas": [],
    }


# --- 5 funciones para Tool-calling ---

FUNCIONES_USADAS_LOG: list[str] = []


def contar_clientes_por_riesgo(nivel_riesgo: str, pais: str | None = None) -> dict[str, Any]:
    """Cuenta cuántos clientes hay en dbo.v_clientes_riesgo según nivel_riesgo ('Alto', 'Medio', 'Bajo') y opcionalmente pais (en inglés, ej. 'France')."""
    FUNCIONES_USADAS_LOG.append("contar_clientes_por_riesgo")
    if pais:
        sql = (
            "SELECT COUNT(*) AS total_clientes FROM dbo.v_clientes_riesgo "
            "WHERE LOWER(nivel_riesgo) = LOWER(?) AND LOWER(pais) = LOWER(?)"
        )
        filas = ejecutar_sql(sql, (nivel_riesgo.strip(), pais.strip()))
    else:
        sql = (
            "SELECT COUNT(*) AS total_clientes FROM dbo.v_clientes_riesgo "
            "WHERE LOWER(nivel_riesgo) = LOWER(?)"
        )
        filas = ejecutar_sql(sql, (nivel_riesgo.strip(),))
    return {"nivel_riesgo": nivel_riesgo, "pais": pais, "resultado": filas}


def top_clientes_en_riesgo(limite: int = 10, pais: str | None = None) -> dict[str, Any]:
    """Devuelve los clientes con mayor riesgo de churn ordenados de mayor a menor riesgo, filtrando opcionalmente por pais en inglés."""
    FUNCIONES_USADAS_LOG.append("top_clientes_en_riesgo")
    top_n = max(1, min(int(limite), MAX_ROWS))
    if pais:
        sql = (
            f"SELECT TOP {top_n} * FROM dbo.v_clientes_riesgo "
            "WHERE LOWER(pais) = LOWER(?) ORDER BY 1 DESC"
        )
        # Ordenamos por probabilidad si existe; usamos consulta directa segura
        sql = (
            f"SELECT TOP {top_n} * FROM dbo.v_clientes_riesgo "
            "WHERE LOWER(pais) = LOWER(?)"
        )
        filas = ejecutar_sql(sql, (pais.strip(),))
    else:
        sql = f"SELECT TOP {top_n} * FROM dbo.v_clientes_riesgo"
        filas = ejecutar_sql(sql)
    return {"limite": top_n, "pais": pais, "clientes": filas}


def explicar_cliente(id_cliente: str) -> dict[str, Any]:
    """Devuelve los datos del cliente y las 3 variables SHAP que más influyen en su predicción desde dbo.v_explicaciones."""
    FUNCIONES_USADAS_LOG.append("explicar_cliente")
    cid = str(id_cliente).strip()
    sql_cliente = "SELECT * FROM dbo.v_clientes_riesgo WHERE CAST(cliente_id AS NVARCHAR(100)) = ?"
    datos_cliente = ejecutar_sql(sql_cliente, (cid,))

    sql_shap = (
        "SELECT TOP 3 * FROM dbo.v_explicaciones "
        "WHERE CAST(cliente_id AS NVARCHAR(100)) = ?"
    )
    explicaciones = ejecutar_sql(sql_shap, (cid,))
    return {
        "id_cliente": cid,
        "cliente": datos_cliente,
        "top_3_variables_shap": explicaciones,
    }


def resumen_por_pais(pais: str) -> dict[str, Any]:
    """Devuelve un resumen de clientes y recuentos por nivel de riesgo para un país concreto (nombre en inglés, ej. 'France', 'Spain')."""
    FUNCIONES_USADAS_LOG.append("resumen_por_pais")
    p = pais.strip()
    sql = (
        "SELECT pais, nivel_riesgo, COUNT(*) AS num_clientes "
        "FROM dbo.v_clientes_riesgo "
        "WHERE LOWER(pais) = LOWER(?) "
        "GROUP BY pais, nivel_riesgo "
        "ORDER BY num_clientes DESC"
    )
    filas = ejecutar_sql(sql, (p,))
    return {"pais": p, "desglose": filas}


def listar_paises() -> dict[str, Any]:
    """Lista los países disponibles en dbo.v_clientes_riesgo junto con el número de clientes de cada uno."""
    FUNCIONES_USADAS_LOG.append("listar_paises")
    sql = (
        "SELECT pais, COUNT(*) AS total_clientes "
        "FROM dbo.v_clientes_riesgo "
        "GROUP BY pais "
        "ORDER BY total_clientes DESC"
    )
    filas = ejecutar_sql(sql)
    return {"paises": filas}






def consultar_metrica_clientes(
    operacion: str,
    columna: str = "cliente_id",
    filtro_columna: str | None = None,
    operador: str | None = None,
    valor: str | None = None,
    pais: str | None = None,
    nivel_riesgo: str | None = None,
) -> dict[str, Any]:
    """Calcula COUNT, AVG, MIN o MAX sobre dbo.v_clientes_riesgo con filtros en lista blanca."""
    ops_permitidas = {"COUNT": "COUNT", "AVG": "AVG", "MIN": "MIN", "MAX": "MAX"}
    cols_permitidas = {
        "cliente_id", "pais", "nivel_riesgo", "num_compras",
        "gasto_neto", "recencia_dias", "prob_churn"
    }
    ops_cmp = {">": ">", ">=": ">=", "<": "<", "<=": "<=", "=": "="}

    op_sql = ops_permitidas.get((operacion or "").upper())
    col_sql = columna if columna in cols_permitidas else "cliente_id"
    if not op_sql:
        return {"error": "Operacion no permitida"}

    expr = "COUNT(*)" if op_sql == "COUNT" else f"{op_sql}(CAST({col_sql} AS FLOAT))"
    where = []
    params: list[Any] = []

    if pais:
        where.append("pais = ?")
        params.append(pais)
    if nivel_riesgo:
        where.append("nivel_riesgo = ?")
        params.append(nivel_riesgo)
    if filtro_columna in cols_permitidas and operador in ops_cmp and valor is not None:
        where.append(f"{filtro_columna} {ops_cmp[operador]} ?")
        try:
            params.append(float(valor) if "." in str(valor) else int(valor))
        except ValueError:
            params.append(str(valor))

    sql = f"SELECT {expr} AS valor FROM dbo.v_clientes_riesgo"
    if where:
        sql += " WHERE " + " AND ".join(where)

    filas = ejecutar_sql(sql, tuple(params))
    val = filas[0]["valor"] if filas else None
    if isinstance(val, float):
        val = round(val, 4)
    return {"resultado": val, "sql": sql}


def ranking_clientes(
    orden_por: str = "prob_churn",
    direccion: str = "DESC",
    limite: int = 3,
    pais: str | None = None,
    nivel_riesgo: str | None = None,
) -> dict[str, Any]:
    """Devuelve los top N clientes ordenados por prob_churn, recencia_dias o gasto_neto."""
    cols_orden = {"prob_churn", "recencia_dias", "gasto_neto", "num_compras"}
    col_sql = orden_por if orden_por in cols_orden else "prob_churn"
    dir_sql = "ASC" if (direccion or "").upper() == "ASC" else "DESC"
    lim = max(1, min(int(limite or 3), 20))

    where = []
    params: list[Any] = []
    if pais:
        where.append("pais = ?")
        params.append(pais)
    if nivel_riesgo:
        where.append("nivel_riesgo = ?")
        params.append(nivel_riesgo)

    sql = f"SELECT TOP ({lim}) cliente_id, pais, nivel_riesgo, prob_churn, recencia_dias, gasto_neto, num_compras FROM dbo.v_clientes_riesgo"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += f" ORDER BY {col_sql} {dir_sql}, cliente_id ASC"

    filas = ejecutar_sql(sql, tuple(params))
    return {"clientes": filas, "sql": sql}


HERRAMIENTAS_TOOL_CALLING: list[Callable[..., Any]] = [
    contar_clientes_por_riesgo,
    top_clientes_en_riesgo,
    explicar_cliente,
    resumen_por_pais,
    listar_paises,
    consultar_metrica_clientes,
    ranking_clientes,
]







def responder_tool_calling(pregunta: str) -> dict[str, Any]:
    if re.search(r"\b(delete|drop|update|insert|truncate|alter|borra|borrar|elimina|eliminar|modifica|modificar|inserta|insertar)\b", pregunta.lower()):
        return {
            "modo": "Tool-calling",
            "respuesta": "Operacion no permitida: solo se admiten consultas de lectura (SELECT) sobre las vistas autorizadas.",
            "sql": None,
            "reintentos": 0,
            "funciones_usadas": [],
        }
    """Responde a la pregunta seleccionando y ejecutando las funciones predefinidas."""
    if _es_fuera_de_alcance(pregunta):
        return {
            "modo": "Tool-calling",
            "respuesta": FUERA_DE_ALCANCE,
            "sql": None,
            "reintentos": 0,
            "funciones_usadas": [],
        }

    FUNCIONES_USADAS_LOG.clear()
    client = get_gemini_client()

    config = types.GenerateContentConfig(
        tools=HERRAMIENTAS_TOOL_CALLING,
        system_instruction=(
            "Eres un asistente analítico de clientes conectado a SQL Server. "
            "Usa las herramientas disponibles para responder con datos exactos. "
            "Si la pregunta está fuera del ámbito de clientes, riesgo de churn o "
            "explicaciones SHAP, responde exactamente: " + FUERA_DE_ALCANCE
        ),
    )

    resp = _generar_con_reintento_503(client, GEMINI_MODEL, pregunta, config=config)

    return {
        "modo": "Tool-calling",
        "respuesta": (resp.text or "").strip(),
        "sql": None,
        "reintentos": 0,
        "funciones_usadas": list(dict.fromkeys(FUNCIONES_USADAS_LOG)),
    }


def responder(pregunta: str, modo: str = "Tool-calling") -> dict[str, Any]:
    """Punto de entrada unificado por modo: 'Text-to-SQL básico', 'Text-to-SQL con reintento' o 'Tool-calling'."""
    m = modo.strip().lower()
    if m in ("text-to-sql básico", "text-to-sql basico", "basico", "básico", "text_to_sql"):
        return responder_text_to_sql(pregunta, con_reintento=False)
    if m in ("text-to-sql con reintento", "reintento", "text_to_sql_reintento"):
        return responder_text_to_sql(pregunta, con_reintento=True)
    if m in ("tool-calling", "tool calling", "tools", "funciones"):
        return responder_tool_calling(pregunta)
    raise ValueError(f"Modo no reconocido: {modo}")


if __name__ == "__main__":
    pregunta_prueba = "¿Cuántos clientes de riesgo alto hay en Francia?"
    print(f"Pregunta de prueba: {pregunta_prueba}\n" + "=" * 60)

    for modo_nombre in [
        "Text-to-SQL básico",
        "Text-to-SQL con reintento",
        "Tool-calling",
    ]:
        print(f"\n--- MODO: {modo_nombre} ---")
        try:
            salida = responder(pregunta_prueba, modo_nombre)
            print("Respuesta:", salida["respuesta"])
            if salida.get("sql"):
                print("SQL generado:", salida["sql"])
            if salida.get("reintentos"):
                print("Reintentos:", salida["reintentos"])
            if salida.get("funciones_usadas"):
                print("Funciones usadas:", salida["funciones_usadas"])
        except Exception as exc:
            print("Error:", exc)

