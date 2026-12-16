"""Mobile asthma-care scheduling: which van visits which school each day, and which patients are seen.

Multi-month MILP solved with Gurobi. Usage:
    python schedule_vans.py data/MobileCareData.xlsx results/schedule.xlsx
"""
import sys
import pandas as pd
import gurobipy as gp
from gurobipy import GRB
import openpyxl  # required for ExcelWriter(engine="openpyxl")

def build_and_solve_month(patients_df,schools_list,vans_list,days_list,CapPerDay=16,alpha=0.5,beta=0.5,mip_gap_target=0.01,time_limit=60):
    # w_i = .5 * severity + .5 * overdue
    work_df = patients_df.copy()
    work_df["w_i"] = alpha * work_df["severity_score"] + beta * work_df["overdue_months"]

    # Index sets for this month
    patient_ids = work_df["patient_id"].tolist()
    school_of   = dict(zip(work_df["patient_id"], work_df["School_ID"]))
    M_i         = dict(zip(work_df["patient_id"], work_df["M_i"]))
    w_i         = dict(zip(work_df["patient_id"], work_df["w_i"]))

    # For capacity: which patients belong to each school
    patients_by_school = {
        s: work_df.loc[work_df["School_ID"] == s, "patient_id"].tolist()
        for s in schools_list
    }

    m = gp.Model("MCF_Scheduling_Month")
    # z[s,v,h] = 1 if van v goes to school s on day h
    z = m.addVars(
        schools_list,
        vans_list,
        days_list,
        vtype=GRB.BINARY,
        name="z"
    )

    # y[i,v,h] = # appts given to patient i by van v on day h
    # We'll allow {0,1} behavior via constraints.
    y = m.addVars(
        patient_ids,
        vans_list,
        days_list,
        vtype=GRB.INTEGER,
        lb=0,
        name="y"
    )

    # Objective: maximize sum of w_i * visits
    m.setObjective(
        gp.quicksum(
            w_i[i] * y[i,v,h]
            for i in patient_ids
            for v in vans_list
            for h in days_list
        ),
        GRB.MAXIMIZE
    )

    # Constraint 1: each van serves at most ONE school per day
    # sum_s z[s,v,h] <= 1 for every van v, day h
    for v in vans_list:
        for h in days_list:
            m.addConstr(
                gp.quicksum(z[s,v,h] for s in schools_list) <= 1,
                name=f"oneSchoolPerVanDay_v{v}_h{h}"
            )

    # Constraint 2: each school gets at most ONE van per day
    # sum_v z[s,v,h] <= 1 for every school s, day h
    for s in schools_list:
        for h in days_list:
            m.addConstr(
                gp.quicksum(z[s,v,h] for v in vans_list) <= 1,
                name=f"oneVanPerSchoolDay_s{s}_h{h}"
            )

    # Constraint 3: patient i can only be seen if van v is physically at i's school that day
    # y[i,v,h] <= M_i[i] * z[ school_of[i], v, h ]
    for i in patient_ids:
        s_i = school_of[i]
        for v in vans_list:
            for h in days_list:
                m.addConstr(
                    y[i,v,h] <= M_i[i] * z[s_i, v, h],
                    name=f"patientSeenOnlyIfVanPresent_i{i}_v{v}_h{h}"
                )

    # Constraint 4: per-van per-day capacity (16 appts = 9:00-5:30, 30min slots)
    for v in vans_list:
        for h in days_list:
            m.addConstr(
                gp.quicksum(
                    y[i,v,h]
                    for s in schools_list
                    for i in patients_by_school[s]
                ) <= CapPerDay,
                name=f"capacity_v{v}_h{h}"
            )

    # Constraint 5: per-patient monthly limit
    # sum_{v,h} y[i,v,h] <= M_i[i]
    for i in patient_ids:
        m.addConstr(
            gp.quicksum(y[i,v,h] for v in vans_list for h in days_list) <= M_i[i],
            name=f"monthlyCap_i{i}"
        )

    # Good-enough solve settings
    m.Params.MIPGap    = mip_gap_target   
    m.Params.TimeLimit = time_limit 

    # Solve
    m.optimize()

    # Van routing: which school each van visits each day
    van_sched_rows = []
    for v in vans_list:
        for h in days_list:
            chosen = [s for s in schools_list if z[s,v,h].X > 0.5]
            van_sched_rows.append({
                "day": h,
                "van": v,
                "school_id": chosen[0] if chosen else None
            })
    van_schedule_df = pd.DataFrame(van_sched_rows)

    # Appointment schedule: who is seen when
    appt_rows = []
    for i in patient_ids:
        row_i = work_df.loc[work_df["patient_id"] == i].iloc[0]
        for v in vans_list:
            for h in days_list:
                qty = y[i,v,h].X
                if qty > 0.5:
                    appt_rows.append({
                        "day": h,
                        "van": v,
                        "patient_id": i,
                        "school_id": row_i["School_ID"],
                        "severity_score": int(row_i["severity_score"]),
                        "overdue_months_at_start": float(round(row_i["overdue_months"], 2)),
                        "visits_scheduled_that_day": int(round(qty)),
                        "w_i": float(round(w_i[i], 3))
                    })
    appt_schedule_df = pd.DataFrame(appt_rows)

    # Daily load: how many total visits each van delivers each day (capacity sanity)
    if len(appt_schedule_df) > 0:
        daily_load_df = (
            appt_schedule_df
            .groupby(["day","van"])
            .agg(total_visits=("visits_scheduled_that_day","sum"))
            .reset_index()
            .sort_values(["day","van"])
        )
    else:
        daily_load_df = pd.DataFrame(columns=["day","van","total_visits"])

    # Daily objective contribution: sum of w_i * y[i,v,h] by van, by day
    daily_obj_rows = []
    for v in vans_list:
        for h in days_list:
            contrib = 0.0
            for i in patient_ids:
                qty = y[i,v,h].X
                if qty > 1e-6:
                    contrib += w_i[i] * qty
            daily_obj_rows.append({
                "day": h,
                "van": v,
                "objective_contribution": contrib
            })
    daily_obj_df = pd.DataFrame(daily_obj_rows)

    # Also compute total objective per day across both vans
    total_obj_by_day = (
        daily_obj_df
        .groupby("day")["objective_contribution"]
        .sum()
        .reset_index()
        .rename(columns={"objective_contribution": "total_objective_that_day"})
        .sort_values("day")
    )

    # Merge per-van objective with total for readability in Excel
    daily_obj_df = (
        daily_obj_df
        .merge(total_obj_by_day, on="day", how="left")
        .sort_values(["day","van"])
    )

    return m, van_schedule_df, appt_schedule_df, daily_load_df, daily_obj_df


