/* =====================================================================
   BLOQUE A: Crea la base de datos tfm y los esquemas raw y ml
   ===================================================================== */
IF DB_ID(N'tfm') IS NULL
BEGIN
    CREATE DATABASE tfm;
END
GO

USE tfm;
GO

IF SCHEMA_ID(N'raw') IS NULL
    EXEC('CREATE SCHEMA raw;');
GO

IF SCHEMA_ID(N'ml') IS NULL
    EXEC('CREATE SCHEMA ml;');
GO


/* =====================================================================
   BLOQUE B: Crea la tabla en bruto con todas las columnas como texto
   ===================================================================== */
USE tfm;
GO

IF OBJECT_ID(N'raw.online_retail_raw', N'U') IS NOT NULL
    DROP TABLE raw.online_retail_raw;
GO

CREATE TABLE raw.online_retail_raw (
    Invoice       NVARCHAR(MAX) NULL,
    StockCode     NVARCHAR(MAX) NULL,
    Description   NVARCHAR(MAX) NULL,
    Quantity      NVARCHAR(MAX) NULL,
    InvoiceDate   NVARCHAR(MAX) NULL,
    Price         NVARCHAR(MAX) NULL,
    Customer_ID   NVARCHAR(MAX) NULL,
    Country       NVARCHAR(MAX) NULL
);
GO


/* =====================================================================
   BLOQUE C: Carga el CSV con BULK INSERT
   (Si da error de code page, cambia '65001' por 'ACP' y repite)
   ===================================================================== */
USE tfm;
GO

TRUNCATE TABLE raw.online_retail_raw;
GO

BULK INSERT raw.online_retail_raw
FROM 'C:\TFM\data\online_retail_II.csv'
WITH (
    FIRSTROW = 2,
    FIELDTERMINATOR = ',',
    ROWTERMINATOR = '0x0a',
    CODEPAGE = '65001',
    TABLOCK
);
GO


/* =====================================================================
   BLOQUE D: Crea dbo.ventas aplicando reglas de limpieza y tipos
   Reglas:
     1) Solo filas con cliente identificado
     2) Quitar códigos de portes, comisiones y ajustes
     3) Precio mayor que 0
     4) Sin filas duplicadas exactas
     5) Facturas que empiezan por "C" -> es_devolucion = 1 (sin borrar)
   ===================================================================== */
USE tfm;
GO

IF OBJECT_ID(N'dbo.ventas', N'U') IS NOT NULL
    DROP TABLE dbo.ventas;
GO

WITH LimpioTipado AS (
    SELECT
        LTRIM(RTRIM(REPLACE(Invoice, '"', '')))                              AS factura,
        UPPER(LTRIM(RTRIM(REPLACE(StockCode, '"', ''))))                    AS codigo_producto,
        LTRIM(RTRIM(REPLACE(Description, '"', '')))                          AS descripcion,
        TRY_CAST(LTRIM(RTRIM(REPLACE(Quantity, '"', ''))) AS INT)           AS cantidad,
        TRY_CAST(LTRIM(RTRIM(REPLACE(InvoiceDate, '"', ''))) AS DATETIME2)  AS fecha_factura,
        TRY_CAST(LTRIM(RTRIM(REPLACE(Price, '"', ''))) AS DECIMAL(18, 4))  AS precio_unitario,
        LTRIM(RTRIM(REPLACE(Customer_ID, '"', '')))                          AS cliente_id,
        LTRIM(RTRIM(REPLACE(Country, '"', '')))                              AS pais
    FROM raw.online_retail_raw
),
Filtrado AS (
    SELECT
        factura,
        codigo_producto,
        descripcion,
        cantidad,
        fecha_factura,
        precio_unitario,
        cliente_id,
        pais,
        CASE WHEN UPPER(factura) LIKE 'C%' THEN 1 ELSE 0 END AS es_devolucion
    FROM LimpioTipado
    WHERE cliente_id IS NOT NULL
      AND cliente_id <> ''
      AND cantidad IS NOT NULL
      AND fecha_factura IS NOT NULL
      AND precio_unitario IS NOT NULL
      AND precio_unitario > 0
      AND codigo_producto NOT IN ('POST', 'D', 'M', 'BANK CHARGES', 'B', 'PADS', 'DOT', 'CRUK', 'TEST001', 'TEST002')
      AND UPPER(descripcion) NOT LIKE '%POSTAGE%'
      AND UPPER(descripcion) NOT LIKE '%COMMISSION%'
      AND UPPER(descripcion) NOT LIKE '%ADJUST%'
      AND UPPER(descripcion) NOT LIKE '%MANUAL%'
      AND UPPER(descripcion) NOT LIKE '%CARRIAGE%'
      AND UPPER(descripcion) NOT LIKE '%BANK CHARGES%'
)
SELECT DISTINCT
    factura,
    codigo_producto,
    descripcion,
    cantidad,
    fecha_factura,
    precio_unitario,
    CAST(cantidad AS DECIMAL(18, 4)) * precio_unitario AS importe_linea,
    es_devolucion,
    cliente_id,
    pais
