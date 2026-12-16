"""SpendWise app entry point.

Run with either:
    python app.py
or:
    uvicorn app:app --reload

Then open http://127.0.0.1:8000
"""

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from helpers import BASE_DIR
from routers import auth, dashboard, expenses, income, pages

app = FastAPI(title="SpendWise")

app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

app.include_router(pages.router)
app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(expenses.router)
app.include_router(income.router)


if __name__ == "__main__":
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=True)
