USE tfm;
GO

CREATE OR ALTER FUNCTION dbo.fn_dataset_churn
(
    @fecha_corte DATETIME2
)
RETURNS TABLE
AS
RETURN
(
    WITH obs_base AS (
        SELECT
            cliente_id,
            pais,
            factura,
            codigo_producto,
            fecha_factura,
            importe_linea,
            es_devolucion,
            YEAR(fecha_factura) * 100 + MONTH(fecha_factura) AS anio_mes
        FROM dbo.ventas
        WHERE fecha_factura >= DATEADD(day, -365, @fecha_corte)
          AND fecha_factura <  @fecha_corte
    ),
    pais_obs AS (
        SELECT
            cliente_id,
            pais,
            ROW_NUMBER() OVER (
                PARTITION BY cliente_id
                ORDER BY COUNT(*) DESC, MAX(fecha_factura) DESC, pais ASC
            ) AS rn
        FROM obs_base
        GROUP BY cliente_id, pais
    ),
    agg_obs AS (
        SELECT
            o.cliente_id,
            p.pais,
            DATEDIFF(day, MAX(o.fecha_factura), @fecha_corte) AS recencia_dias,
            COUNT(DISTINCT CASE WHEN o.es_devolucion = 0 THEN o.factura END) AS num_compras,
            CAST(SUM(o.importe_linea) AS DECIMAL(18, 4)) AS gasto_neto,
            CAST(
                SUM(o.importe_linea) / NULLIF(COUNT(DISTINCT CASE WHEN o.es_devolucion = 0 THEN o.factura END), 0)
                AS DECIMAL(18, 4)
            ) AS ticket_medio,
            COUNT(DISTINCT CASE WHEN o.es_devolucion = 0 THEN o.codigo_producto END) AS productos_distintos,
            COUNT(DISTINCT CASE WHEN o.es_devolucion = 0 THEN o.anio_mes END) AS meses_activos,
            CAST(
                CAST(SUM(o.es_devolucion) AS FLOAT) / NULLIF(COUNT(*), 0)
                AS DECIMAL(10, 6)
            ) AS ratio_devoluciones
        FROM obs_base o
        INNER JOIN pais_obs p
            ON o.cliente_id = p.cliente_id
           AND p.rn = 1
        GROUP BY o.cliente_id, p.pais
        HAVING COUNT(DISTINCT CASE WHEN o.es_devolucion = 0 THEN o.factura END) >= 1
    ),
    primera_hist AS (
        SELECT
            cliente_id,
            MIN(fecha_factura) AS primera_compra_hist
        FROM dbo.ventas
        WHERE fecha_factura < @fecha_corte
        GROUP BY cliente_id
    ),
    futuro_activos AS (
        SELECT DISTINCT
            cliente_id
        FROM dbo.ventas
        WHERE fecha_factura >= @fecha_corte
          AND fecha_factura <  DATEADD(day, 90, @fecha_corte)
          AND es_devolucion = 0
    )
    SELECT
        a.cliente_id,
        a.recencia_dias,
        a.num_compras,
        a.gasto_neto,
        a.ticket_medio,
        a.productos_distintos,
        a.meses_activos,
        a.ratio_devoluciones,
        DATEDIFF(day, h.primera_compra_hist, @fecha_corte) AS antiguedad_dias,
        a.pais,
        CASE WHEN f.cliente_id IS NULL THEN 1 ELSE 0 END AS churn
    FROM agg_obs a
    INNER JOIN primera_hist h
        ON a.cliente_id = h.cliente_id
    LEFT JOIN futuro_activos f
        ON a.cliente_id = f.cliente_id
);
GO

-- Comprobacion 1: distribucion de churn por fecha de corte
WITH cortes AS (
    SELECT CAST('2011-03-01T00:00:00' AS DATETIME2) AS fecha_corte
    UNION ALL
    SELECT CAST('2011-06-01T00:00:00' AS DATETIME2)
    UNION ALL
    SELECT CAST('2011-09-09T00:00:00' AS DATETIME2)
)
SELECT
    CONVERT(varchar(10), c.fecha_corte, 23) AS fecha_corte,
    SUM(CASE WHEN d.churn = 0 THEN 1 ELSE 0 END) AS activos_no_churn_0,
    SUM(CASE WHEN d.churn = 1 THEN 1 ELSE 0 END) AS churn_1,
    COUNT(*) AS total_clientes,
    CAST(100.0 * SUM(CASE WHEN d.churn = 1 THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0) AS DECIMAL(6, 2)) AS pct_churn
FROM cortes c
CROSS APPLY dbo.fn_dataset_churn(c.fecha_corte) d
GROUP BY c.fecha_corte
ORDER BY c.fecha_corte;

-- Comprobacion 2: justificacion de la ventana de 90 dias entre compras consecutivas
WITH compras_cliente AS (
    SELECT
        cliente_id,
        factura,
        MIN(fecha_factura) AS fecha_pedido
    FROM dbo.ventas
    WHERE es_devolucion = 0
    GROUP BY cliente_id, factura
),
intervalos AS (
    SELECT
        cliente_id,
        DATEDIFF(
            day,
            LAG(fecha_pedido) OVER (PARTITION BY cliente_id ORDER BY fecha_pedido, factura),
            fecha_pedido
        ) AS dias_entre_compras
    FROM compras_cliente
),
recompras AS (
    SELECT dias_entre_compras
    FROM intervalos
    WHERE dias_entre_compras IS NOT NULL
      AND dias_entre_compras >= 0
)
SELECT
    COUNT(*) AS total_recompras,
    CAST(AVG(CAST(dias_entre_compras AS FLOAT)) AS DECIMAL(8, 2)) AS media_dias_entre_compras,
    SUM(CASE WHEN dias_entre_compras < 90 THEN 1 ELSE 0 END) AS recompras_menos_90d,
    CAST(100.0 * SUM(CASE WHEN dias_entre_compras < 90 THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0) AS DECIMAL(6, 2)) AS pct_menos_90d
FROM recompras;
