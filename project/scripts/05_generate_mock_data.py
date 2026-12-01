"""
Step 5: Generate mock-up history data for the machine learning forecast.

The real data has only 38 batches (6 days), which is too little to train and
test a machine learning model. This script simulates about 3 months of earlier
production on the SAME schema (same 6 tables, same columns) and follows the
patterns found in the real data:
  - product mix, minimum batch times and the 12 downtime factors are the real ones
  - how often each factor happens and how many minutes it costs come from the real data
  - operators work their real shifts (Dee/Dennis morning, Charlie/Mac evening)
  - operator-error factors depend on the operator (Mac makes more errors, Dee fewer)
  - "Batch change" happens mostly when the line switches product
  - Mondays (start-up after the Sunday stop) have a little more downtime

The mock data is ONLY used to train the forecasting model. All analysis,
SQL questions and dashboards stay on the real data.

Output: data/mock/  (Dim_Product, Dim_Operator, Dim_DowntimeFactor, Dim_Date,
                     Fact_Batch, Fact_Downtime)
Run from the project folder:  python scripts/05_generate_mock_data.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
CLEAN = BASE_DIR / "data" / "clean"
OUT_DIR = BASE_DIR / "data" / "mock"

SEED = 42
START, END = "2024-06-01", "2024-08-28"      # history before the real data
DAY_START = 6 * 60                            # first batch at 06:00
DAY_END = 24 * 60                             # no new batch after midnight
SHIFT_CHANGE = 14 * 60                        # morning 06-14, evening 14-24

# Effect of each operator on operator-error factors (1.0 = average)
OPERATOR_SKILL = {"Charlie": 0.90, "Dee": 0.85, "Dennis": 1.10, "Mac": 1.25}
# Effect of each product on machine / adjustment factors
PRODUCT_EFFECT = {"CO-2L": 1.30, "OR-600": 1.35, "RB-600": 1.05,
                  "CO-600": 0.95, "DC-600": 0.90, "LE-600": 0.90}
MONDAY_EFFECT = 1.15
BATCH_CHANGE_ID = 2


def factor_profile(downtime, n_batches):
    """Probability per batch and minutes (mean, sd, min, max) for each factor."""
    stats = downtime.groupby("FactorID")["Downtime_Minutes"].agg(["count", "mean", "std", "min", "max"])
    stats["p"] = stats["count"] / n_batches
    stats["std"] = stats["std"].fillna(stats["mean"] * 0.25)
    return stats


def main():
    rng = np.random.default_rng(SEED)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    product = pd.read_csv(CLEAN / "Dim_Product.csv")
    operator = pd.read_csv(CLEAN / "Dim_Operator.csv")
    factor = pd.read_csv(CLEAN / "Dim_DowntimeFactor.csv")
    batch_real = pd.read_csv(CLEAN / "Fact_Batch.csv")
    downtime_real = pd.read_csv(CLEAN / "Fact_Downtime.csv")

    profile = factor_profile(downtime_real, len(batch_real))
    # Emergency stop never happened in the real data: keep it rare
    profile.loc[1] = {"count": 0, "mean": 30, "std": 10, "min": 10, "max": 60, "p": 0.005}
    human = set(factor.loc[factor["Operator_Error"] == "Yes", "FactorID"])
    machine_like = set(factor.loc[factor["Factor_Category"].isin(["Machine", "Material"]), "FactorID"]) | {6}

    mix = batch_real["ProductID"].value_counts(normalize=True)
    min_time = product.set_index("ProductID")["Min_Batch_Time"]
    op_by_shift = operator.groupby("Shift")["OperatorID"].apply(list).to_dict()
    op_name = operator.set_index("OperatorID")["Operator_Name"]

    days = [d for d in pd.date_range(START, END, freq="D") if d.day_name() != "Sunday"]
    batches, events = [], []
    batch_id, event_id = 410001, 1
    last_product = None

    for day in days:
        # 1-3 product runs per day, products drawn from the real mix
        runs = list(rng.choice(mix.index, size=rng.integers(1, 4), p=mix.values))
        ops = {s: int(rng.choice(ids)) for s, ids in op_by_shift.items()}
        clock, run_i = DAY_START, 0
        per_run = max(1, int(rng.integers(3, 6)))
        n_in_run = 0
        while clock < DAY_END - 60:
            if n_in_run >= per_run and run_i < len(runs) - 1:
                run_i, n_in_run = run_i + 1, 0
            pid = runs[run_i]
            shift = "Morning" if clock < SHIFT_CHANGE else "Evening"
            oid = ops[shift]
            name = op_name[oid]
            changeover = pid != last_product

            total = 0
            for fid, row in profile.iterrows():
                p = row["p"]
                if fid == BATCH_CHANGE_ID:
                    p = 0.65 if changeover else 0.03
                if fid in human:
                    p *= OPERATOR_SKILL[name]
                if fid in machine_like:
                    p *= PRODUCT_EFFECT[pid]
                if day.day_name() == "Monday":
                    p *= MONDAY_EFFECT
                if rng.random() < min(p, 0.95):
                    minutes = rng.normal(row["mean"], row["std"])
                    minutes = int(round(np.clip(minutes, max(3, row["min"] * 0.7), row["max"] * 1.2)))
                    events.append((event_id, batch_id, int(fid), minutes))
                    event_id += 1
                    total += minutes

            duration = int(min_time[pid]) + total
            start = clock
            end = (clock + duration) % (24 * 60)
            batches.append({
                "BatchID": batch_id, "ProductID": pid, "OperatorID": oid,
                "DateKey": int(day.strftime("%Y%m%d")),
                "Start_Time": f"{start // 60 % 24:02d}:{start % 60:02d}:00",
                "End_Time": f"{end // 60:02d}:{end % 60:02d}:00",
                "Batch_Duration_Min": duration, "Total_Downtime_Min": total,
                "Efficiency_Pct": round(min_time[pid] / duration * 100, 2),
            })
            batch_id += 1
            clock += duration
            n_in_run += 1
            last_product = pid

    fact_batch = pd.DataFrame(batches)
    fact_downtime = pd.DataFrame(events, columns=["DowntimeID", "BatchID", "FactorID", "Downtime_Minutes"])

    dates = pd.DataFrame({"Date": pd.date_range(START, END, freq="D")})
    dates["DateKey"] = dates["Date"].dt.strftime("%Y%m%d").astype(int)
    dates["Day_Name"] = dates["Date"].dt.day_name()
    dates["Week"] = dates["Date"].dt.isocalendar().week.astype(int)
    dates["Month"] = dates["Date"].dt.month
    dates["Year"] = dates["Date"].dt.year
    dates["Date"] = dates["Date"].dt.date
    dim_date = dates[["DateKey", "Date", "Day_Name", "Week", "Month", "Year"]]

    for name, df in {"Dim_Product": product, "Dim_Operator": operator,
                     "Dim_DowntimeFactor": factor, "Dim_Date": dim_date,
                     "Fact_Batch": fact_batch, "Fact_Downtime": fact_downtime}.items():
        df.to_csv(OUT_DIR / f"{name}.csv", index=False)

    # Compare the mock data with the real data
    real_avg = batch_real["Total_Downtime_Min"].mean()
    mock_avg = fact_batch["Total_Downtime_Min"].mean()
    real_share = downtime_real.merge(factor, on="FactorID").groupby("Factor_Category")["Downtime_Minutes"].sum()
    mock_share = fact_downtime.merge(factor, on="FactorID").groupby("Factor_Category")["Downtime_Minutes"].sum()
    print(f"Mock batches: {len(fact_batch):,} over {len(days)} working days "
          f"({fact_batch['DateKey'].nunique()} days with production)")
    print(f"Downtime events: {len(fact_downtime):,}")
    print(f"Avg downtime per batch  real: {real_avg:.1f}  mock: {mock_avg:.1f}")
    print("Share of downtime by category (real vs mock):")
    print(pd.DataFrame({"real": real_share / real_share.sum(),
                        "mock": mock_share / mock_share.sum()}).round(3))


if __name__ == "__main__":
    main()
