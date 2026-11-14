"""P0 feasibility experiment: FastAPI integration test.

Verifies FastAPI app creation, routing, and TestClient behaviour.
No server is left running.
"""
from fastapi import FastAPI
from fastapi.testclient import TestClient

app = FastAPI(title="InfraMesh P0 smoke test")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/run")
def run(payload: dict):
    return {"received": payload, "ok": True}


client = TestClient(app)

# Test GET
resp = client.get("/health")
assert resp.status_code == 200
assert resp.json() == {"status": "ok"}

# Test POST
resp = client.post("/run", json={"scenario": "p0_smoke", "seed": 42})
assert resp.status_code == 200
body = resp.json()
assert body["ok"] is True
assert body["received"]["seed"] == 42

print("FastAPI routes registered and TestClient responded correctly.")
print("FASTAPI EXPERIMENT: PASS")
