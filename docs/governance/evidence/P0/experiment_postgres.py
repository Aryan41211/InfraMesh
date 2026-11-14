"""P0 feasibility experiment: PostgreSQL connectivity (PostGIS not yet confirmed).

Tests whether a local PostgreSQL server is reachable via psycopg2.
Does NOT modify any database or install extensions.
"""
import psycopg2

hosts = [("localhost", 5432), ("localhost", 5433), ("127.0.0.1", 5432)]
for host, port in hosts:
    try:
        conn = psycopg2.connect(host=host, port=port, user="postgres", dbname="postgres", connect_timeout=3)
        cur = conn.cursor()
        cur.execute("SELECT version();")
        print(f"PostgreSQL reachable at {host}:{port}: {cur.fetchone()[0]}")
        cur.execute("SELECT name FROM pg_available_extensions WHERE name ILIKE 'postgis%';")
        rows = cur.fetchall()
        print("  postgis extensions available:", [r[0] for r in rows])
        cur.close()
        conn.close()
    except Exception as e:
        print(f"PostgreSQL {host}:{port} NOT reachable: {type(e).__name__}: {e}")

print("POSTGRESQL CONNECTIVITY CHECK COMPLETE")
