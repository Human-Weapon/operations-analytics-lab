-- A revision replaces the full business event. Deletions must win before filtering.
WITH valid AS (
    SELECT * FROM bronze WHERE units > 0 AND unit_cents >= 0
), ranked AS (
    SELECT *, ROW_NUMBER() OVER (
        PARTITION BY event_id ORDER BY revision DESC, batch_id DESC, row_id DESC
    ) AS position_in_history
    FROM valid
)
SELECT event_id, sku, site, business_day, units, unit_cents, revision
FROM ranked WHERE position_in_history = 1 AND deleted = 0
