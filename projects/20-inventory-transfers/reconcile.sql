-- Transfer and lot are the matching key. A dispatch precedes a receipt in the same hour.
CREATE TEMP TABLE visible AS
SELECT c.*, e.*, t.origin, t.destination, t.sku, t.sla_h, s.unit_cents,
       CASE WHEN t.ref IS NULL THEN 'unknown transfer'
            WHEN p.lot IS NULL THEN 'unplanned lot'
            WHEN e.site <> CASE WHEN kind='send' THEN origin ELSE destination END
              THEN 'wrong site' END AS issue
FROM cutoffs c JOIN events e ON e.h <= c.as_of AND e.posted <= c.known
LEFT JOIN transfers t USING(ref)
LEFT JOIN plan p USING(ref,lot)
LEFT JOIN stock s ON s.site=t.origin AND s.sku=t.sku AND s.lot=e.lot;

-- The peak cumulative shortfall is permanently unmatched. A later dispatch cannot
-- validate an earlier excess receipt. Recompute in event order for each cutoff.
CREATE TEMP TABLE stream AS
WITH running AS (
    SELECT *, SUM(CASE WHEN kind='send' THEN qty ELSE 0 END) OVER w AS sent,
              SUM(CASE WHEN kind='receive' THEN qty ELSE 0 END) OVER w AS claimed
    FROM visible WHERE issue IS NULL
    WINDOW w AS (PARTITION BY snapshot,ref,lot ORDER BY h,kind='receive',id
                 ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
), clipped AS (
    SELECT *, claimed - MAX(MAX(0,claimed-sent)) OVER (
        PARTITION BY snapshot,ref,lot ORDER BY h,kind='receive',id
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS accepted
    FROM running
)
SELECT *, LAG(accepted,1,0) OVER (
    PARTITION BY snapshot,ref,lot ORDER BY h,kind='receive',id) AS prior_accepted
FROM clipped;

CREATE TEMP TABLE exceptions AS
SELECT snapshot,id,ref,lot,site,issue,qty AS held FROM visible WHERE issue IS NOT NULL
UNION ALL
SELECT snapshot,id,ref,lot,site,'excess claim',qty-(accepted-prior_accepted)
FROM stream WHERE kind='receive' AND qty > accepted-prior_accepted;

-- Intersect half-open intervals of dispatch units and valid receipt units.
CREATE TEMP TABLE matches AS
SELECT d.snapshot,d.ref,d.lot,d.id AS dispatch,r.id AS receipt,
       MIN(d.sent,r.accepted) - MAX(d.sent-d.qty,r.prior_accepted) AS units
FROM stream d JOIN stream r USING(snapshot,ref,lot)
WHERE d.kind='send' AND r.kind='receive' AND d.h<=r.h
  AND r.accepted>r.prior_accepted AND r.prior_accepted<d.sent AND d.sent-d.qty<r.accepted;

CREATE TEMP TABLE layers AS
WITH received AS (
    SELECT snapshot,dispatch,SUM(units) AS matched FROM matches GROUP BY snapshot,dispatch
), detail AS (
    SELECT d.snapshot,d.ref,d.lot,d.id AS dispatch,d.origin,d.destination,d.sku,d.h AS sent_h,
           d.as_of-d.h AS age_h,d.sla_h,d.qty AS sent,COALESCE(matched,0) AS received,
           d.qty-COALESCE(matched,0) AS open_units,d.unit_cents
    FROM stream d LEFT JOIN received r ON d.snapshot=r.snapshot AND d.id=r.dispatch
    WHERE d.kind='send'
)
SELECT *,open_units*unit_cents AS open_cents,
       CASE WHEN age_h>sla_h THEN open_units ELSE 0 END AS overdue_units,
       CASE WHEN age_h>sla_h THEN open_units*unit_cents ELSE 0 END AS overdue_cents
FROM detail;

-- Destination stock inherits the origin's carrying value. The open amount is
-- attributed to the dispatch site for reporting, outside both sites' on-hand totals.
CREATE TEMP TABLE positions AS
WITH moves AS (
    SELECT snapshot,origin AS site,sku,lot,-sent AS change,-sent*unit_cents AS cents,
           open_units,open_cents FROM layers
    UNION ALL
    SELECT snapshot,destination,sku,lot,received,received*unit_cents,0,0 FROM layers
), totals AS (
    SELECT snapshot,site,sku,lot,SUM(change) AS delta,SUM(cents) AS delta_cents,
           SUM(open_units) AS transit,SUM(open_cents) AS transit_cents
    FROM moves GROUP BY snapshot,site,sku,lot
)
SELECT c.snapshot,s.site,s.sku,s.lot,s.opening,s.opening*s.unit_cents AS opening_cents,
       s.opening+COALESCE(delta,0) AS on_hand,
       s.opening*s.unit_cents+COALESCE(delta_cents,0) AS on_hand_cents,
       COALESCE(transit,0) AS transit,COALESCE(transit_cents,0) AS transit_cents
FROM cutoffs c CROSS JOIN stock s LEFT JOIN totals USING(snapshot,site,sku,lot);

CREATE TEMP TABLE by_lot AS
SELECT c.snapshot,p.ref,p.lot,p.ordered,p.ordered-COALESCE(SUM(l.sent),0) AS unsent,
       COALESCE(SUM(l.received),0) AS received,COALESCE(SUM(l.open_units),0) AS transit
FROM cutoffs c CROSS JOIN plan p LEFT JOIN layers l USING(snapshot,ref,lot)
GROUP BY c.snapshot,p.ref,p.lot,p.ordered;

CREATE TEMP TABLE queue AS
WITH overdue AS (
    SELECT snapshot,ref,origin,destination,sku,MAX(age_h-sla_h) AS max_hours_late,
           SUM(overdue_units) AS overdue_units,SUM(overdue_cents) AS overdue_cents
    FROM layers WHERE overdue_units>0 GROUP BY snapshot,ref,origin,destination,sku
)
SELECT *, ROW_NUMBER() OVER (PARTITION BY snapshot ORDER BY overdue_cents DESC,ref) AS value_rank,
          ROW_NUMBER() OVER (PARTITION BY snapshot ORDER BY max_hours_late DESC,ref) AS age_rank
FROM overdue;
