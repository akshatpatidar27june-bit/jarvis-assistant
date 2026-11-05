from shilex.storage.database import Database, available_migrations


def test_migrations_numbered_uniquely():
    versions = [v for v, _, _ in available_migrations()]
    assert versions == sorted(set(versions)) and versions[0] == 1


async def test_open_migrate_and_query(tmp_path):
    db = Database(tmp_path / "x.db")
    db.open()
    try:
        await db.execute("INSERT INTO app_meta(key, value) VALUES (?, ?)", ("k", "v"))
        row = await db.fetch_one("SELECT value FROM app_meta WHERE key = ?", ("k",))
        assert row["value"] == "v"
        tables = {r["name"] for r in await db.fetch_all("SELECT name FROM sqlite_master")}
        assert {"tasks", "task_steps", "confirmations", "audit_log"} <= tables
    finally:
        db.close()


def test_reopen_is_idempotent(tmp_path):
    for _ in range(2):
        db = Database(tmp_path / "x.db")
        db.open()
        n = db.run_sync(lambda c: c.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0])
        assert n == len(available_migrations())
        db.close()


def test_split_sql_keeps_trigger_bodies():
    from shilex.storage.database import _split_sql

    script = """-- comment
CREATE TABLE a (x TEXT);
CREATE TRIGGER t AFTER INSERT ON a BEGIN
    INSERT INTO a VALUES ('x;y');
    DELETE FROM a WHERE x = '';
END;
"""
    parts = _split_sql(script)
    assert len(parts) == 2 and parts[1].endswith("END")
