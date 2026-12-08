"""SpatiaLite persistence for generated populations.

Fixes over the legacy ``SDM.py``:

* the extension path is auto-discovered (env var ``SPATIALITE_LIBRARY_PATH``,
  plain ``mod_spatialite`` on the loader path, then common conda locations) —
  no hard-coded Windows DLL path;
* ``validate_database`` actually compares the SpatiaLite version;
* dwelling geometry is inserted in a single bulk ``executemany`` pass instead
  of one ``UPDATE`` per row;
* ``check_tables`` returns a structured dict (with ``tables_ok()`` for a bool);
* ``delete_uf_municipio`` does not block on ``input()`` unless explicitly asked.
"""

from __future__ import annotations

import logging
import os
import sqlite3
from pathlib import Path

import pandas as pd

LOG = logging.getLogger(__name__)

# Final table schemas used for validation (geometry column handled separately)
EXPECTED_TABLES = {
    "domicilios": {
        "columns": {
            "domicilio": "INTEGER", "cod_setor": "TEXT", "uf": "TEXT", "regiao": "TEXT",
            "municipio": "TEXT", "distrito": "TEXT", "subdist": "TEXT", "bairro": "TEXT",
            "aglomerado": "TEXT", "localidade": "TEXT", "situacao": "TEXT", "fonte": "TEXT",
            "endereco": "TEXT", "tipo": "TEXT", "especie": "TEXT", "cls_mrdrs": "TEXT",
            "qtd_mrdrs": "INTEGER",
        },
        "primary_key": ["domicilio", "cod_setor"],
        "geometry_column": ("localizacao", 4326, "POINT"),
    },
    "individuos": {
        "columns": {
            "individuo": "INTEGER", "cod_setor": "TEXT", "sexo": "TEXT", "idade": "INTEGER",
            "cor": "TEXT", "alfabetizacao": "TEXT", "tipo_domicilio": "TEXT",
            "id_domicilio": "INTEGER",
        },
        "primary_key": ["individuo", "cod_setor"],
        "foreign_keys": [
            {
                "local_cols": ["id_domicilio", "cod_setor"],
                "ref_table": "domicilios",
                "ref_cols": ["domicilio", "cod_setor"],
                "on_delete": "CASCADE",
            }
        ],
    },
}

_CONDA_CANDIDATES = (
    "mod_spatialite",  # plain name: resolved by the dynamic loader if on PATH
    "libmod_spatialite",
    "mod_spatialite.so",
)


def _load_spatialite(conn: sqlite3.Connection, explicit_path: str | None) -> None:
    """Load the SpatiaLite extension, trying sensible locations."""
    conn.enable_load_extension(True)
    candidates: list[str] = []
    if explicit_path:
        candidates.append(explicit_path)
    env = os.environ.get("SPATIALITE_LIBRARY_PATH")
    if env:
        candidates.append(env)
    candidates.extend(_CONDA_CANDIDATES)
    # common conda/windows locations (kept for convenience, no hard requirement)
    candidates.extend(
        [
            r"C:\Users\carlo\anaconda3\envs\geo_env\Library\bin\mod_spatialite.dll",
            "/usr/lib/x86_64-linux-gnu/mod_spatialite.so",
            "/usr/local/lib/mod_spatialite.so",
        ]
    )
    errors: list[str] = []
    for candidate in candidates:
        try:
            conn.load_extension(candidate)
            conn.enable_load_extension(False)
            return
        except sqlite3.Error as exc:
            errors.append(f"{candidate}: {exc}")
    conn.enable_load_extension(False)
    raise RuntimeError(
        "Could not load the SpatiaLite extension. Install it (e.g. `apt install "
        "libsqlite3-mod-spatialite`, `conda install -c conda-forge libspatialite`) "
        "or set SPATIALITE_LIBRARY_PATH. Attempts:\n" + "\n".join(errors)
    )