def update_overdue_after_month(patients_df, appt_schedule_df):
    updated = patients_df.copy()
    seen_patients = set(appt_schedule_df["patient_id"].unique().tolist())

    # Seen -> overdue = 0
    updated.loc[
        updated["patient_id"].isin(seen_patients),
        "overdue_months"
    ] = 0.0

    # Not seen -> overdue += 1
    updated.loc[
        ~updated["patient_id"].isin(seen_patients),
        "overdue_months"
    ] = updated.loc[
        ~updated["patient_id"].isin(seen_patients),
        "overdue_months"
    ] + 1.0

    return updated

xlsx_path = sys.argv[1] if len(sys.argv) > 1 else "data/MobileCareData.xlsx"

# Case_PatientList: wide table, columns like "SCHOOL #0", "SCHOOL #1", ..., each cell has a patient ID
patient_list_df = pd.read_excel(xlsx_path, sheet_name="Case_PatientList")

# Case_PatientSeverity: maps patient ID -> severity class
severity_df = pd.read_excel(xlsx_path, sheet_name="Case_PatientSeverity")
severity_df.columns = ["PATIENT", "SEVERITY_CLASS"]

# Melt Case_PatientList to long format:
# Each row becomes (SchoolCol, PATIENT)
patient_long = (
    patient_list_df
    .melt(var_name="SchoolCol", value_name="PATIENT")
    .dropna(subset=["PATIENT"])
)

# Extract numeric School_ID from column name "SCHOOL #X"
patient_long["School_ID"] = (
    patient_long["SchoolCol"]
    .str.extract(r"#(\d+)")
    .astype(int)
)

# Merge in severity so each patient row has severity
patients_raw = patient_long.merge(severity_df, on="PATIENT", how="left")

# Safety de-dup if same (PATIENT, School_ID) shows up multiple times in Excel formatting
patients_raw = patients_raw.drop_duplicates(
    subset=["PATIENT", "School_ID"]
).reset_index(drop=True)

# Map severity class to numeric 1 to 4
severity_score_map = {
    "MildIntermittent":   1,
    "MildPersistent":     2,
    "ModeratePersistent": 3,
    "SeverePersistent":   4
}
patients_raw["severity_score"] = patients_raw["SEVERITY_CLASS"].map(severity_score_map)

# Monthly cap M_i (how many times per 20-day horizon we let them be scheduled)
# Right now we cap everyone at 1. If you want severe kids allowed twice:
def M_i_from_severity(score):
    return 1
patients_raw["M_i"] = patients_raw["severity_score"].apply(M_i_from_severity)

# Use real patient IDs from Excel as solver IDs (critical!)
patients_raw["patient_id"] = patients_raw["PATIENT"]

# Initialize overdue to 0 for Month 1
patients_raw["overdue_months"] = 0.0

# Build index sets for model
days_list    = list(range(20))                  
vans_list    = [0, 1]                                 
schools_list = sorted(patients_raw["School_ID"].unique())  # distinct schools in data
num_months = 3  # Month 1, Month 2, Month 3
excel_out = sys.argv[2] if len(sys.argv) > 2 else "results/schedule.xlsx"
writer = pd.ExcelWriter(excel_out, engine="openpyxl")
current_patients_df = patients_raw.copy()

for month_idx in range(1, num_months + 1):
    print(f"\n=== Solving Month {month_idx} ===")

    model, van_sched_df, appt_sched_df, daily_load_df, daily_obj_df = build_and_solve_month(
        patients_df=current_patients_df,
        schools_list=schools_list,
        vans_list=vans_list,
        days_list=days_list,
        CapPerDay=16,        # 16 half-hour slots per van per day
        alpha=0.5,
        beta=0.5,
        mip_gap_target=0.01, 
        time_limit=60       
    )

    van_sched_df.to_excel( writer, sheet_name=f"Month{month_idx}_Vans", index=False )
    appt_sched_df.to_excel(writer, sheet_name=f"Month{month_idx}_Appts", index=False )
    daily_load_df.to_excel(writer, sheet_name=f"Month{month_idx}_Load", index=False )
    daily_obj_df.to_excel( writer, sheet_name=f"Month{month_idx}_Obj",  index=False )

    current_patients_df = update_overdue_after_month(current_patients_df, appt_sched_df)

writer.close()
print(f"\nAll done. Results written to {excel_out}")