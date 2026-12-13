"""Artifact registry package for P11-R3.

Provides durable, content-addressed artifact storage with integrity
verification for experiment outputs. Integrates with the canonical
ExperimentRunRecord via run_id foreign keys.

Modules:
- models: SQLAlchemy ArtifactManifest model (in persistence.models)
- repository: CRUD operations for artifact records
- service: artifact registration and verification service
- storage: storage path utilities, atomic writes, path safety

No cloud storage, object storage, Redis, Kafka, or distributed
architecture. Local file-based storage only (consistent with ADR-008).
"""
