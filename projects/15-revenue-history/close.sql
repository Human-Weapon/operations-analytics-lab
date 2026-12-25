-- Both business dates and information cutoffs use half-open intervals.
-- Each input is brought to invoice grain before combining amounts.
WITH period AS (
    SELECT CAST(? AS VARCHAR) AS starts,
           CAST(? AS VARCHAR) AS ends,
           CAST(? AS VARCHAR) AS as_of
),
eligible AS (
    SELECT i.invoice_id, c.contract_id, c.customer_id, i.service_day
    FROM invoice AS i
    JOIN contract AS c ON c.contract_id = i.contract_id
    CROSS JOIN period AS d
    WHERE i.service_day >= d.starts AND i.service_day < d.ends
),
price_versions AS (
    SELECT i.invoice_id, p.cents, p.recorded_on,
           ROW_NUMBER() OVER (PARTITION BY i.invoice_id ORDER BY p.recorded_on DESC) AS position
    FROM eligible AS i
    JOIN price_history AS p ON p.contract_id = i.contract_id
        AND i.service_day >= p.valid_from AND i.service_day < p.valid_until
    CROSS JOIN period AS d
    WHERE p.recorded_on < d.as_of
),
region_versions AS (
    SELECT i.invoice_id, r.region, r.recorded_on,
           ROW_NUMBER() OVER (PARTITION BY i.invoice_id ORDER BY r.recorded_on DESC) AS position
    FROM eligible AS i
    JOIN region_history AS r ON r.customer_id = i.customer_id
        AND i.service_day >= r.valid_from AND i.service_day < r.valid_until
    CROSS JOIN period AS d
    WHERE r.recorded_on < d.as_of
),
quantity_versions AS (
    SELECT q.invoice_id, q.units, q.recorded_on,
           ROW_NUMBER() OVER (PARTITION BY q.invoice_id ORDER BY q.recorded_on DESC) AS position
    FROM eligible AS i
    JOIN quantity_history AS q ON q.invoice_id = i.invoice_id
    CROSS JOIN period AS d
    WHERE q.recorded_on < d.as_of
),
paid AS (
    SELECT a.invoice_id, SUM(a.cents) AS paid_cents
    FROM receipt AS a
    CROSS JOIN period AS d
    WHERE a.effective_on < d.ends AND a.recorded_on < d.as_of
    GROUP BY a.invoice_id
)
SELECT i.invoice_id, i.service_day, r.region, q.units, p.cents,
       q.units * p.cents AS billed_cents, COALESCE(a.paid_cents, 0) AS paid_cents,
       r.recorded_on, q.recorded_on, p.recorded_on
FROM eligible AS i
JOIN price_versions AS p ON p.invoice_id = i.invoice_id AND p.position = 1
JOIN region_versions AS r ON r.invoice_id = i.invoice_id AND r.position = 1
JOIN quantity_versions AS q ON q.invoice_id = i.invoice_id AND q.position = 1
LEFT JOIN paid AS a ON a.invoice_id = i.invoice_id
ORDER BY i.invoice_id
