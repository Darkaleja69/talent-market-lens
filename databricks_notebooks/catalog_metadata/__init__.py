"""Versioned Unity Catalog metadata package.

Pure, offline logic: strict loading, validation of the JSON contract, strict
coverage against the reference inventory, idempotent DDL diff generation and
convergence-matrix checks. No network, Spark session or credentials are used
here.
"""
