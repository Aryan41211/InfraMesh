"""Durable persistence layer for InfraMesh.

Provides SQLAlchemy-based storage for simulation runs, scenarios, assets and
adapter registrations using SQLite as the prototype backend (ADR-008). Tables
are versioned and managed with Alembic migrations.

Run metadata and manifest hashes are persisted so that a simulation run
survives an API restart. Large solver output files remain in the existing
file-based artifact structure; the database stores references only.
"""
