# Which service queue needs help first?

**Synthetic service desk · Python · Tableau Hyper · 1,800 resolved tickets**

Start a volume review in Connectivity and a separate process review for Sync errors. **Connectivity accounted for 181 breaches**, the largest count. **Sync errors missed 62.85% of targets**, the highest rate. A ranking based on only one metric would hide the other issue.

![Service categories by count and proportion of missed targets](results/decision.png)

Download [the interactive dashboard](results/dashboard.html) and open it locally in a browser. Filter by team, starting priority and reopening history. All calculations run offline on the embedded summary. Run `python dashboard.py` after rebuilding the CSV to refresh the file.

## Clock design

The clock runs 08:00 to 17:00 on weekdays, excluding two invented closure dates. Every interval uses local wall-clock minutes, with a half-open closing boundary. The active budget is 240 minutes for P1, 480 for P2 and 1,440 for P3. An escalation preserves the fraction already spent. A ticket resolved after four P2 hours and two P1 hours meets its target exactly. Reopening it for one more business minute breaches it. A closed interval consumes zero minutes.

All tickets have a final resolution. Among 282 reopened cases the breach rate is 52.48%, compared with 35.97% among the other cases. The generator gives reopened cases more active time. The difference is descriptive. [Example event histories](results/events_sample.csv) · [Issue summary](results/sla.csv)

## Explore in Tableau

Open the [verified Hyper extract](results/service.hyper) or the [CSV](results/tickets.csv). Place issue on Rows, SUM(breach) on Columns and AVG(breach) on a second sheet formatted as a percentage. Use team, priority and reopened as filters. Compare the initial priority with final_priority to identify escalations. The extract uses one row per ticket, so distinct ticket count and row count both equal 1,800.

1. Have the connectivity lead stratify the 181 misses by team and starting priority.
2. Review escalation timing and resolution steps for synchronization incidents.
3. Monitor breach count, rate and reopens together so changes in workload do not mask service quality.

## Reproduce

Run `python -m pip install -r requirements.txt` and `python run.py`. Checks cover a weekend plus holiday, exact SLA equality, reopened incidents and an independent minute-level traversal of 50 event histories.

For the optional native extract, install `tableauhyperapi==0.0.27579` and run `python export_tableau.py`. The exporter reopens the file and checks 1,800 unique tickets, 694 breaches and 282 reopens before replacing the snapshot. The chart above is rendered from the same CSV in Python.
