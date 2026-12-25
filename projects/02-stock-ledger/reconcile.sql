-- Reconstruct the same physical cutoff twice, changing only the information available.
WITH balances AS (
    SELECT sku, site,
        SUM(CASE WHEN posted <= :asof THEN delta ELSE 0 END) AS first_book,
        SUM(delta) AS final_book,
        SUM(CASE WHEN state = 'Free' THEN delta ELSE 0 END) AS available,
        SUM(CASE WHEN state = 'Hold' THEN delta ELSE 0 END) AS hold,
        SUM(CASE WHEN posted > :asof THEN 1 ELSE 0 END) AS late_entries
    FROM ledger WHERE effective <= :asof
    GROUP BY sku, site
)
SELECT b.sku, b.site, c.family, b.first_book, b.final_book, b.available, b.hold,
       c.counted, b.late_entries, c.counted - b.first_book AS initial_gap,
       c.counted - b.final_book AS residual, c.cost_cents,
       ABS(c.counted - b.final_book) * c.cost_cents AS exposure_cents,
       CASE WHEN c.counted <> b.final_book THEN 'Recount'
            WHEN c.counted <> b.first_book THEN 'Posting lag'
            ELSE 'Clear' END AS action
FROM balances b JOIN counts c USING(sku, site)
ORDER BY exposure_cents DESC, b.sku, b.site;
