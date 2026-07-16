# SciPy optimization backend

Install and run:

```powershell
py -3 -m venv .venv
.venv\Scripts\python -m pip install -r backend\requirements.txt
.venv\Scripts\python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

The frontend API route forwards calculations to this service. A fixed random
seed of 42 makes repeated runs reproducible. Change `randomSeed` in the request
only when a different repeatable run is required.

