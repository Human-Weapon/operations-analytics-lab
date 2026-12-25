# Warehouse staffing under absence and demand shocks

**Synthetic operations case · 15 fictional workers · 7 days · OR-Tools CP-SAT**

The warehouse needs receiving, picking and dispatch coverage on two daily shifts. The manager can pay overtime or bring in qualified agency staff. I built a rolling assignment rule and a weekly integer model, then audited both rosters against the same coverage, pay and rest rules.

**Decision.** Use the weekly schedule when absences are known in advance. During the simulated absence wave it covers 76 posts with **one agency shift instead of three** and costs **$354 less** than the manual plan. When the absence wave coincides with six extra picking posts, reserve capacity for seven agency shifts. Staffing the surge exclusively in-house is infeasible because demand exceeds available headcount on affected days.

![Cost and agency shifts under three weekly scenarios](results/rosters.png)

| Scenario | Required posts | Manual cost | CP-SAT cost | Overtime hours, manual → CP-SAT | Agency shifts, manual → CP-SAT |
|---|---:|---:|---:|---:|---:|
| Regular | 76 | $13,876 | $13,812 | 16 → 8 | 0 → 0 |
| Absences | 76 | $14,475 | $14,121 | 24 → 24 | 3 → 1 |
| Surge and absences | 82 | $16,552 | $16,311 | 32 → 24 | 8 → 7 |

The three cases describe alternative weeks. The largest weekly difference occurs with absences alone. Under the surge, a headcount shortfall limits what better scheduling can achieve.

## Formulation

- Create a binary assignment for every eligible worker, day, shift and role. Each of the 42 day-shift-role groups must match its demand exactly after adding nonnegative integer agency coverage.
- The 06:00 and 14:00 shifts last eight hours. Employees can work at most one per day and six per week, with at least 12 hours between shifts. Assigning a late shift followed by an early one would leave only eight hours off.
- Pay the fictional worker's hourly rate for each hour plus a 50% premium after 40 hours. An agency shift costs $365 all-in. The objective minimizes the combined weekly payroll.
- The manual rule fills each open post in sequence with the least scheduled eligible person, breaking ties by wage and then worker code. It uses agency cover when the eligible pool is empty.
- The optimization receives the whole weekly calendar in advance. The absence test removes three people on Wednesday through Friday. The surge adds one picking post to each shift on those days. All pay and availability assumptions are fictional planning inputs.

## Verification and limits

The published run closed the optimality gap to **0% in all three cases**. [Solver results](results/comparison.csv) record the incumbent, objective bound and gap. The audit reconstructs staffing totals, checks skills and absences, verifies rest from timestamps, and reconciles payroll independently. Different solver versions can produce equally priced rosters.

The study assumes sufficient qualified agency staff, zero minimum guaranteed hours and a single isolated week. A live rollout would require availability updates, employee preferences, cross-week rest checks, break coverage and an agreed policy for roster changes.

## Reproduce and inspect

Run from this folder with Python 3.13. One solver worker and a fixed seed reduce variability. Different platforms can select different workers in tied optimal schedules. The [portfolio verifier](../../tools/reproduce.py) checks both rosters against the same inputs. It permits alternate CP-SAT assignments only when coverage, qualifications, absence and rest constraints hold, and post count, cost, overtime, agency use and the optimality certificate all match. Manual assignments must match exactly.

```sh
python -m pip install -r requirements.txt
python run.py
```

[Source](run.py) · [Skills and rates](results/skills.csv) · [Required posts](results/coverage.csv) · [Unavailable shifts by day](results/unavailable.csv) · [Full rosters](results/roster.csv) · [Comparison and bounds](results/comparison.csv)
