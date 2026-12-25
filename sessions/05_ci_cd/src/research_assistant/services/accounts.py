"""Accounts, sign-in lockout and daily run quotas. Same two flavours as the session store: memory (tests,
`fastapi dev`) and Postgres.

Counters live in the database, not in the process: Cloud Run runs up to MAX instances and starts new ones after
scaling to zero, so a counter in memory would be split across instances and reset on every cold start.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from psycopg_pool import AsyncConnectionPool


@dataclass
class Account:
    user_id: str
    name: str
    password_hash: str
    token_version: int = 0  # copied into every token; sign-out increments it, so older tokens stop working


def now() -> datetime:
    return datetime.now(timezone.utc)


def today() -> date:
    return datetime.now(timezone.utc).date()  # quotas reset at 00:00 UTC


def seconds_to_reset() -> int:
    t = now()
    return int((datetime.combine(t.date() + timedelta(days=1), datetime.min.time(), timezone.utc) - t).total_seconds())


class MemoryAccounts:
    def __init__(self) -> None:
        self._users: dict[str, Account] = {}
        self._runs: dict[tuple[date, str], int] = {}
        self._failures: dict[str, tuple[int, datetime | None]] = {}  # username -> (failed sign-ins, locked until)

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

    async def revoke_tokens(self, user_id: str) -> None:
        self._users[user_id].token_version += 1

    async def locked_for(self, username: str) -> int:
        _, until = self._failures.get(username, (0, None))
        return max(0, int((until - now()).total_seconds())) if until else 0

    async def sign_in_failed(self, username: str, max_failures: int, lock_minutes: int) -> None:
        failures = self._failures.get(username, (0, None))[0] + 1
        self._failures[username] = ((0, now() + timedelta(minutes=lock_minutes)) if failures >= max_failures
                                    else (failures, None))

    async def sign_in_succeeded(self, username: str) -> None:
        self._failures.pop(username, None)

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
    """Three tables next to the checkpointer's: accounts, failed sign-ins per username, run counts per user and day."""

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
            # added after the first release: an ALTER keeps the accounts of a database created before
            await conn.execute("ALTER TABLE accounts ADD COLUMN IF NOT EXISTS token_version integer NOT NULL DEFAULT 0")
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS sign_in_failures (
                    username      text PRIMARY KEY,
                    failures      integer NOT NULL,
                    locked_until  timestamptz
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
            row = await (await conn.execute("SELECT user_id, name, password_hash, token_version FROM accounts "
                                            "WHERE user_id = %s", (user_id,))).fetchone()
        return Account(**row) if row else None

    async def revoke_tokens(self, user_id: str) -> None:
        async with self.pool.connection() as conn:
            await conn.execute("UPDATE accounts SET token_version = token_version + 1 WHERE user_id = %s", (user_id,))

    async def locked_for(self, username: str) -> int:
        """Seconds left on a lock, 0 if none. Keyed by the username typed, whether the account exists or not."""
        async with self.pool.connection() as conn:
            row = await (await conn.execute(
                "SELECT GREATEST(0, EXTRACT(EPOCH FROM locked_until - now()))::int AS s FROM sign_in_failures "
                "WHERE username = %s AND locked_until IS NOT NULL", (username,))).fetchone()
        return row["s"] if row else 0

    async def sign_in_failed(self, username: str, max_failures: int, lock_minutes: int) -> None:
        """Count one failure; at max_failures lock the username for lock_minutes and start counting again."""
        async with self.pool.connection() as conn:
            await conn.execute(
                "INSERT INTO sign_in_failures AS f (username, failures) VALUES (%(u)s, 1) "
                "ON CONFLICT (username) DO UPDATE SET failures = f.failures + 1", {"u": username})
            await conn.execute(
                "UPDATE sign_in_failures SET failures = 0, locked_until = now() + make_interval(mins => %(m)s) "
                "WHERE username = %(u)s AND failures >= %(n)s", {"u": username, "m": lock_minutes, "n": max_failures})

    async def sign_in_succeeded(self, username: str) -> None:
        async with self.pool.connection() as conn:
            await conn.execute("DELETE FROM sign_in_failures WHERE username = %s", (username,))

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
