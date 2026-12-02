"""A small SQLite-backed wallet API."""

from contextlib import asynccontextmanager

from typing import Annotated

from fastapi import FastAPI, Header, HTTPException, status, Depends
from pydantic import BaseModel, ConfigDict, Field

from . import service
from .db import connect, init_db

from fastapi.responses import JSONResponse


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Wallet Service", version="1.0.0", lifespan=lifespan)


def get_conn():
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()
        
        
class AccountIn(BaseModel):
    owner: str = Field(min_length=1)


class DepositIn(BaseModel):
    amount: int = Field(gt=0, description="Amount in paise")

class AccountOut(BaseModel):
    id: int
    owner: str      # was int
    balance: int
    
class TransferIn(BaseModel):
    from_account: int
    to_account: int
    amount: int = Field(gt=0, description="Amount in paise")


@app.post("/accounts", status_code=status.HTTP_201_CREATED)
def create_account(body: AccountIn, conn=Depends(get_conn)):
   return service.create_account(conn, body.owner)


@app.post("/accounts/{account_id}/deposits")
def deposit(
    account_id: int,
    body: DepositIn,
    idempotency_key: str | None = Header(default=None),
    conn=Depends(get_conn),
):
    return service.deposit(conn, account_id, body.amount, idempotency_key)



@app.get("/accounts/{account_id}")
def read_account(account_id: int, conn=Depends(get_conn)):
    return service.get_account(conn, account_id)


@app.post("/transfers")
def transfer(
    body: TransferIn,
    idempotency_key: str | None = Header(default=None),
    conn=Depends(get_conn),
):
    return service.transfer(
        conn, body.from_account, body.to_account, body.amount, idempotency_key
    )
    
    
@app.exception_handler(service.NotFound)
async def not_found(_, exc):
    return JSONResponse(status_code=404, content={"detail": "account not found"})

@app.exception_handler(service.InsufficientFunds)
async def insufficient(_, exc):
    return JSONResponse(status_code=409, content={"detail": "insufficient funds"})

@app.exception_handler(service.InvalidRequest)
async def invalid(_, exc):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.exception_handler(service.IdempotencyConflict)
async def idem_conflict(_, exc):
    return JSONResponse(
        status_code=409,
        content={"detail": "Idempotency-Key reused with a different request"},
    )