USE tfm;
GO

CREATE OR ALTER VIEW dbo.v_clientes_riesgo AS
SELECT
    p.cliente_id,
    p.fecha_corte,
    COALESCE(c.pais, 'Desconocido') AS pais,
    p.nivel_riesgo,
    CAST(ROUND(p.prob_churn, 4) AS DECIMAL(6,4)) AS prob_churn,
    p.recencia_dias,
    p.num_compras,
    CAST(ROUND(p.gasto_neto, 2) AS DECIMAL(12,2)) AS gasto_neto
FROM ml.predicciones p
LEFT JOIN dbo.clientes c
    ON p.cliente_id = c.cliente_id;
GO

CREATE OR ALTER VIEW dbo.v_explicaciones AS
SELECT
    s.cliente_id,
    s.fecha_corte,
    s.variable AS variable_tecnica,
    CASE s.variable
        WHEN 'meses_activos' THEN 'Meses activos'
        WHEN 'recencia_dias' THEN 'Días desde última compra'
        WHEN 'num_compras' THEN 'Número de compras'
        WHEN 'gasto_neto' THEN 'Gasto neto'
        WHEN 'antiguedad_dias' THEN 'Antigüedad en días'
        WHEN 'productos_distintos' THEN 'Productos distintos'
        WHEN 'ticket_medio' THEN 'Ticket medio'
        WHEN 'ratio_devoluciones' THEN 'Ratio de devoluciones'
        WHEN 'pais' THEN 'País'
        ELSE s.variable
    END AS variable,
    CAST(ROUND(s.shap_valor, 4) AS DECIMAL(10,4)) AS impacto_shap,
    CASE
        WHEN s.shap_valor > 0 THEN 'Sube el riesgo'
        WHEN s.shap_valor < 0 THEN 'Baja el riesgo'
        ELSE 'Sin impacto'
    END AS direccion_impacto
FROM ml.shap_clientes s;
GO

IF NOT EXISTS (SELECT 1 FROM sys.server_principals WHERE name = 'chat_lector')
BEGIN
    CREATE LOGIN chat_lector
    WITH PASSWORD = N'Lector_TFM_2026!',
         DEFAULT_DATABASE = tfm,
         CHECK_EXPIRATION = OFF,
         CHECK_POLICY = OFF;
END
GO

USE tfm;
GO

IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = 'chat_lector')
BEGIN
    CREATE USER chat_lector FOR LOGIN chat_lector;
END
GO

-- Revocar cualquier permiso previo sobre tablas o esquemas sensibles y dar solo SELECT en las dos vistas
DENY SELECT, INSERT, UPDATE, DELETE ON SCHEMA::dbo TO chat_lector;
DENY SELECT, INSERT, UPDATE, DELETE ON SCHEMA::ml TO chat_lector;
DENY SELECT, INSERT, UPDATE, DELETE ON SCHEMA::raw TO chat_lector;

GRANT SELECT ON OBJECT::dbo.v_clientes_riesgo TO chat_lector;
GRANT SELECT ON OBJECT::dbo.v_explicaciones TO chat_lector;
GO
