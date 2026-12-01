# Manufacturing Downtime

> **"Why does the plant stop, and when might it stop again?"**

## Overview

Unplanned downtime is one of the most costly problems in manufacturing. Every hour a production line stands still means lost output, idle resources and missed delivery targets.

In this project I analyze historical production and downtime data from a soda bottling line to find **why the line stops**, then forecast the **expected downtime for the next day** and the **number of batches** the plant can deliver. The result is a realistic, data-driven view of next-day production capacity, not just a report on past stoppages.

**Tools:** SQL Server · Python (pandas, scikit-learn, Matplotlib) · Power BI

## Project Roadmap

| Phase | Objective | Tools | Deliverables |
|:-----:|-----------|-------|--------------|
| **1. Data Modeling & Preprocessing** | Design a star schema, then clean and preprocess the data. | SQL, Python | Clean dataset · Cleaning notebook |
| **2. Exploratory Analysis** | Define and answer the business questions that matter to decision makers. | SQL, Python | Analysis questions and answers |
| **3. Forecasting** | Forecast next-day downtime and, from it, the number of batches to produce. | Python (scikit-learn) | Forecast tables and charts |
| **4. Dashboard & Reporting** | Present all answers in a dashboard, a report and a presentation. | Power BI | Dashboard · Report · Presentation |

## Approach

1. **Data model.** I split the source workbook into a star schema of 6 tables (4 dimensions, 2 facts) and cleaned every table in one notebook.
2. **Analysis.** I answered the business questions in SQL and explored the data in Python: downtime causes (Pareto), operators, products, days and shifts.
3. **Baseline forecast.** I compared three estimates of downtime per batch with leave-one-out cross-validation and kept the one with the lowest error.
4. **Machine learning forecast.** The real data has only 38 batches over 5 production days, which is too little to train a model. I generated 3 months of mock-up history (1 Jun – 28 Aug 2024) with the same tables and patterns as the real data, trained and compared 5 models on it, and validated the best one on the 38 real batches. The mock-up data is used only for training; all analysis of past performance uses the real data.
5. **Dashboard.** I built a Power BI report with a Home page and 5 dashboards: Executive Overview, Root Cause Analysis, Operators & Products, Forecast (next 30 days) and Batch Detail.

## Repository Structure

```
project/
├── data/            raw, split, clean, mock and forecast outputs
├── notebooks/       01 exploratory analysis · 02 baseline forecast · 03 ML forecast
├── scripts/         data preparation, forecasting and SQL builders (01–07)
├── sql/             SQL Server scripts, run in order (01–10)
├── reports/figures/ charts used in the analysis and report
├── powerbi/         Power BI project (.pbip)
├── presentation/    final presentation (15 and 8 slides)
├── docs/            project explanation and summary
├── infographic/     one-page infographic
├── brand/           logo and design assets
└── plan/            project plan
```

## How to Run

### 1. Python

```bash
cd project
pip install -r requirements.txt
python scripts/01_split_data.py         # Excel -> 6 CSVs in data/split
jupyter nbconvert --to notebook --execute --inplace scripts/02_clean_data.ipynb  # clean CSVs in data/clean
python scripts/03_build_sql_inserts.py  # rebuilds sql/03_insert_data.sql
python scripts/04_forecast.py           # baseline next-day forecast + sql/07_forecast_table.sql
python scripts/05_generate_mock_data.py # 3 months of mock-up history in data/mock
python scripts/06_ml_forecast.py        # ML forecast: tomorrow + next 30 days in data/forecast_ml
python scripts/07_build_ml_sql.py       # rebuilds sql/08_mock_data.sql and sql/09_ml_forecast_tables.sql
```

The cleaning step is a notebook, so it can also be opened in Jupyter or VS Code and run with *Run All*. The analysis notebooks are in `project/notebooks`.

### 2. SQL Server

In SSMS, connect to `localhost` and run the files in `project/sql` in order:

| Script | Purpose |
|--------|---------|
| `01_create_database.sql` | Creates the `ManufacturingDowntime` database |
| `02_create_tables.sql` | Creates the 6 star schema tables |
| `03_insert_data.sql` | Loads the clean data |
| `04_create_relationships.sql` | Adds the one-to-many relationships |
| `05_check_data.sql` | Checks row counts, totals and relationships |
| `06_analysis_questions.sql` | Answers the analysis questions |
| `07_forecast_table.sql` | Loads the baseline next-day forecast |
| `08_mock_data.sql` | Creates the `mock` schema and loads the mock-up history |
| `09_ml_forecast_tables.sql` | Loads the ML results: model comparison, next-day and 30-day forecasts |
| `10_mock_and_ml_questions.sql` | Validates the mock-up data and answers the forecasting questions |

### 3. Power BI

Open `project/powerbi/ManufacturingDowntime.pbip` in Power BI Desktop and select *Refresh* (server `localhost`, database `ManufacturingDowntime`).