INTO dbo.ventas
FROM Filtrado;
GO


/* =====================================================================
   BLOQUE E: Crea dbo.clientes (país, primera y última compra, métricas)
   ===================================================================== */
USE tfm;
GO

IF OBJECT_ID(N'dbo.clientes', N'U') IS NOT NULL
    DROP TABLE dbo.clientes;
GO

WITH PorCliente AS (
    SELECT
        cliente_id,
        MIN(fecha_factura)                                           AS primera_compra,
        MAX(fecha_factura)                                           AS ultima_compra,
        COUNT(DISTINCT factura)                                      AS num_facturas,
        COUNT(*)                                                     AS num_lineas,
        SUM(importe_linea)                                           AS gasto_total,
        SUM(CASE WHEN es_devolucion = 1 THEN 1 ELSE 0 END)           AS num_lineas_devolucion
    FROM dbo.ventas
    GROUP BY cliente_id
),
PaisCliente AS (
    SELECT
        cliente_id,
        pais,
        ROW_NUMBER() OVER (
            PARTITION BY cliente_id
            ORDER BY COUNT(*) DESC, MAX(fecha_factura) DESC, pais ASC
        ) AS rn
    FROM dbo.ventas
    GROUP BY cliente_id, pais
)
SELECT
    c.cliente_id,
    p.pais,
    c.primera_compra,
    c.ultima_compra,
    c.num_facturas,
    c.num_lineas,
    c.num_lineas_devolucion,
    c.gasto_total
INTO dbo.clientes
FROM PorCliente c
INNER JOIN PaisCliente p
    ON c.cliente_id = p.cliente_id
   AND p.rn = 1;
GO


/* =====================================================================
   BLOQUE F: Comprobaciones para la memoria
   ===================================================================== */
USE tfm;
GO

SELECT COUNT(*) AS filas_cargadas FROM raw.online_retail_raw;

SELECT
    MIN(fecha_factura)          AS desde,
    MAX(fecha_factura)          AS hasta,
    COUNT(*)                    AS filas_ventas,
    COUNT(DISTINCT factura)     AS facturas_unicas,
    COUNT(DISTINCT cliente_id)  AS clientes_en_ventas
FROM dbo.ventas;

SELECT
    COUNT(*)                    AS total_clientes,
    SUM(gasto_total)            AS gasto_neto_total
FROM dbo.clientes;

SELECT TOP 10
    pais,
    COUNT(*)                    AS clientes
FROM dbo.clientes
GROUP BY pais
ORDER BY clientes DESC;
GO

USE tfm;
SELECT COUNT(*) AS filas_raw FROM raw.online_retail_raw;
SELECT MIN(fecha_factura) AS desde, MAX(fecha_factura) AS hasta, COUNT(*) AS filas_ventas, COUNT(DISTINCT factura) AS facturas_unicas FROM dbo.ventas;
SELECT COUNT(*) AS total_clientes, SUM(gasto_total) AS gasto_neto_total FROM dbo.clientes;
SELECT TOP 10 pais, COUNT(*) AS clientes FROM dbo.clientes GROUP BY pais ORDER BY clientes DESC;