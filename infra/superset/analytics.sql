-- StockVision decision dashboard dataset: daily demand by store and family
SELECT reporting_daily.day, reporting_daily.store, products.family,
       SUM(historical_units) AS historical_units, SUM(simulated_units) AS simulated_units
FROM reporting_daily
JOIN products ON products.item = reporting_daily.item
GROUP BY reporting_daily.day, reporting_daily.store, products.family;
