# ETL Pipeline — Data Engineer Technical Test

A production-grade ETL pipeline built with Python 3.11, SQLAlchemy, and PostgreSQL.
Supports ingestion from CSV and JSON sources with data cleaning, PII masking, and logging.

---

## 📁 Project Structure

```
etl_pipeline/
├── data/
│   ├── test.csv              # Source CSV file
│   └── test.json             # Source JSON file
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
│   └── etl_demo.ipynb
├── logs/                       # Auto-created at runtime
├── main.py                     # Pipeline entry point
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
└── .env
```

---

## 🗄️ Database Tables

### From CSV → `test`
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PK | Unique identifier |
| name | TEXT | SHA-256 masked |
| address | TEXT | SHA-256 masked |
| color | VARCHAR | |
| created_at | TIMESTAMP | Parsed from mixed formats |
| last_login | TIMESTAMP | Converted from Unix epoch |
| is_claimed | BOOLEAN | Normalized from messy strings |
| paid_amount | NUMERIC(12,2) | 2 decimal places |

### From JSON → `users`, `telephone_numbers`, `jobs_history`
- `telephone_numbers.user_id` → FK to `users.user_id`
- `jobs_history.user_id` → FK to `users.user_id`
- All PII fields hashed with SHA-256

---

## 🚀 Option A: Run with Docker (Recommended)

### Prerequisites
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) installed and running

### Steps

```bash
# 1. Clone the repo
git clone https://github.com/YOUR_USERNAME/etl-pipeline.git
cd etl-pipeline

# 2. Run everything with one command
docker-compose up --build
```

This will:
1. Start a PostgreSQL 15 container (`etl_postgres`)
2. Wait for it to be healthy
3. Run the ETL pipeline (`etl_pipeline`) against both CSV and JSON files
4. Load all data into the database

### Verify the data was loaded

```bash
# Connect to the PostgreSQL container
docker exec -it etl_postgres psql -U etl_user -d etl_db

# Run queries
SELECT COUNT(*) FROM test;
SELECT COUNT(*) FROM users;
SELECT COUNT(*) FROM telephone_numbers;
SELECT COUNT(*) FROM jobs_history;

# Preview
SELECT * FROM test LIMIT 5;
SELECT u.user_id, t.phone_number FROM users u JOIN telephone_numbers t ON u.user_id = t.user_id LIMIT 5;
```

### Run only one scenario

```bash
docker-compose run etl_pipeline python main.py --scenario csv
docker-compose run etl_pipeline python main.py --scenario json
```

### Tear down

```bash
docker-compose down -v
```

---

## 🐍 Option B: Run Locally (without Docker)

### Prerequisites
- Python 3.11
- PostgreSQL running locally

### Steps

```bash
# 1. Clone and enter project
git clone https://github.com/YOUR_USERNAME/etl-pipeline.git
cd etl-pipeline

# 2. Create virtual environment
python3.11 -m venv venv
source venv/bin/activate      # Mac/Linux
venv\Scripts\activate         # Windows

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure database connection
cp .env.example .env
# Edit .env with your PostgreSQL credentials

# 5. Run the pipeline
python main.py               # Both scenarios
python main.py --scenario csv
python main.py --scenario json
```

---

## 🧪 Running Unit Tests

```bash
# From project root
pytest tests/ -v

# With coverage report
pytest tests/ -v --cov=etl --cov-report=term-missing
```

---

## 📓 Jupyter Notebook

```bash
# Install Jupyter if not already installed
pip install jupyter

# Launch
jupyter notebook notebooks/etl_demo.ipynb
```

---

## 🔒 PII Masking Strategy

Personally Identifiable Information is masked using **SHA-256 hashing**:
- Consistent: same input always produces the same hash
- Irreversible: original value cannot be recovered
- Join-safe: hashed foreign keys remain linkable

**Masked fields:**
- CSV: `name`, `address`
- JSON users: `name`, `dob`, `address`, `username`, `password`, `national_id`, `car_license_plate`
- JSON phones: `phone_number`

---

## 🔧 Extending the Pipeline

### Add a new data source (e.g. API)
```python
from etl.extractors.base_extractor import BaseExtractor

class APIExtractor(BaseExtractor):
    def extract(self):
        # Your API logic here
        pass
```

### Add a new destination (e.g. S3, BigQuery)
```python
from etl.loaders.base_loader import BaseLoader

class S3Loader(BaseLoader):
    def load(self, tables: dict):
        # Your S3 logic here
        pass
```

---

## 📋 Expected Output

After running, you should see logs like:
```
2024-01-15 10:00:01 | INFO     | etl_pipeline | Logging initialized.
2024-01-15 10:00:01 | INFO     | ...          | SCENARIO 1: CSV Pipeline
2024-01-15 10:00:01 | INFO     | CSVExtractor | Extracted 25 rows from data/test.csv
2024-01-15 10:00:01 | INFO     | CSVTransformer | Transformation complete. 25 rows ready.
2024-01-15 10:00:02 | INFO     | PostgreSQLLoader | Loaded 25 rows into 'test'
2024-01-15 10:00:02 | INFO     | ...          | SCENARIO 2: JSON Pipeline
2024-01-15 10:00:02 | INFO     | JSONExtractor | Extracted 30 records from data/test.json
2024-01-15 10:00:02 | INFO     | JSONTransformer | users: 30, phones: 97, jobs: 47
2024-01-15 10:00:03 | INFO     | PostgreSQLLoader | Loaded 30 rows into 'users'
2024-01-15 10:00:03 | INFO     | PostgreSQLLoader | Loaded 97 rows into 'telephone_numbers'
2024-01-15 10:00:03 | INFO     | PostgreSQLLoader | Loaded 47 rows into 'jobs_history'
2024-01-15 10:00:03 | INFO     | etl_pipeline | All pipelines completed successfully.
```
