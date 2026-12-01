# Manufacturing Downtime

> **"Why does the plant stop, and when might it stop again?"**

## Project Description

Unplanned downtime is one of the most costly problems in manufacturing. Every hour a production line stands still means lost output, idle resources, and missed delivery targets.

This project is an end-to-end data analytics project that analyzes historical manufacturing and downtime data to uncover **why production lines stop**, and forecasts the **expected downtime for the next day of operation**. Based on that forecast, it estimates the **number of production batches** the plant can deliver, giving management a realistic, data-driven view of the next day's production capacity.

The project goes beyond reporting past stoppages: its key outcome is a forward-looking forecast of next-day downtime and the expected batch output that follows from it.

The work is built with **SQL** and **Python** (pandas, scikit-learn, Matplotlib), and the insights are presented in an interactive **Power BI** dashboard.

## Project Roadmap

| Phase | Objective | Tools | Deliverables |
|:-----:|-----------|-------|--------------|
| **1. Data Modeling & Preprocessing** | Build a data model, then clean and preprocess the data. | SQL, Python (pandas, Matplotlib) | Cleaned dataset ready for analysis · Data preprocessing notebook |
| **2. Exploratory Analysis** | Define all possible analysis questions that can be deduced from the dataset and are of interest to the organization's decision makers. | SQL, Python (pandas, Matplotlib) | Set of analysis questions answerable via the dataset |
| **3. Forecasting** | Define and answer forecasting questions using the trends in the dataset, including the prediction of next-day downtime and, accordingly, the number of batches to be produced. | Python (scikit-learn, pandas, Matplotlib) | Visualization plots answering the forecasting questions |
| **4. Dashboard & Reporting** | Build a dashboard that visualizes the answers to all questions, and prepare a report and presentation covering data analysis, model development, and deployment. | SQL, Python (pandas, Matplotlib), Power BI | Power BI dashboard · Final report and presentation |

## How to Run

**1. Python (split and clean the data)**

```bash
cd project
pip install -r requirements.txt
python scripts/01_split_data.py         # Excel -> 6 CSVs in data/split
jupyter nbconvert --to notebook --execute --inplace scripts/02_clean_data.ipynb  # cleaned CSVs in data/clean
python scripts/03_build_sql_inserts.py  # rebuilds sql/03_insert_data.sql
python scripts/04_forecast.py           # baseline next-day forecast + sql/07_forecast_table.sql
python scripts/05_generate_mock_data.py # 3 months of mock-up history in data/mock (same 6 tables)
python scripts/06_ml_forecast.py        # ML forecast: tomorrow + next 30 days in data/forecast_ml
python scripts/07_build_ml_sql.py       # rebuilds sql/08_mock_data.sql and sql/09_ml_forecast_tables.sql
```

The cleaning step is a notebook, so it can also be opened in Jupyter or VS Code and run with *Run All*.

Notebooks (open from `project/notebooks`): `01_exploratory_analysis.ipynb` (charts and analysis), `02_forecast.ipynb` (baseline forecast from the real data) and `03_ml_forecast.ipynb` (mock-up data, machine learning models and the forecast for tomorrow and the next 30 days).

**Why mock-up data?** The real data has only 38 batches over 5 production days, which is too little to train a machine learning model. `05_generate_mock_data.py` simulates 3 months of earlier history (1 Jun - 28 Aug 2024) with the same tables and the same patterns as the real data. The models are trained on the first 2 months, tested on the last 4 weeks, and checked again on the 38 real batches. The mock-up data is used only to train the forecast; all analysis of past performance uses the real data.

**2. SQL Server (in SSMS, connected to `localhost`)**

Open and execute the files in `project/sql` in order:

| Script | What it does |
|--------|--------------|
| `01_create_database.sql` | Creates the `ManufacturingDowntime` database |
| `02_create_tables.sql` | Creates the 6 star schema tables |
| `03_insert_data.sql` | Loads the clean data |
| `04_create_relationships.sql` | Adds the one-to-many relationships |
| `05_check_data.sql` | Checks row counts, totals and relationships |
| `06_analysis_questions.sql` | Answers the analysis questions |
| `07_forecast_table.sql` | Loads the baseline next-day forecast table |
| `08_mock_data.sql` | Creates the `mock` schema and loads the 3-month mock-up history |
| `09_ml_forecast_tables.sql` | Loads the ML results: model comparison, tomorrow's forecast and the next 30 days |
| `10_mock_and_ml_questions.sql` | Checks the mock-up data against the real data and answers the forecasting questions |

**3. Power BI**

Open `project/powerbi/ManufacturingDowntime.pbip` in Power BI Desktop, then select *Refresh* (connects to `localhost`, database `ManufacturingDowntime`). The report has a Home page and 5 dashboards: Executive Overview, Root Cause Analysis, Operators & Products, Forecast (next 30 days) and Batch Detail.
