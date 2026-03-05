Here's the full README content:

---

# ETL Pipeline — Data Engineer Technical Test

A production-grade ETL pipeline built with Python 3.11, SQLAlchemy, and PostgreSQL.
Supports ingestion from CSV and JSON sources with data cleaning, PII masking, and logging.

---

## Project Structure

```
etl_pipeline/
├── data/
│   ├── test.csv              # Source CSV file (add before running)
│   └── test.json             # Source JSON file (add before running)
├── etl/
│   ├── extractors/
│   │   ├── base_extractor.py  # Abstract base class (extend for new sources)
│   │   ├── csv_extractor.py
│   │   └── json_extractor.py
│   ├── transformers/
│   │   ├── base_transformer.py # Abstract base class (extend for new logic)
│   │   ├── csv_transformer.py
│   │   └── json_transformer.py
│   ├── loaders/
│   │   ├── base_loader.py      # Abstract base class (extend for new destinations)
│   │   └── postgres_loader.py
│   └── utils/
│       ├── logger.py
│       └── pii_masker.py
├── tests/
│   ├── test_csv_transformer.py
│   └── test_json_transformer.py
├── notebooks/
│   └── etl_demo.ipynb          # Full pipeline execution with outputs
├── logs/                       # Auto-created at runtime
├── main.py                     # Pipeline entry point
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
└── .env
```

---

## Database Tables

### From CSV: test

| Column | Type | Notes |
|---|---|---|
| id | INTEGER PK | Unique identifier, duplicates dropped |
| name | TEXT | SHA-256 masked |
| address | TEXT | SHA-256 masked |
| color | VARCHAR | |
| created_at | TIMESTAMP | Parsed from mixed date formats |
| last_login | TIMESTAMP | Converted from Unix epoch |
| is_claimed | BOOLEAN | Normalized from messy strings |
| paid_amount | NUMERIC(12,2) | 2 decimal places |

### From JSON: users, telephone_numbers, jobs_history

| Relationship | Detail |
|---|---|
| telephone_numbers.user_id | FK to users.user_id ON DELETE CASCADE |
| jobs_history.user_id | FK to users.user_id ON DELETE CASCADE |

---

## How to Run

### Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) installed and running
- Python 3.11
- Jupyter Notebook

### Step 1 — Clone the repository

```bash
git clone https://github.com/usamazaidnasir/etl-pipeline.git
cd etl-pipeline
```

### Step 2 — Add your data files

Place the provided files into the data folder:

```
etl-pipeline/
  data/
    test.csv
    test.json
```

### Step 3 — Start the PostgreSQL database

```bash
docker-compose up -d postgres
```

This starts a PostgreSQL 15 container in the background at localhost:5432.

Verify it is running:

```bash
docker ps
```

You should see etl_postgres with status Up.

### Step 4 — Install Python dependencies

```bash
pip install -r requirements.txt
pip install jupyter
```

### Step 5 — Run the pipeline via Jupyter Notebook

```bash
jupyter notebook notebooks/etl_demo.ipynb
```

Open the notebook and run all cells. The notebook will:
1. Connect to the PostgreSQL container at localhost:5432
2. Extract data from both CSV and JSON files
3. Transform and clean all data
4. Load everything into PostgreSQL with output shown at each step

### Step 6 — Verify the data was loaded

The notebook includes a verification cell that queries row counts for all tables. You can also connect directly:

```bash
docker exec -it etl_postgres psql -U etl_user -d etl_db
```

```sql
SELECT COUNT(*) FROM test;
SELECT COUNT(*) FROM users;
SELECT COUNT(*) FROM telephone_numbers;
SELECT COUNT(*) FROM jobs_history;

SELECT * FROM test LIMIT 5;

SELECT u.user_id, t.phone_number
FROM users u
JOIN telephone_numbers t ON u.user_id = t.user_id
LIMIT 5;
```

### Tear down

```bash
docker-compose down -v
```

---

## Running Unit Tests

```bash
pytest tests/ -v

pytest tests/ -v --cov=etl --cov-report=term-missing
```

---

## PII Masking Strategy

Personally Identifiable Information is masked before loading into the database.

| Method | Fields |
|---|---|
| SHA-256 hash | CSV: name, address |
| SHA-256 hash | JSON: name, address, username, password, national_id, car_license_plate, phone_number |
| Year-only date masking | JSON: dob — 1990-05-14 becomes 1990-01-01, preserves DATE type while hiding exact birthday |

SHA-256 hashing is consistent so the same input always produces the same hash, keeping hashed foreign keys joinable across tables.

---

## Extending the Pipeline

### Add a new data source

```python
from etl.extractors.base_extractor import BaseExtractor

class APIExtractor(BaseExtractor):
    def extract(self):
        # fetch from API, return DataFrame or list of dicts
        pass
```

### Add a new destination

```python
from etl.loaders.base_loader import BaseLoader

class S3Loader(BaseLoader):
    def load(self, tables: dict):
        # write DataFrames to S3 as parquet
        pass
```

---

## Expected Output

After running the notebook you will see logs similar to:

```
INFO | [PostgreSQLLoader] Connection test: OK
INFO | SCENARIO 1: CSV Pipeline starting...
INFO | [CSVExtractor]    Extracted rows from: data/test.csv
INFO | [CSVTransformer]  Complete -> clean rows ready
INFO | [PostgreSQLLoader] Loaded rows -> test
INFO | SCENARIO 2: JSON Pipeline starting...
INFO | [JSONExtractor]   Extracted records from: data/test.json
INFO | [JSONTransformer] Done -> users, telephone_numbers, jobs_history
INFO | [PostgreSQLLoader] Loaded rows -> users
INFO | [PostgreSQLLoader] Loaded rows -> telephone_numbers
INFO | [PostgreSQLLoader] Loaded rows -> jobs_history
INFO | STATUS: SUCCESS - All data loaded into PostgreSQL
```