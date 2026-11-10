# Small approved fixtures

This directory is for small, approved test fixtures and research artefacts
that are safe to commit to Git. Examples:

- Small CSV test data (a few KB)
- Small GeoJSON samples for unit tests
- Mini EPANET `.inp` test networks
- Small OSM extracts for local testing

All files in this directory are tracked by Git. Do not place large datasets
here; use `data/raw/` or `datasets/` for those (both are ignored).

File size guideline: keep individual files under 1 MB. For larger files,
use `data/raw/` (ignored) and reference them by URL/hash instead.
