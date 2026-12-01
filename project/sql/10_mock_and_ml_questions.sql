/* Step 7: Questions on the mock-up history and the machine learning forecast.
   Run after 08_mock_data.sql and 09_ml_forecast_tables.sql. */
USE ManufacturingDowntime;
GO

/* M1. Does the mock-up history look like the real data?
       (average downtime per batch, downtime share and efficiency) */
SELECT 'Real' AS Source,
       COUNT(*)                                        AS Batches,
       COUNT(DISTINCT DateKey)                         AS Days,
       CAST(AVG(1.0 * Total_Downtime_Min) AS DECIMAL(6,1)) AS Avg_Downtime_Per_Batch,
       CAST(100.0 * SUM(Total_Downtime_Min) / SUM(Batch_Duration_Min) AS DECIMAL(5,1)) AS Downtime_Pct,
       CAST(AVG(Efficiency_Pct) AS DECIMAL(5,1))       AS Avg_Efficiency_Pct
FROM dbo.Fact_Batch
UNION ALL
SELECT 'Mock',
       COUNT(*), COUNT(DISTINCT DateKey),
       CAST(AVG(1.0 * Total_Downtime_Min) AS DECIMAL(6,1)),
       CAST(100.0 * SUM(Total_Downtime_Min) / SUM(Batch_Duration_Min) AS DECIMAL(5,1)),
       CAST(AVG(Efficiency_Pct) AS DECIMAL(5,1))
FROM mock.Fact_Batch;

/* M2. Same check by downtime category (Human / Machine / Material / Other) */
WITH real_cat AS (
    SELECT f.Factor_Category, SUM(d.Downtime_Minutes) AS Minutes
    FROM dbo.Fact_Downtime d JOIN dbo.Dim_DowntimeFactor f ON f.FactorID = d.FactorID
    GROUP BY f.Factor_Category),
mock_cat AS (
    SELECT f.Factor_Category, SUM(d.Downtime_Minutes) AS Minutes
    FROM mock.Fact_Downtime d JOIN dbo.Dim_DowntimeFactor f ON f.FactorID = d.FactorID
    GROUP BY f.Factor_Category)
SELECT r.Factor_Category,
       CAST(100.0 * r.Minutes / SUM(r.Minutes) OVER () AS DECIMAL(5,1)) AS Real_Pct,
       CAST(100.0 * m.Minutes / SUM(m.Minutes) OVER () AS DECIMAL(5,1)) AS Mock_Pct
FROM real_cat r JOIN mock_cat m ON m.Factor_Category = r.Factor_Category
ORDER BY Real_Pct DESC;

/* M3. Average downtime per batch by operator: real vs mock */
SELECT o.Operator_Name, o.Shift,
       CAST(AVG(CASE WHEN s.Source = 'Real' THEN 1.0 * s.Total_Downtime_Min END) AS DECIMAL(6,1)) AS Real_Avg,
       CAST(AVG(CASE WHEN s.Source = 'Mock' THEN 1.0 * s.Total_Downtime_Min END) AS DECIMAL(6,1)) AS Mock_Avg
FROM (SELECT 'Real' AS Source, OperatorID, Total_Downtime_Min FROM dbo.Fact_Batch
      UNION ALL
      SELECT 'Mock', OperatorID, Total_Downtime_Min FROM mock.Fact_Batch) s
JOIN dbo.Dim_Operator o ON o.OperatorID = s.OperatorID
GROUP BY o.Operator_Name, o.Shift
ORDER BY Mock_Avg;

/* M4. Which model forecasts downtime best? (error in minutes per batch, lower is better) */
SELECT Model, MAE_Test, RMSE_Test, MAE_Real_38,
       CASE WHEN Is_Best = 1 THEN 'Used for the forecast' ELSE '' END AS Note
FROM dbo.ML_Model_Comparison
ORDER BY MAE_Test;

/* M5. What drives downtime per batch? (feature importance) */
SELECT Feature, CAST(100 * Importance AS DECIMAL(5,1)) AS Importance_Pct
FROM dbo.ML_Feature_Importance
ORDER BY Importance DESC;

/* F1. Tomorrow: expected downtime and batches by product */
SELECT f.Forecast_Date, f.ProductID, p.Flavor, p.Size,
       f.Expected_Downtime_Per_Batch, f.Planned_Batches,
       f.Batches_If_No_Downtime, f.Batches_Lost
FROM dbo.Fact_Forecast_ML f
JOIN dbo.Dim_Product p ON p.ProductID = f.ProductID
ORDER BY f.Planned_Batches DESC;

/* F2. Tomorrow: which causes will cost the most minutes? */
SELECT Description, Factor_Category, Expected_Min_Next_Day,
       CAST(100.0 * Expected_Min_Next_Day / SUM(Expected_Min_Next_Day) OVER () AS DECIMAL(5,1)) AS Pct
FROM dbo.Fact_Forecast_ML_Cause
ORDER BY Expected_Min_Next_Day DESC;

/* F3. Tomorrow: batches if each operator runs the line */
SELECT Operator_Name, Shift, Planned_Product, Expected_Downtime_Per_Batch, Planned_Batches
FROM dbo.Fact_Forecast_ML_Operator
ORDER BY Planned_Batches DESC, Expected_Downtime_Per_Batch;

/* F4. Next 30 days: totals by product */
SELECT ProductID,
       COUNT(*)                                          AS Working_Days,
       CAST(AVG(Expected_Downtime_Per_Batch) AS DECIMAL(6,1)) AS Avg_Downtime_Per_Batch,
       SUM(Planned_Batches)                              AS Planned_Batches,
       SUM(Batches_If_No_Downtime)                       AS Batches_If_No_Downtime,
       SUM(Batches_Lost)                                 AS Batches_Lost,
       CAST(SUM(Expected_Downtime_Day) / 60.0 AS DECIMAL(6,1)) AS Downtime_Hours
FROM dbo.Fact_Forecast_ML_30Day
GROUP BY ProductID
ORDER BY Planned_Batches DESC;

/* F5. Next 30 days: week by week plan for the main product (CO-600) */
SELECT DATEPART(ISO_WEEK, Forecast_Date)   AS ISO_Week,
       MIN(Forecast_Date)                  AS Week_Start,
       COUNT(*)                            AS Working_Days,
       SUM(Planned_Batches)                AS Planned_Batches,
       SUM(Batches_Lost)                   AS Batches_Lost
FROM dbo.Fact_Forecast_ML_30Day
WHERE ProductID = 'CO-600'
GROUP BY DATEPART(ISO_WEEK, Forecast_Date)
ORDER BY Week_Start;

/* F6. Next 30 days: which weekday is expected to lose the most time? */
SELECT Day_Name,
       CAST(AVG(Expected_Downtime_Per_Batch) AS DECIMAL(6,1)) AS Avg_Downtime_Per_Batch,
       CAST(AVG(1.0 * Planned_Batches) AS DECIMAL(6,1))       AS Avg_Batches
FROM dbo.Fact_Forecast_ML_30Day
WHERE ProductID = 'CO-600'
GROUP BY Day_Name
ORDER BY Avg_Downtime_Per_Batch DESC;
GO
