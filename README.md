# Mobile Asthma-Care Scheduling: Van Routing and Appointment Allocation

A mixed-integer linear program that decides which van visits which school on which day, and which patients are seen, for a mobile asthma-care provider serving about 1,600 school children at 20 Chicago schools with two vans.

Built for IEOR 4004 (Optimization Models and Methods), Columbia University, Fall 2025.

## Problem

The provider runs 20 days a month with two vans, each fitting 16 half-hour appointments a day, so it can offer about 640 appointments a month against up to 1,600 eligible patients. A look at two years of past schedules showed a misallocation:

- severe patients had a *lower* median appointment count than mild and moderate patients;
- each school only ever received one particular van;
- appointments per patient varied widely from school to school.

## Model

For each month, with patients i, schools s, vans v and days h:

- **Decisions:** z[s,v,h] ∈ {0,1} if van v goes to school s on day h; y[i,v,h] the number of appointments patient i gets from van v on day h.
- **Objective:** maximize Σ w_i · y[i,v,h], where the priority weight w_i = 0.5 · severity (1 to 4) + 0.5 · months overdue.
- **Constraints:**
  - each van visits at most one school a day (no travel between schools, which saves fuel and lost slots);
  - each school gets at most one van a day, though either van may now serve any school;
  - a patient can only be seen if a van is at their school that day;
  - at most 16 appointments per van per day;
  - at most one appointment per patient per month, to spread scarce slots.

Months are solved in sequence. After each month, patients who were seen reset to 0 months overdue and everyone else goes up by 1, so mild patients who were skipped rise in priority. Each month has 2 × 20 = 40 van-day routing decisions and up to 640 appointment slots. Gurobi solves to a 1% MIP gap.

## Results (saved three-month run)

| Month | Appointments | Severe | Moderate | Mild persistent | Mild intermittent | Unique patients seen so far |
|---|---|---|---|---|---|---|
| 1 | 595 | 87 | 438 | 70 | 0 | 595 |
| 2 | 576 | 49 | 216 | 288 | 23 | 915 |
| 3 | 637 | 57 | 213 | 366 | 1 | 1,291 |

In month 1, the vans go to the schools with the most severe and moderate cases, and 88% of appointments go to the top two severity groups. By month 2, the overdue term shifts capacity to mild persistent patients while severe patients stay covered. Over three months the schedule reaches about 1,300 distinct children, roughly 80% of the roster.

`results/van_schedule.csv` has the school each van visits on each day, and `results/monthly_summary.csv` has the table above. Patient-level schedules are not published.

## Running it

The case data (patient lists by school and patient severities) came with the course and is not included. Put it in `data/MobileCareData.xlsx` with sheets `Case_PatientList` (one column per `SCHOOL #k`, patient IDs below) and `Case_PatientSeverity` (patient, severity class). You also need a Gurobi license.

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
