from datetime import date, timedelta
from pathlib import Path
from hashlib import sha256
import json
import sqlite3
from contextlib import closing
import sys

ROOT = Path(__file__).resolve().parents[1]
HOME = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else ROOT
DB = HOME / "data" / "formulacost.db"


def build_id():
    """Различаем старый сервер и другие локальные копии с отдельной базой."""
    digest = sha256(str(ROOT).casefold().encode("utf-8"))
    files = [
        ROOT / "start.py",
        *(ROOT / "backend").glob("*.py"),
        *(ROOT / "frontend").glob("*.js"),
        ROOT / "frontend" / "index.html",
        ROOT / "frontend" / "app.css",
    ]
    for path in sorted(files):
        digest.update(path.read_bytes())
    return digest.hexdigest()[:20]


def sample():
    today = date.today()
    # Учебный пример. Все значения, включая условия закупки, вымышлены.
    materials = []
    for i, (name, group, price, stock, days, series) in enumerate(
        [
            (
                "Овсяные хлопья",
                "Злаки",
                110,
                18,
                90,
                [94, 97, 96, 101, 100, 103, 106, 104, 108, 107, 109, 110],
            ),
            (
                "Изюм",
                "Сухофрукты",
                320,
                6,
                45,
                [290, 300, 295, 304, 310, 307, 315, 310, 309, 320, 318, 320],
            ),
            (
                "Мёд",
                "Подсластители",
                440,
                5,
                270,
                [410, 405, 412, 415, 418, 423, 421, 416, 431, 435, 430, 440],
            ),
            ("Миндаль", "Орехи", 980, 4, 21, [900, 920, 930, 910, 940, 925, 937, 960, 952, 970, 966, 980]),
        ],
        1,
    ):
        history = [[str(today - timedelta(days=(11 - j) * 7)), value] for j, value in enumerate(series)]
        materials.append(
            dict(
                id=i,
                name=name,
                group=group,
                price=price,
                stock=stock,
                expiry=str(today + timedelta(days=days)),
                unit="кг",
                history=history,
            )
        )
    suppliers = [
        dict(id=i, name=f"Поставщик {letter}", delivery=fee)
        for i, (letter, fee) in enumerate([("А", 340), ("Б", 1150), ("В", 160)], 1)
    ]
    offers = [
        dict(id=i, item=m, supplier=s, price=p, pack=b, minimum=q, limit=cap, preferred=manual)
        for i, (m, s, p, b, q, cap, manual) in enumerate(
            [
                (1, 1, 110, 10, 20, 1500, True),
                (2, 1, 320, 5, 10, 500, True),
                (3, 1, 440, 4, 8, 500, True),
                (4, 1, 980, 2, 4, 300, True),
                (1, 2, 89, 25, 100, 1200, False),
                (2, 2, 259, 20, 100, 600, False),
                (3, 2, 399, 10, 60, 400, False),
                (4, 2, 855, 10, 50, 350, False),
                (1, 3, 118, 1, 1, 90, False),
                (2, 3, 350, 0.5, 1, 60, False),
                (3, 3, 465, 0.5, 1, 60, False),
                (4, 3, 1040, 0.25, 0.5, 60, False),
            ],
            1,
        )
    ]
    return dict(
        products=[
            dict(
                id=1,
                name="Овсяный батончик",
                price=59,
                packaging=3.2,
                recipe={"1": 25, "2": 8, "3": 7, "4": 5},
            )
        ],
        items=materials,
        suppliers=suppliers,
        offers=offers,
        active=1,
        volume=10000,
        budget=0,
        demo=True,
        expenses=dict(
            salary=48000,
            rent=18000,
            energy=0.9,
            logistics=8500,
            tax=4,
            marketing=7500,
            commission=8,
            loss=3,
            other=4200,
        ),
    )


def connect():
    DB.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(DB, timeout=10)
    schema = conn.execute("pragma user_version").fetchone()[0]
    if schema > 2:
        conn.close()
        raise ValueError("Эта база создана более новой версией FormulaCost.")
    conn.execute("CREATE TABLE IF NOT EXISTS project (version INTEGER PRIMARY KEY, body TEXT NOT NULL)")
    if not conn.execute("SELECT 1 FROM project LIMIT 1").fetchone():
        conn.execute("INSERT OR IGNORE INTO project VALUES (1, ?)", (json.dumps(sample()),))
        conn.commit()
    try:
        if schema < 2:
            snapshot(conn, "before-v2")
            conn.execute("pragma user_version=2")
        snapshot(conn, str(date.today()))
    except Exception:
        conn.close()
        raise
    return conn


def snapshot(conn, stamp):
    """Проверяем резервную копию перед атомарной публикацией файла."""
    import tempfile

    folder = DB.parent / "backups"
    folder.mkdir(exist_ok=True)
    target = folder / f"{DB.stem}-{stamp}.sqlite"
    if target.exists():
        return
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
        path = Path(tmp.name)
    try:
        with closing(sqlite3.connect(path)) as copy:
            conn.backup(copy)
            if copy.execute("pragma integrity_check").fetchone() != ("ok",):
                raise ValueError("Нарушена целостность копии.")
            read(copy)
        if not target.exists():
            path.replace(target)
    finally:
        path.unlink(missing_ok=True)


def versions():
    with closing(connect()) as conn:
        return [v for (v,) in conn.execute("select version from project order by version desc")]


def historical(version):
    with closing(connect()) as conn:
        row = conn.execute("select body from project where version=?", (version,)).fetchone()
        if not row:
            raise ValueError("Версия уже недоступна.")
        return json.loads(row[0])


def read(conn):
    version, body = conn.execute(
        "SELECT version,body FROM project ORDER BY version DESC LIMIT 1"
    ).fetchone()
    return {"version": version, "data": json.loads(body)}


def save(conn, version, data):
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        if read(conn)["version"] != version:
            raise ValueError("Данные изменились в другом окне. Обновите данные (F5).")
        conn.execute(
            "INSERT INTO project VALUES (?,?)", (version + 1, json.dumps(data, ensure_ascii=False))
        )
        conn.execute("DELETE FROM project WHERE version <= ?", (version - 30,))
    return read(conn)
