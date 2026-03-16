import argparse
import sqlite3
import sys
import time
import random
from pathlib import Path
import networkx as nx

DB_PATH = Path("tasks.db")

def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY,
            name TEXT UNIQUE NOT NULL,
            est_minutes INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS dependencies (
            task_id INTEGER,
            dep_id INTEGER,
            FOREIGN KEY(task_id) REFERENCES tasks(id) ON DELETE CASCADE,
            FOREIGN KEY(dep_id) REFERENCES tasks(id) ON DELETE CASCADE,
            PRIMARY KEY(task_id, dep_id)
        );
    """)
    conn.commit()
    return conn

def get_task_id(conn, name):
    row = conn.execute("SELECT id FROM tasks WHERE name = ?", (name,)).fetchone()
    return row[0] if row else None

def add_task(conn, name, est, deps):
    cursor = conn.cursor()
    try:
        cursor.execute("INSERT INTO tasks (name, est_minutes) VALUES (?, ?)", (name, est))
        task_id = cursor.lastrowid
        print(f"✅ Added: {name}")
    except sqlite3.IntegrityError:
        print(f"⚠️  '{name}' already exists")
        task_id = get_task_id(conn, name)

    for dep_name in deps:
        dep_id = get_task_id(conn, dep_name)
        if not dep_id:
            print(f"❌ Dependency '{dep_name}' not found — add it first")
            return
        try:
            cursor.execute("INSERT INTO dependencies (task_id, dep_id) VALUES (?, ?)", (task_id, dep_id))
        except sqlite3.IntegrityError:
            pass  # already linked
    conn.commit()

def list_tasks(conn):
    rows = conn.execute("SELECT id, name, est_minutes FROM tasks").fetchall()
    if not rows:
        print("No tasks yet.")
        return
    print("📋 Tasks:")
    for tid, name, est in rows:
        deps = [row[0] for row in conn.execute("""
            SELECT t.name FROM dependencies d
            JOIN tasks t ON d.dep_id = t.id
            WHERE d.task_id = ?
        """, (tid,))]
        print(f"  • {name} ({est} min) → depends on: {', '.join(deps) if deps else 'nothing'}")

def run_schedule(conn, simulate=True):
    cursor = conn.cursor()
    G = nx.DiGraph()

    # Load tasks
    task_map = {}
    for tid, name, est in cursor.execute("SELECT id, name, est_minutes FROM tasks"):
        G.add_node(name)
        task_map[name] = est

    # Load dependencies
    for task_id, dep_id in cursor.execute("SELECT task_id, dep_id FROM dependencies"):
        task_name = cursor.execute("SELECT name FROM tasks WHERE id=?", (task_id,)).fetchone()[0]
        dep_name  = cursor.execute("SELECT name FROM tasks WHERE id=?", (dep_id,)).fetchone()[0]
        G.add_edge(dep_name, task_name)   # dep must finish before task

    if not nx.is_directed_acyclic_graph(G):
        print("❌ CYCLE DETECTED! Impossible schedule.")
        return

    order = list(nx.topological_sort(G))
    print("🚀 Running schedule...\n")
    total = 0
    for task in order:
        est = task_map.get(task, 0)
        print(f"▶️  {task} ({est} min)")
        if simulate:
            time.sleep(est / 6 if est else 0.3)   # fast simulation
            total += int(est * random.uniform(0.9, 1.1))
        else:
            total += est
        print(f"✅ {task}\n")
    print(f"🎉 All done in ~{total} minutes!")

def delete_task(conn, name):
    tid = get_task_id(conn, name)
    if not tid:
        print(f"❌ '{name}' not found")
        return
    conn.execute("DELETE FROM tasks WHERE id=?", (tid,))
    conn.commit()
    print(f"🗑️  Deleted: {name}")

def reset_db(conn):
    if input("Delete EVERYTHING? (y/N): ").lower() != "y":
        return
    conn.execute("DELETE FROM tasks")
    conn.execute("DELETE FROM dependencies")
    conn.commit()
    print("🗑️  Database wiped.")

def main():
    conn = init_db()
    parser = argparse.ArgumentParser(description="Task Scheduler CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    # add
    p = sub.add_parser("add")
    p.add_argument("name")
    p.add_argument("--est", type=int, default=0)
    p.add_argument("--dep", action="append", default=[])

    # list / run / delete / reset
    sub.add_parser("list")
    r = sub.add_parser("run")
    r.add_argument("--real", action="store_true", help="No simulation")
    d = sub.add_parser("delete")
    d.add_argument("name")
    sub.add_parser("reset")

    args = parser.parse_args()

    if args.cmd == "add":
        add_task(conn, args.name, args.est, args.dep)
    elif args.cmd == "list":
        list_tasks(conn)
    elif args.cmd == "run":
        run_schedule(conn, simulate=not args.real)
    elif args.cmd == "delete":
        delete_task(conn, args.name)
    elif args.cmd == "reset":
        reset_db(conn)

    conn.close()

if __name__ == "__main__":
    main()