-- Full refresh on one healthy hourly input set.

CREATE TABLE shipped AS
SELECT sku AS sku,
       units AS units,
       elapsed_s AS elapsed_s
FROM picks
WHERE state = 'shipped';

CREATE TABLE valued AS
SELECT shipped.units * catalog.unit_cents AS value_cents,
       CASE WHEN catalog.fragile = 1 THEN shipped.units ELSE 0 END AS fragile_units
FROM shipped JOIN catalog ON shipped.sku = catalog.sku;

CREATE TABLE throughput AS
SELECT COUNT(*) AS jobs,
       COALESCE(SUM(units), 0) AS units,
       COUNT(*) FILTER (WHERE elapsed_s > 180) AS slow_jobs
FROM shipped;

CREATE TABLE inventory AS
SELECT COALESCE(SUM(value_cents), 0) AS value_cents,
       COALESCE(SUM(fragile_units), 0) AS fragile_units
FROM valued;

CREATE TABLE staffing AS
SELECT SUM(minutes) AS minutes
FROM labor
WHERE role = 'pick';

CREATE TABLE productivity AS
SELECT throughput.units * 6000 / staffing.minutes AS uph_x100
FROM throughput CROSS JOIN staffing;
