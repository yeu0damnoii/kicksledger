# KicksLedger

A web app for a basketball sneaker resale shop. Track stock, record sales, see profit on a dashboard, and ask questions about the numbers in plain English or Vietnamese.

## Run locally (macOS)

Needs [Homebrew](https://brew.sh) and Python 3.

Start PostgreSQL 17 and create the database:

```bash
brew install postgresql@17
brew services start postgresql@17
echo 'export PATH="/opt/homebrew/opt/postgresql@17/bin:$PATH"' >> ~/.zprofile
source ~/.zprofile
createdb kicksledger
```

Create a virtual environment and install the packages:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Build the database from scratch (drop, create, schema, demo data):

```bash
./scripts/reset_db.sh
```

The demo data is fake, made with Faker and a fixed random seed. It holds no real customer data.

Run the dashboard queries (profit by month and brand, best sellers, stale stock, running profit):

```bash
psql -d kicksledger -f db/queries.sql
```

Create a user to log in with (you type the password at a prompt; run this again after every reset):

```bash
.venv/bin/python scripts/create_user.py huy
```

Start the app, then open http://127.0.0.1:8000 (API docs at /docs):

```bash
cp .env.example .env
uvicorn app.main:app --reload
```

Run the tests (they build their own `kicksledger_test` database):

```bash
pytest
```

## License

[MIT](LICENSE)