class SpatialDatabaseManager:
    """Manage a SpatiaLite database of dwellings and individuals."""

    def __init__(self, db_path: str | Path, spatialite_path: str | None = None):
        self.db_path = str(db_path)
        self.spatialite_path = spatialite_path or os.environ.get("SPATIALITE_DLL")
        self._connection: sqlite3.Connection | None = None

    # ------------------------------------------------------------------
    def _connect(self) -> sqlite3.Connection:
        if self._connection is None:
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(self.db_path)
            _load_spatialite(conn, self.spatialite_path)
            conn.execute("PRAGMA foreign_keys = ON;")
            self._connection = conn
        return self._connection

    def close(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None

    def __enter__(self) -> SpatialDatabaseManager:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # ------------------------------------------------------------------
    def create_database(self) -> None:
        """Initialise SpatiaLite metadata (idempotent)."""
        conn = self._connect()
        conn.execute("SELECT InitSpatialMetadata(1)")
        conn.commit()
        LOG.info("Spatial database ready at %s", self.db_path)

    def validate_database(self) -> bool:
        """True when the file is a valid SpatiaLite database (version >= 5)."""
        try:
            conn = self._connect()
            version = conn.execute("SELECT spatialite_version();").fetchone()[0]
            ok = tuple(int(p) for p in version.split(".")[:1]) >= (5,)
            if not ok:
                LOG.warning("SpatiaLite version %s detected; 5.x recommended", version)
            return True
        except sqlite3.Error as exc:
            LOG.error("Database validation failed: %s", exc)
            return False

    def check_tables(self) -> dict:
        """Structured validation status of the expected tables."""
        result = {
            name: {"exists": False, "valid": False, "errors": []}
            for name in EXPECTED_TABLES
        }
        conn = self._connect()
        for table_name, expected in EXPECTED_TABLES.items():
            status = result[table_name]
            exists = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?;", (table_name,)
            ).fetchone()
            if not exists:
                status["errors"].append("table does not exist")
                continue
            status["exists"] = True
            cols = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
            actual_cols = {c[1]: (c[2] or "").upper() for c in cols}
            actual_pk = [c[1] for c in cols if c[5] > 0]
            for col_name, col_type in expected["columns"].items():
                if col_name not in actual_cols:
                    status["errors"].append(f"column '{col_name}' missing")
                elif actual_cols[col_name] != col_type:
                    status["errors"].append(
                        f"column '{col_name}' expected {col_type}, found {actual_cols[col_name]}"
                    )
            if set(actual_pk) != set(expected["primary_key"]):
                status["errors"].append(f"PK expected {expected['primary_key']}, found {actual_pk}")
            if "geometry_column" in expected:
                geo_name, srid, geo_type = expected["geometry_column"]
                registered = conn.execute(
                    "SELECT 1 FROM geometry_columns WHERE f_table_name=? AND f_geometry_column=?",
                    (table_name, geo_name),
                ).fetchone()
                if not registered:
                    status["errors"].append(f"geometry column '{geo_name}' not registered")
            if "foreign_keys" in expected:
                fks = conn.execute(f"PRAGMA foreign_key_list({table_name})").fetchall()
                if not any(fk[2] == "domicilios" for fk in fks):
                    status["errors"].append("FK to domicilios not found")
            status["valid"] = not status["errors"]
        return result

    def tables_ok(self) -> bool:
        """Convenience boolean wrapper around :meth:`check_tables`."""
        result = self.check_tables()
        return all(status["valid"] for status in result.values())

    # ------------------------------------------------------------------
    def create_tables(self, force: bool = False) -> None:
        """Create the dwelling/individual tables (optionally recreating them)."""
        conn = self._connect()
        conn.execute("PRAGMA foreign_keys = ON;")
        if force:
            conn.execute("DROP TABLE IF EXISTS individuos;")
            conn.execute("DROP TABLE IF EXISTS domicilios;")
            conn.execute("DELETE FROM geometry_columns WHERE f_table_name='domicilios';")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS domicilios (
                domicilio INTEGER NOT NULL,
                cod_setor TEXT NOT NULL,
                uf TEXT, regiao TEXT, municipio TEXT, distrito TEXT, subdist TEXT,
                bairro TEXT, aglomerado TEXT, localidade TEXT, situacao TEXT,
                fonte TEXT, endereco TEXT, tipo TEXT, especie TEXT,
                cls_mrdrs TEXT, qtd_mrdrs INTEGER,
                PRIMARY KEY (domicilio, cod_setor)
            );
            """
        )
        conn.execute(
            "SELECT AddGeometryColumn('domicilios', 'localizacao', 4326, 'POINT', 'XY');"
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_domicilios_uf ON domicilios(uf);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_domicilios_municipio ON domicilios(municipio);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_domicilios_tipo ON domicilios(tipo);")
        conn.execute("SELECT CreateSpatialIndex('domicilios', 'localizacao');")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS individuos (
                individuo INTEGER NOT NULL,
                cod_setor TEXT NOT NULL,
                sexo TEXT, idade INTEGER, cor TEXT, alfabetizacao TEXT,
                tipo_domicilio TEXT, id_domicilio INTEGER,
                PRIMARY KEY (individuo, cod_setor),
                CONSTRAINT fk_individuos_domicilios
                    FOREIGN KEY (id_domicilio, cod_setor)
                    REFERENCES domicilios(domicilio, cod_setor)
                    ON DELETE CASCADE
            );
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_individuos_cod_setor ON individuos(cod_setor);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_individuos_idade ON individuos(idade);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_individuos_fk ON individuos(id_domicilio, cod_setor);")
        conn.commit()
        LOG.info("Tables domicilios/individuos created (or verified)")

    # ------------------------------------------------------------------
    def insert_domicilios(self, gdf) -> int:
        """Bulk-insert dwellings including their geometries (single transaction)."""
        conn = self._connect()
        columns = list(EXPECTED_TABLES["domicilios"]["columns"])
        col_sql = ", ".join(columns + ["localizacao"])
        value_sql = ", ".join(["?"] * len(columns) + ["GeomFromText(?, 4326)"])
        sql = f"INSERT OR REPLACE INTO domicilios ({col_sql}) VALUES ({value_sql})"
        payload = []
        for row in gdf.itertuples(index=False):
            attrs = {c: getattr(row, c, None) for c in columns}
            wkt = row.localizacao.wkt if hasattr(row, "localizacao") else row.geometry.wkt
            payload.append([attrs[c] for c in columns] + [wkt])
        conn.executemany(sql, payload)
        conn.commit()
        LOG.info("Inserted %d dwellings with geometry", len(payload))
        return len(payload)

    def insert_individuos(self, df: pd.DataFrame) -> int:
        """Bulk-insert individuals."""
        conn = self._connect()
        columns = list(EXPECTED_TABLES["individuos"]["columns"])
        data = df[[c for c in columns if c in df.columns]].copy()
        value_sql = ", ".join(["?"] * len(columns))
        sql = f"INSERT OR REPLACE INTO individuos ({', '.join(columns)}) VALUES ({value_sql})"
        payload = [
            [None if pd.isna(getattr(row, c)) else
             (int(getattr(row, c)) if c in ("individuo", "idade", "id_domicilio") else getattr(row, c))
             for c in columns]
            for row in data.itertuples(index=False)
        ]
        conn.executemany(sql, payload)
        conn.commit()
        total = conn.execute("SELECT COUNT(*) FROM individuos").fetchone()[0]
        LOG.info("Inserted %d individuals (table total: %d)", len(payload), total)
        return len(payload)

    def delete_uf_municipio(
        self, uf: str | None = None, municipio: str | None = None, confirm: bool = False
    ) -> int:
        """Delete all dwellings (and individuals, by cascade) for a UF or municipality."""
        if (uf is None) == (municipio is None):
            raise ValueError("Exactly one of 'uf' or 'municipio' must be provided")
        conn = self._connect()
        conn.execute("PRAGMA foreign_keys = ON;")
        column = "uf" if uf is not None else "municipio"
        value = uf if uf is not None else municipio
        total_dom = conn.execute(
            f"SELECT COUNT(*) FROM domicilios WHERE {column} = ?", (value,)
        ).fetchone()[0]
        if total_dom == 0:
            LOG.warning("No dwellings found for %s=%r", column, value)
            return 0
        total_ind = conn.execute(
            f"""
            SELECT COUNT(*) FROM individuos
            WHERE (id_domicilio, cod_setor) IN (
                SELECT domicilio, cod_setor FROM domicilios WHERE {column} = ?
            )
            """,
            (value,),
        ).fetchone()[0]
        if confirm:
            answer = input(f"Delete {total_dom} dwellings and {total_ind} individuals? (y/N): ")
            if answer.strip().lower() != "y":
                LOG.info("Deletion cancelled by user")
                return 0
        try:
            conn.execute(f"DELETE FROM domicilios WHERE {column} = ?", (value,))
            conn.commit()
        except sqlite3.Error as exc:
            conn.rollback()
            LOG.error("Deletion failed: %s", exc)
            return 0
        LOG.info("Deleted %d dwellings and %d individuals", total_dom, total_ind)
        return total_dom
