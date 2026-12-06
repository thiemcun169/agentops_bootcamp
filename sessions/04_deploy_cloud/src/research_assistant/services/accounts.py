"""Accounts and daily run quotas. Same two flavours as the session store: memory (tests, `fastapi dev`) and Postgres.

Quotas live in the database, not in the process: Cloud Run runs up to MAX instances and starts new ones after scaling
to zero, so a counter in memory would be split across instances and reset on every cold start.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from psycopg_pool import AsyncConnectionPool


@dataclass
class Account:
    user_id: str
    name: str
    password_hash: str


def today() -> date:
    return datetime.now(timezone.utc).date()  # quotas reset at 00:00 UTC


def seconds_to_reset() -> int:
    now = datetime.now(timezone.utc)
    return int((datetime.combine(now.date() + timedelta(days=1), datetime.min.time(), timezone.utc) - now).total_seconds())


class MemoryAccounts:
    def __init__(self) -> None:
        self._users: dict[str, Account] = {}
        self._runs: dict[tuple[date, str], int] = {}

    async def setup(self) -> None:
        pass

    async def count(self) -> int:
        return len(self._users)

    async def create(self, account: Account) -> bool:
        if account.user_id in self._users:
            return False
        self._users[account.user_id] = account
        return True

    async def get(self, user_id: str) -> Account | None:
        return self._users.get(user_id)

    async def runs_today(self, user_id: str) -> int:
        return self._runs.get((today(), user_id), 0)

    async def take_run(self, user_id: str, per_user: int, per_day: int) -> str | None:
        """Count one run. None if allowed; "user" or "day" if that limit is reached (nothing is counted then)."""
        key = (today(), user_id)
        if self._runs.get(key, 0) >= per_user:
            return "user"
        if sum(n for (d, _), n in self._runs.items() if d == key[0]) >= per_day:
            return "day"
        self._runs[key] = self._runs.get(key, 0) + 1
        return None


class PostgresAccounts:
    """Two tables next to the checkpointer's: accounts, and one row of run counts per user and day."""

    def __init__(self, pool: AsyncConnectionPool) -> None:
        self.pool = pool

    async def setup(self) -> None:
        async with self.pool.connection() as conn:
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS accounts (
                    user_id        text PRIMARY KEY,
                    name           text NOT NULL,
                    password_hash  text NOT NULL,
                    created_at     timestamptz NOT NULL DEFAULT now()
                )""")
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS run_counts (
                    day      date NOT NULL,
                    user_id  text NOT NULL,
                    runs     integer NOT NULL,
                    PRIMARY KEY (day, user_id)
                )""")

    async def count(self) -> int:
        async with self.pool.connection() as conn:
            return (await (await conn.execute("SELECT count(*) AS n FROM accounts")).fetchone())["n"]

    async def create(self, account: Account) -> bool:
        async with self.pool.connection() as conn:
            cur = await conn.execute("INSERT INTO accounts (user_id, name, password_hash) VALUES (%s, %s, %s) "
                                     "ON CONFLICT (user_id) DO NOTHING", (account.user_id, account.name,
                                                                          account.password_hash))
            return cur.rowcount == 1

    async def get(self, user_id: str) -> Account | None:
        async with self.pool.connection() as conn:
            row = await (await conn.execute("SELECT user_id, name, password_hash FROM accounts WHERE user_id = %s",
                                            (user_id,))).fetchone()
        return Account(**row) if row else None

    async def runs_today(self, user_id: str) -> int:
        async with self.pool.connection() as conn:
            row = await (await conn.execute("SELECT runs FROM run_counts WHERE day = %s AND user_id = %s",
                                            (today(), user_id))).fetchone()
        return row["runs"] if row else 0

    async def take_run(self, user_id: str, per_user: int, per_day: int) -> str | None:
        """Increment first, check after, undo if over: two instances cannot both take the last run."""
        day = today()
        async with self.pool.connection() as conn, conn.transaction():
            runs = (await (await conn.execute(
                "INSERT INTO run_counts (day, user_id, runs) VALUES (%s, %s, 1) "
                "ON CONFLICT (day, user_id) DO UPDATE SET runs = run_counts.runs + 1 RETURNING runs",
                (day, user_id))).fetchone())["runs"]
            total = (await (await conn.execute("SELECT sum(runs) AS n FROM run_counts WHERE day = %s",
                                               (day,))).fetchone())["n"]
            over = "user" if runs > per_user else "day" if total > per_day else None
            if over:
                await conn.execute("UPDATE run_counts SET runs = runs - 1 WHERE day = %s AND user_id = %s",
                                   (day, user_id))
        return over


Accounts = MemoryAccounts | PostgresAccounts
