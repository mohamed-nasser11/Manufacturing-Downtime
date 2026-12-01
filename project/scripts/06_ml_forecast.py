"""
Step 6: Machine learning forecast of next-day downtime and batches.

Trains on the mock-up history (data/mock, 3 months, same schema) and is
checked twice:
  1. on the last 4 weeks of the mock history (time-based split, never seen in training)
  2. on the 38 REAL batches (29 Aug - 3 Sep 2024)

Then it forecasts the next operating day (4 Sep 2024):
  Q1. expected downtime per batch and number of batches, by product
  Q2. expected downtime by cause
  Q3. number of batches if each operator runs the line
and every working day of the next 30 days (4 Sep - 3 Oct 2024):
  Q4. expected downtime and batches per day and for the month, by product
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder

BASE_DIR = Path(__file__).resolve().parent.parent if "__file__" in globals() else Path.cwd().parent
MOCK, CLEAN = BASE_DIR / "data" / "mock", BASE_DIR / "data" / "clean"
OUT, FIG = BASE_DIR / "data" / "forecast_ml", BASE_DIR / "reports" / "figures"
AVAILABLE_MIN = 24 * 60
NEXT_DAY = pd.Timestamp("2024-09-04")
HORIZON_DAYS = 30                          # Q4: 4 Sep - 3 Oct 2024
CAT = ["ProductID", "Operator_Name", "Shift", "Day_Name"]
NUM = ["Min_Batch_Time", "Changeover", "Batch_Seq", "Prev_Day_Avg", "Rolling_7d_Avg"]
TARGET = "Total_Downtime_Min"
BLUE, NAVY, LIGHT = "#2F7FE6", "#0A2A5E", "#BFD8F7"


def load(folder, source):
    b = (pd.read_csv(folder / "Fact_Batch.csv")
         .merge(pd.read_csv(folder / "Dim_Product.csv"), on="ProductID")
         .merge(pd.read_csv(folder / "Dim_Operator.csv"), on="OperatorID")
         .merge(pd.read_csv(folder / "Dim_Date.csv"), on="DateKey"))
    b["Date"] = pd.to_datetime(b["Date"])
    b["Source"] = source
    return b


def add_features(df):
    """Features known before the batch starts."""
    df = df.sort_values(["Date", "BatchID"]).reset_index(drop=True)
    df["Changeover"] = (df["ProductID"] != df["ProductID"].shift()).astype(int)
    df["Batch_Seq"] = df.groupby("Date").cumcount() + 1
    daily = df.groupby("Date")[TARGET].mean()
    prev = daily.shift(1)
    roll = daily.shift(1).rolling(7, min_periods=1).mean()
    df["Prev_Day_Avg"] = df["Date"].map(prev)
    df["Rolling_7d_Avg"] = df["Date"].map(roll)
    df[["Prev_Day_Avg", "Rolling_7d_Avg"]] = df[["Prev_Day_Avg", "Rolling_7d_Avg"]].fillna(daily.mean())
    return df


def models():
    enc = lambda: ColumnTransformer([("cat", OneHotEncoder(handle_unknown="ignore"), CAT)],
                                    remainder="passthrough")
    return {
        "Linear Regression": make_pipeline(enc(), LinearRegression()),
        "Random Forest": make_pipeline(enc(), RandomForestRegressor(
            n_estimators=300, min_samples_leaf=10, random_state=42)),
        "Gradient Boosting": make_pipeline(enc(), GradientBoostingRegressor(
            n_estimators=200, max_depth=3, learning_rate=0.05, random_state=42)),
    }


def score(y, pred):
    return mean_absolute_error(y, pred), mean_squared_error(y, pred) ** 0.5


def simulate_day(model, history, product_id, morning_op, evening_op, min_time, shift_of,
                 day=None, prev_avg=None, roll_avg=None):
    """Run one day batch by batch: predict downtime, move the clock, count batches."""
    day = NEXT_DAY if day is None else day
    if prev_avg is None:
        daily = history.groupby("Date")[TARGET].mean()
        prev_avg, roll_avg = daily.iloc[-1], daily.iloc[-7:].mean()
    clock, n, preds = 0, 0, []
    while True:
        op = morning_op if clock < 8 * 60 else evening_op
        row = pd.DataFrame([{
            "ProductID": product_id, "Operator_Name": op, "Shift": shift_of[op],
            "Day_Name": day.day_name(), "Min_Batch_Time": min_time[product_id],
            "Changeover": int(n == 0), "Batch_Seq": n + 1,
            "Prev_Day_Avg": prev_avg, "Rolling_7d_Avg": roll_avg}])
        dt = float(model.predict(row[CAT + NUM])[0])
        cycle = min_time[product_id] + dt
        if clock + cycle > AVAILABLE_MIN:
            break
        clock += cycle
        n += 1
        preds.append(dt)
    return n, float(np.mean(preds)) if preds else np.nan


def forecast_month(model, history, product_ids, pairs, min_time, shift_of):
    """Q4. Every working day of the next 30 days (Sundays off, as in the history).
    Each day uses the previous days' forecasts as its 'previous day' and
    '7-day average' inputs, so the forecast rolls forward one day at a time."""
    daily = list(history.groupby("Date")[TARGET].mean().values)
    rows = []
    for day in pd.date_range(NEXT_DAY, periods=HORIZON_DAYS, freq="D"):
        if day.day_name() == "Sunday":
            continue
        prev_avg, roll_avg = daily[-1], float(np.mean(daily[-7:]))
        day_dt = []
        for pid in product_ids:
            runs = [simulate_day(model, history, pid, m, e, min_time, shift_of,
                                 day, prev_avg, roll_avg) for m, e in pairs]
            n = int(round(np.mean([r[0] for r in runs])))
            dt = float(np.mean([r[1] for r in runs]))
            day_dt.append(dt)
            rows.append({"Forecast_Date": day.date(), "Day_Name": day.day_name(), "ProductID": pid,
                         "Expected_Downtime_Per_Batch": round(dt, 1), "Planned_Batches": n,
                         "Batches_If_No_Downtime": AVAILABLE_MIN // int(min_time[pid]),
                         "Expected_Downtime_Day": int(round(n * dt))})
        daily.append(float(np.mean(day_dt)))
    month = pd.DataFrame(rows)
    month["Batches_Lost"] = month["Batches_If_No_Downtime"] - month["Planned_Batches"]
    return month


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    FIG.mkdir(parents=True, exist_ok=True)

    mock, real = load(MOCK, "mock"), load(CLEAN, "real")
    data = add_features(pd.concat([mock, real], ignore_index=True))
    mock, real = data[data["Source"] == "mock"], data[data["Source"] == "real"]

    # Time-based split: last 4 weeks of the history are the test set
    cutoff = mock["Date"].max() - pd.Timedelta(days=28)
    train, test = mock[mock["Date"] <= cutoff], mock[mock["Date"] > cutoff]
    X = lambda d: d[CAT + NUM]

    rows, fitted = [], {}
    base = train[TARGET].mean()
    prod_avg = train.groupby("ProductID")[TARGET].mean()
    for name, pred_test, pred_real in [
        ("Overall average", np.full(len(test), base), np.full(len(real), base)),
        ("Product average", test["ProductID"].map(prod_avg), real["ProductID"].map(prod_avg))]:
        rows.append((name, *score(test[TARGET], pred_test), score(real[TARGET], pred_real)[0]))
    for name, m in models().items():
        m.fit(X(train), train[TARGET])
        fitted[name] = m
        rows.append((name, *score(test[TARGET], m.predict(X(test))),
                     score(real[TARGET], m.predict(X(real)))[0]))
    comp = pd.DataFrame(rows, columns=["Model", "MAE_Test", "RMSE_Test", "MAE_Real_38"]).round(2)
    comp.to_csv(OUT / "ml_model_comparison.csv", index=False)
    print(f"Train: {len(train):,} batches  |  Test (last 4 weeks): {len(test):,}  |  Real check: {len(real)}")
    print(comp.to_string(index=False))

    ml = comp[comp["Model"].isin(fitted)]
    best_name = ml.loc[ml["MAE_Test"].idxmin(), "Model"]
    print(f"\nBest model: {best_name}")
    best = fitted[best_name]
    best.fit(X(mock), mock[TARGET])          # refit on all history for tomorrow

    # Feature importance (Random Forest, grouped back to original features)
    rf = fitted["Random Forest"]
    names = rf[0].get_feature_names_out()
    imp = pd.Series(rf[-1].feature_importances_, index=names)
    group = lambda n: next((c for c in CAT + NUM if c in n), n)
    imp = imp.groupby(imp.index.map(group)).sum().sort_values()
    imp.to_csv(OUT / "feature_importance.csv", header=["Importance"])

    # ---------- Next-day forecast ----------
    product = pd.read_csv(CLEAN / "Dim_Product.csv")
    operator = pd.read_csv(CLEAN / "Dim_Operator.csv")
    min_time = product.set_index("ProductID")["Min_Batch_Time"]
    shift_of = operator.set_index("Operator_Name")["Shift"]
    history = data

    # Q1: by product, typical crew (average of the 4 morning/evening pairs)
    pairs = [(m, e) for m in shift_of[shift_of == "Morning"].index for e in shift_of[shift_of == "Evening"].index]
    q1 = []
    for pid in min_time.index:
        runs = [simulate_day(best, history, pid, m, e, min_time, shift_of) for m, e in pairs]
        q1.append({"Forecast_Date": NEXT_DAY.date(), "ProductID": pid,
                   "Expected_Downtime_Per_Batch": round(np.mean([r[1] for r in runs]), 1),
                   "Planned_Batches": int(round(np.mean([r[0] for r in runs]))),
                   "Batches_If_No_Downtime": AVAILABLE_MIN // int(min_time[pid]),
                   "Model": best_name})
    q1 = pd.DataFrame(q1)
    q1["Batches_Lost"] = q1["Batches_If_No_Downtime"] - q1["Planned_Batches"]
    q1.to_csv(OUT / "ml_next_day_forecast.csv", index=False)
    print("\nQ1. Next-day forecast by product")
    print(q1.drop(columns=["Forecast_Date", "Model"]).to_string(index=False))

    # Q3: one operator runs the line all day (main product)
    main_product = real["ProductID"].value_counts().idxmax()
    q3 = []
    for op in shift_of.index:
        n, dt = simulate_day(best, history, main_product, op, op, min_time, shift_of)
        q3.append({"Operator_Name": op, "Shift": shift_of[op], "Planned_Product": main_product,
                   "Expected_Downtime_Per_Batch": round(dt, 1), "Planned_Batches": n})
    q3 = pd.DataFrame(q3).sort_values("Planned_Batches", ascending=False)
    q3.to_csv(OUT / "ml_next_day_by_operator.csv", index=False)
    print(f"\nQ3. Batches of {main_product} if each operator runs the line")
    print(q3.to_string(index=False))

    # Q2: expected minutes by cause = forecast downtime x cause share in the history
    dt_all = pd.concat([pd.read_csv(MOCK / "Fact_Downtime.csv"), pd.read_csv(CLEAN / "Fact_Downtime.csv")])
    factors = pd.read_csv(CLEAN / "Dim_DowntimeFactor.csv")
    share = (dt_all.merge(factors, on="FactorID").groupby(["Description", "Factor_Category"])
             ["Downtime_Minutes"].sum())
    share = share / share.sum()
    main = q1.set_index("ProductID").loc[main_product]
    total_day = main["Expected_Downtime_Per_Batch"] * main["Planned_Batches"]
    q2 = (share * total_day).round().astype(int).rename("Expected_Min_Next_Day").reset_index()
    q2 = q2.sort_values("Expected_Min_Next_Day", ascending=False)
    q2.to_csv(OUT / "ml_next_day_by_cause.csv", index=False)
    print(f"\nQ2. Expected downtime by cause ({main['Planned_Batches']} batches of {main_product})")
    print(q2.to_string(index=False))

    # Q4: next 30 days, rolling forward one day at a time
    month = forecast_month(best, history, list(min_time.index), pairs, min_time, shift_of)
    month["Model"] = best_name
    month.to_csv(OUT / "ml_30_day_forecast.csv", index=False)
    summary = (month.groupby("ProductID", sort=False)
               .agg(Working_Days=("Forecast_Date", "nunique"),
                    Expected_Downtime_Per_Batch=("Expected_Downtime_Per_Batch", "mean"),
                    Planned_Batches=("Planned_Batches", "sum"),
                    Batches_If_No_Downtime=("Batches_If_No_Downtime", "sum"),
                    Expected_Downtime_Hours=("Expected_Downtime_Day", "sum"))
               .round(1).reset_index())
    summary["Expected_Downtime_Hours"] = (summary["Expected_Downtime_Hours"] / 60).round(1)
    summary["Batches_Lost"] = summary["Batches_If_No_Downtime"] - summary["Planned_Batches"]
    summary.to_csv(OUT / "ml_30_day_summary.csv", index=False)
    print(f"\nQ4. Next 30 days ({month['Forecast_Date'].min()} to {month['Forecast_Date'].max()}, "
          f"{summary['Working_Days'].iloc[0]} working days), if the line runs one product all month")
    print(summary.to_string(index=False))

    # ---------- Figures ----------
    fig, ax = plt.subplots(figsize=(8, 4))
    c = comp.sort_values("MAE_Test", ascending=False)
    ax.barh(c["Model"], c["MAE_Test"], color=[BLUE if m == best_name else LIGHT for m in c["Model"]])
    for i, v in enumerate(c["MAE_Test"]):
        ax.text(v + 0.2, i, f"{v:.1f}", va="center")
    ax.set_xlabel("Mean absolute error (minutes per batch, last 4 weeks)")
    ax.set_title("Model comparison (lower is better)")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); fig.savefig(FIG / "09_ml_model_comparison.png", dpi=150); plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 4))
    ax.barh(imp.index, imp.values, color=BLUE)
    ax.set_title("What drives downtime? (Random Forest feature importance)")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); fig.savefig(FIG / "10_ml_feature_importance.png", dpi=150); plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 4.2))
    x = np.arange(len(q1))
    ax.bar(x - 0.2, q1["Batches_If_No_Downtime"], 0.4, color=LIGHT, label="If no downtime")
    ax.bar(x + 0.2, q1["Planned_Batches"], 0.4, color=NAVY, label=f"Planned ({best_name})")
    for i, v in enumerate(q1["Planned_Batches"]):
        ax.text(i + 0.2, v + 0.3, str(v), ha="center")
    ax.set_xticks(x, q1["ProductID"])
    ax.set_ylabel("Batches per day")
    ax.set_title(f"Next-day batch plan by product ({NEXT_DAY:%d %b %Y}, 24 h)")
    ax.legend(frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); fig.savefig(FIG / "11_ml_forecast_batches.png", dpi=150); plt.close(fig)


    fig, ax = plt.subplots(figsize=(10, 4.2))
    m = month[month["ProductID"] == main_product]
    d = pd.to_datetime(m["Forecast_Date"])
    ax.bar(d, m["Batches_If_No_Downtime"], color=LIGHT, width=0.8, label="If no downtime")
    ax.bar(d, m["Planned_Batches"], color=NAVY, width=0.5, label=f"Planned ({best_name})")
    ax.set_ylim(0, m["Batches_If_No_Downtime"].max() + 4)
    ax.set_ylabel("Batches per day")
    ax.set_title(f"Next 30 days: daily batch plan for {main_product} "
                 f"({int(m['Planned_Batches'].sum())} batches in {len(m)} working days)")
    ax.legend(frameon=False, loc="upper right", ncol=2)
    ax.spines[["top", "right"]].set_visible(False)
    fig.autofmt_xdate()
    fig.tight_layout(); fig.savefig(FIG / "12_ml_30_day_forecast.png", dpi=150); plt.close(fig)


if __name__ == "__main__":
    main()
