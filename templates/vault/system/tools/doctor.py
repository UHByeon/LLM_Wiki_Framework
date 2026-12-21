from __future__ import annotations

import json
import shutil
import sqlite3


def check_fts5() -> dict[str, str | bool]:
    result = {"version": sqlite3.sqlite_version, "fts5": False}
    try:
        with sqlite3.connect(":memory:") as database:
            database.execute("CREATE VIRTUAL TABLE fts_probe USING fts5(body)")
            database.execute("INSERT INTO fts_probe VALUES (?)", ("wikiprobe",))
            result["fts5"] = database.execute(
                "SELECT count(*) FROM fts_probe WHERE fts_probe MATCH ?",
                ("wikiprobe",),
            ).fetchone()[0] == 1
    except sqlite3.Error as error:
        result["reason"] = str(error)
    return result


def main() -> None:
    executable_names = ("git", "rg", "sqlite3", "node", "npm", "uv", "qmd", "graphify")
    report = {
        "python_sqlite": check_fts5(),
        "executables": {name: shutil.which(name) for name in executable_names},
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
