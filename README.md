# Mobile Asthma-Care Scheduling: Van Routing and Appointment Allocation

A mixed-integer linear program that decides which van visits which school on which day, and which patients are seen, for a mobile asthma-care provider serving about 1,600 school children at 20 Chicago schools with two vans.

Built for IEOR 4004 (Optimization Models and Methods), Columbia University, Fall 2025.

## Problem

The provider runs 20 days a month with two vans, each fitting 16 half-hour appointments a day, so it can offer about 640 appointments a month against up to 1,600 eligible patients. A look at two years of past schedules showed a misallocation:

- severe patients had a *lower* median appointment count than mild and moderate patients;
- each school only ever received one particular van;
- appointments per patient varied widely from school to school.

## Model

For each month, with patients $i$, schools $s$, vans $v$ and days $h$:

**Decisions**

- $z_{svh} \in \lbrace 0,1 \rbrace$: van $v$ goes to school $s$ on day $h$
- $y_{ivh} \in \mathbb{Z}_{\ge 0}$: appointments patient $i$ gets from van $v$ on day $h$

**Objective**

$$\max \sum_{i,v,h} w_i \, y_{ivh}, \qquad w_i = 0.5 \cdot \text{severity}_i + 0.5 \cdot \text{months overdue}_i$$

with severity encoded from 1 (mild intermittent) to 4 (severe persistent).

**Constraints**

$$\sum_s z_{svh} \le 1 \quad \forall v,h \qquad \text{(each van visits at most one school a day)}$$

$$\sum_v z_{svh} \le 1 \quad \forall s,h \qquad \text{(each school gets at most one van a day)}$$

$$y_{ivh} \le M_i \, z_{s(i),v,h} \quad \forall i,v,h \qquad \text{(patients are seen only where a van is)}$$

$$\sum_i y_{ivh} \le 16 \quad \forall v,h \qquad \text{(16 half-hour slots per van per day)}$$

$$\sum_{v,h} y_{ivh} \le M_i = 1 \quad \forall i \qquad \text{(one appointment per patient per month)}$$

Vans no longer travel between schools during a day, which saves fuel and lost slots, and either van may now serve any school. Months are solved in sequence. After each month, patients who were seen reset to 0 months overdue and everyone else goes up by 1, so skipped patients rise in priority. Gurobi solves each month to a 1% MIP gap.

## Results (three months, final run)

![Appointments by severity class](figures/appointments_by_severity.png)

| Month | Appointments | Severe | Moderate | Mild persistent | Mild intermittent | New patients | Unique patients so far |
|---|---|---|---|---|---|---|---|
| 1 | 640 | 87 | 456 | 97 | 0 | 640 | 640 |
| 2 | 640 | 84 | 238 | 318 | 0 | 331 | 971 |
| 3 | 640 | 74 | 214 | 337 | 15 | 338 | 1,309 |

- Every van-day runs at full capacity: 640 of 640 slots are used each month.
- In month 1, vans go to the schools with the most severe and moderate cases, and 85% of appointments go to those two groups.
- From month 2, the overdue term shifts capacity to mild persistent patients (half of all slots) while severe patients stay covered every month.
- Over three months the schedule reaches 1,309 distinct children, about 82% of the 1,600 on the roster, against a single-month cap of 640.

### Output files

Patient IDs in the case data are anonymized (`Patient #k`).

```
results/monthly_summary.csv          the table above
results/month{1,2,3}/
  van_schedule.csv                   school each van visits on each day
  appointments.csv                   every appointment: day, van, patient, school, severity, months overdue, weight
  daily_load.csv                     appointments delivered per van per day
  daily_objective.csv                objective contribution per van per day
```

## Running it

The input case data (patient lists by school and patient severities) came with the course and is not included. Put it in `data/MobileCareData.xlsx` with sheets `Case_PatientList` (one column per `SCHOOL #k`, patient IDs below) and `Case_PatientSeverity` (patient, severity class). You also need a Gurobi license.

```bash
pip install pandas openpyxl gurobipy
python schedule_vans.py data/MobileCareData.xlsx results/schedule.xlsx
```

The output workbook has four sheets per month: van routes, appointments, daily load and objective contribution.

## Ideas for further work

- Severities that change over time, plus patients entering and leaving the program.
- Days where vans run below capacity, and what it would be worth to allow visits to several schools in one day again.

## Author

Nandan Seth
