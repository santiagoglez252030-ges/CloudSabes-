"""
Capa de Persistencia de Datos (equivalente a Cloud SQL + Cloud Storage en Actividad 44).

Soporta dos modos de persistencia de forma transparente:
1. Nube gratuita (PostgreSQL en Supabase / Neon) si existe DATABASE_URL en st.secrets o variables de entorno.
   -> Recomendado para producción en Streamlit Community Cloud (persistencia permanente).
2. SQLite local (cloudsabes.db) como respaldo automático para pruebas locales o demostraciones rápidas.
"""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime, date
from pathlib import Path
from typing import Any

from pdf_generator import generar_tarea_pdf_ejemplo

BASE_DIR = Path(__file__).resolve().parent
LOCAL_DB_PATH = BASE_DIR / "cloudsabes.db"


def _get_database_url() -> str | None:
    """Obtiene DATABASE_URL desde st.secrets (si Streamlit está activo) o variables de entorno."""
    url = os.environ.get("DATABASE_URL")
    if not url:
        try:
            import streamlit as st

            if "DATABASE_URL" in st.secrets:
                url = str(st.secrets["DATABASE_URL"]).strip()
        except Exception:
            url = None

    if url and url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    return url or None


class DatabaseManager:
    """Gestor unificado para SQLite local y PostgreSQL en la nube."""

    def __init__(self) -> None:
        self.database_url = _get_database_url()
        self.is_cloud = self.database_url is not None
        self.backend_label = (
            "PostgreSQL en la Nube (Persistente)"
            if self.is_cloud
            else f"SQLite Local ({LOCAL_DB_PATH.name})"
        )
        self._engine = None

        if self.is_cloud:
            from sqlalchemy import create_engine

            self._engine = create_engine(
                self.database_url,
                pool_pre_ping=True,
                pool_size=5,
                max_overflow=5,
            )

    def _sqlite_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(LOCAL_DB_PATH, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _query(
        self,
        sql_sqlite: str,
        params: dict[str, Any] | None = None,
        sql_pg: str | None = None,
        fetch: str = "none",
    ) -> Any:
        """Ejecuta una consulta usando parámetros nombrados (:nombre) en ambos motores."""
        params = params or {}
        if self.is_cloud:
            from sqlalchemy import text

            stmt = text(sql_pg or sql_sqlite)
            with self._engine.begin() as conn:
                res = conn.execute(stmt, params)
                if fetch == "all":
                    return [dict(row._mapping) for row in res.fetchall()]
                if fetch == "one":
                    row = res.fetchone()
                    return dict(row._mapping) if row else None
                return None
        else:
            with self._sqlite_conn() as conn:
                cur = conn.execute(sql_sqlite, params)
                if fetch == "all":
                    return [dict(r) for r in cur.fetchall()]
                if fetch == "one":
                    row = cur.fetchone()
                    return dict(row) if row else None
                conn.commit()
                return None

    def init_db(self) -> None:
        """Crea las tablas relacionales si no existen y carga datos iniciales de demostración."""
        if self.is_cloud:
            ddl_statements = [
                """
                CREATE TABLE IF NOT EXISTS usuarios (
                    id_usuario VARCHAR(32) PRIMARY KEY,
                    nombre_completo VARCHAR(150) NOT NULL,
                    rol VARCHAR(20) NOT NULL CHECK (rol IN ('alumno', 'profesor')),
                    grupo VARCHAR(40) NOT NULL,
                    correo VARCHAR(120) NOT NULL,
                    activo BOOLEAN DEFAULT TRUE
                );
                """,
                """
                CREATE TABLE IF NOT EXISTS materias (
                    id_materia SERIAL PRIMARY KEY,
                    clave VARCHAR(20) UNIQUE NOT NULL,
                    nombre VARCHAR(150) NOT NULL,
                    id_profesor VARCHAR(32) NOT NULL REFERENCES usuarios(id_usuario)
                );
                """,
                """
                CREATE TABLE IF NOT EXISTS calificaciones (
                    id_calificacion SERIAL PRIMARY KEY,
                    id_alumno VARCHAR(32) NOT NULL REFERENCES usuarios(id_usuario),
                    id_materia INTEGER NOT NULL REFERENCES materias(id_materia),
                    parcial_1 DOUBLE PRECISION,
                    parcial_2 DOUBLE PRECISION,
                    parcial_3 DOUBLE PRECISION,
                    promedio_final DOUBLE PRECISION,
                    observaciones TEXT DEFAULT '',
                    fecha_actualizacion VARCHAR(30) NOT NULL,
                    UNIQUE (id_alumno, id_materia)
                );
                """,
                """
                CREATE TABLE IF NOT EXISTS tareas (
                    id_tarea SERIAL PRIMARY KEY,
                    id_materia INTEGER NOT NULL REFERENCES materias(id_materia),
                    id_profesor VARCHAR(32) NOT NULL REFERENCES usuarios(id_usuario),
                    titulo VARCHAR(200) NOT NULL,
                    descripcion TEXT NOT NULL,
                    fecha_limite VARCHAR(20) NOT NULL,
                    nombre_archivo_pdf VARCHAR(200) NOT NULL,
                    archivo_pdf_bytes BYTEA NOT NULL,
                    fecha_creacion VARCHAR(30) NOT NULL
                );
                """,
                """
                CREATE TABLE IF NOT EXISTS entregas_alumnos (
                    id_entrega SERIAL PRIMARY KEY,
                    id_tarea INTEGER NOT NULL REFERENCES tareas(id_tarea),
                    id_alumno VARCHAR(32) NOT NULL REFERENCES usuarios(id_usuario),
                    nombre_archivo VARCHAR(200) NOT NULL,
                    tipo_archivo VARCHAR(50) NOT NULL,
                    archivo_bytes BYTEA NOT NULL,
                    comentario TEXT DEFAULT '',
                    fecha_entrega VARCHAR(30) NOT NULL,
                    calificacion_tarea DOUBLE PRECISION
                );
                """,
                """
                CREATE TABLE IF NOT EXISTS asistencias (
                    id_asistencia SERIAL PRIMARY KEY,
                    id_alumno VARCHAR(32) NOT NULL REFERENCES usuarios(id_usuario),
                    id_materia INTEGER NOT NULL REFERENCES materias(id_materia),
                    fecha VARCHAR(20) NOT NULL,
                    estado VARCHAR(20) NOT NULL CHECK (estado IN ('Presente', 'Retardo', 'Falta', 'Justificado')),
                    registrado_por VARCHAR(32) NOT NULL REFERENCES usuarios(id_usuario),
                    UNIQUE (id_alumno, id_materia, fecha)
                );
                """,
            ]
            from sqlalchemy import text

            with self._engine.begin() as conn:
                for ddl in ddl_statements:
                    conn.execute(text(ddl))
        else:
            with self._sqlite_conn() as conn:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS usuarios (
                        id_usuario TEXT PRIMARY KEY,
                        nombre_completo TEXT NOT NULL,
                        rol TEXT NOT NULL CHECK (rol IN ('alumno', 'profesor')),
                        grupo TEXT NOT NULL,
                        correo TEXT NOT NULL,
                        activo INTEGER DEFAULT 1
                    );

                    CREATE TABLE IF NOT EXISTS materias (
                        id_materia INTEGER PRIMARY KEY AUTOINCREMENT,
                        clave TEXT UNIQUE NOT NULL,
                        nombre TEXT NOT NULL,
                        id_profesor TEXT NOT NULL REFERENCES usuarios(id_usuario)
                    );

                    CREATE TABLE IF NOT EXISTS calificaciones (
                        id_calificacion INTEGER PRIMARY KEY AUTOINCREMENT,
                        id_alumno TEXT NOT NULL REFERENCES usuarios(id_usuario),
                        id_materia INTEGER NOT NULL REFERENCES materias(id_materia),
                        parcial_1 REAL,
                        parcial_2 REAL,
                        parcial_3 REAL,
                        promedio_final REAL,
                        observaciones TEXT DEFAULT '',
                        fecha_actualizacion TEXT NOT NULL,
                        UNIQUE (id_alumno, id_materia)
                    );

                    CREATE TABLE IF NOT EXISTS tareas (
                        id_tarea INTEGER PRIMARY KEY AUTOINCREMENT,
                        id_materia INTEGER NOT NULL REFERENCES materias(id_materia),
                        id_profesor TEXT NOT NULL REFERENCES usuarios(id_usuario),
                        titulo TEXT NOT NULL,
                        descripcion TEXT NOT NULL,
                        fecha_limite TEXT NOT NULL,
                        nombre_archivo_pdf TEXT NOT NULL,
                        archivo_pdf_bytes BLOB NOT NULL,
                        fecha_creacion TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS entregas_alumnos (
                        id_entrega INTEGER PRIMARY KEY AUTOINCREMENT,
                        id_tarea INTEGER NOT NULL REFERENCES tareas(id_tarea),
                        id_alumno TEXT NOT NULL REFERENCES usuarios(id_usuario),
                        nombre_archivo TEXT NOT NULL,
                        tipo_archivo TEXT NOT NULL,
                        archivo_bytes BLOB NOT NULL,
                        comentario TEXT DEFAULT '',
                        fecha_entrega TEXT NOT NULL,
                        calificacion_tarea REAL
                    );

                    CREATE TABLE IF NOT EXISTS asistencias (
                        id_asistencia INTEGER PRIMARY KEY AUTOINCREMENT,
                        id_alumno TEXT NOT NULL REFERENCES usuarios(id_usuario),
                        id_materia INTEGER NOT NULL REFERENCES materias(id_materia),
                        fecha TEXT NOT NULL,
                        estado TEXT NOT NULL CHECK (estado IN ('Presente', 'Retardo', 'Falta', 'Justificado')),
                        registrado_por TEXT NOT NULL REFERENCES usuarios(id_usuario),
                        UNIQUE (id_alumno, id_materia, fecha)
                    );
                    """
                )

        self._seed_demo_data()

    def _seed_demo_data(self) -> None:
        """Inserta datos iniciales del plantel Conalep León II si la BD está vacía."""
        existe = self._query("SELECT COUNT(*) AS total FROM usuarios", fetch="one")
        if existe and existe["total"] > 0:
            return

        usuarios_seed = [
            ("ALU-2026-001", "González Torres Axel Santiago", "alumno", "304 CDIA", "axel.gonzalez@cloudsabes.edu.mx"),
            ("ALU-2026-002", "Ramírez Castro Azula", "alumno", "304 CDIA", "azula.ramirez@cloudsabes.edu.mx"),
            ("ALU-2026-003", "Rodríguez Ramírez Luz Valeria", "alumno", "304 CDIA", "valeria.rodriguez@cloudsabes.edu.mx"),
            ("ALU-2026-004", "Salazar Hernández Gabriel Ismael", "alumno", "304 CDIA", "gabriel.salazar@cloudsabes.edu.mx"),
            ("ALU-2026-005", "Méndez López Sofía Valentina", "alumno", "304 CDIA", "sofia.mendez@cloudsabes.edu.mx"),
            ("PROF-001", "Godínez Palacios María Magdalena", "profesor", "Docente CDIA", "m.godinez@cloudsabes.edu.mx"),
            ("PROF-002", "León López Juan Antonio", "profesor", "Docente CDIA", "j.leon@cloudsabes.edu.mx"),
            ("PROF-003", "Gutiérrez Hernández Rocío del Rosario", "profesor", "Docente Matemáticas", "r.gutierrez@cloudsabes.edu.mx"),
            ("PROF-004", "Mata Suárez Nancy Monserrat", "profesor", "Docente Ciencias", "n.mata@cloudsabes.edu.mx"),
            ("PROF-005", "Hernández Camacho Grecia Valeria", "profesor", "Docente Lenguaje", "g.hernandez@cloudsabes.edu.mx"),
            ("PROF-006", "Gómez Padilla Isaac Eduardo", "profesor", "Docente Inglés", "i.gomez@cloudsabes.edu.mx"),
            ("PROF-007", "Rodríguez Morales Leticia", "profesor", "Docente Humanidades", "l.rodriguez@cloudsabes.edu.mx"),
            ("PROF-008", "Pedroza Meza Miriam Alejandra", "profesor", "Docente Socioemocional", "m.pedroza@cloudsabes.edu.mx"),
        ]
        for uid, nombre, rol, grupo, correo in usuarios_seed:
            self._query(
                """
                INSERT INTO usuarios (id_usuario, nombre_completo, rol, grupo, correo)
                VALUES (:id_usuario, :nombre_completo, :rol, :grupo, :correo)
                """,
                {"id_usuario": uid, "nombre_completo": nombre, "rol": rol, "grupo": grupo, "correo": correo},
            )

        materias_seed = [
            ("DPP-304", "Dominio de paradigmas de programación", "PROF-001"),
            ("SD-304", "Selección de datos", "PROF-001"),
            ("CMAE-304", "Configuración matemática y análisis estadístico", "PROF-001"),
            ("NUBE-304", "Gestión de servicios en la nube", "PROF-002"),
            ("PM3-304", "Pensamiento matemático III", "PROF-003"),
            ("CNET3-304", "Ciencias naturales, experimentales y tecnología III", "PROF-004"),
            ("LC3-304", "Lenguaje y comunicación III", "PROF-005"),
            ("ING3-304", "Inglés III: What we were, we share", "PROF-006"),
            ("PFH3-304", "Pensamiento filosófico y humanidades III", "PROF-007"),
            ("FSE3-304", "Formación socioemocional III", "PROF-008"),
        ]
        for clave, nombre, id_prof in materias_seed:
            self._query(
                "INSERT INTO materias (clave, nombre, id_profesor) VALUES (:clave, :nombre, :id_profesor)",
                {"clave": clave, "nombre": nombre, "id_profesor": id_prof},
            )

        materias = self.listar_materias()
        mapa_mat = {m["clave"]: m["id_materia"] for m in materias}
        ahora = datetime.now().strftime("%Y-%m-%d %H:%M")

        califs_seed = [
            ("ALU-2026-001", mapa_mat["NUBE-304"], 9.5, 9.8, 9.7, "Excelente arquitectura modular"),
            ("ALU-2026-001", mapa_mat["DPP-304"], 9.2, 9.4, 9.6, "Proyecto destacado en Python"),
            ("ALU-2026-001", mapa_mat["SD-304"], 9.0, 9.3, 9.1, "Buen manejo de conjuntos de datos"),
            ("ALU-2026-001", mapa_mat["CMAE-304"], 9.4, 9.5, 9.5, "Análisis estadístico completo"),
            ("ALU-2026-001", mapa_mat["PM3-304"], 9.1, 9.2, 9.4, "Buen desempeño en álgebra"),
            ("ALU-2026-002", mapa_mat["NUBE-304"], 9.0, 9.2, 9.4, "Buen desempeño en equipo"),
            ("ALU-2026-002", mapa_mat["SD-304"], 9.5, 9.6, 9.7, "Participación constante"),
            ("ALU-2026-003", mapa_mat["NUBE-304"], 8.8, 9.1, 9.3, "Entrega puntual de evidencias"),
            ("ALU-2026-004", mapa_mat["NUBE-304"], 8.9, 9.0, 9.2, "Buen dominio de servicios cloud"),
        ]
        for id_alu, id_mat, p1, p2, p3, obs in califs_seed:
            self.guardar_calificacion(id_alu, id_mat, p1, p2, p3, obs, fecha_custom=ahora)

        pdf_t1 = generar_tarea_pdf_ejemplo(
            titulo="Actividad 44: Arquitectura Cloud Modular para CloudSabes",
            materia="Gestión de servicios en la nube",
            profesor="León López Juan Antonio",
            instrucciones=(
                "1. Define los requisitos funcionales y no funcionales del portal escolar.<br/>"
                "2. Selecciona los servicios cloud desacoplados (Presentación, Lógica, BD, Storage).<br/>"
                "3. Adjunta el diagrama de conexión y tu documento en formato PDF."
            ),
            fecha_limite="2026-12-08",
        )
        pdf_t2 = generar_tarea_pdf_ejemplo(
            titulo="Práctica 15.3: Persistencia de Datos en Python (SQLite vs Nube)",
            materia="Selección de datos",
            profesor="Godínez Palacios María Magdalena",
            instrucciones=(
                "1. Diseña el esquema relacional para alumnos, profesores, calificaciones y asistencias.<br/>"
                "2. Justifica el uso de base de datos en nube gratuita frente a SQLite local en Streamlit Cloud.<br/>"
                "3. Sube tu reporte técnico en PDF."
            ),
            fecha_limite="2026-12-12",
        )

        self.crear_tarea(
            id_materia=mapa_mat["NUBE-304"],
            id_profesor="PROF-002",
            titulo="Actividad 44: Arquitectura Cloud Modular",
            descripcion="Diseñar la propuesta de arquitectura modular desacoplada para CloudSabes.",
            fecha_limite="2026-12-08",
            nombre_pdf="Guia_Actividad_44_Arquitectura_Cloud.pdf",
            pdf_bytes=pdf_t1,
        )
        self.crear_tarea(
            id_materia=mapa_mat["SD-304"],
            id_profesor="PROF-001",
            titulo="Práctica 15.3: Modelo Relacional y Persistencia",
            descripcion="Implementar el modelo entidad-relación y explicar la persistencia en la nube.",
            fecha_limite="2026-12-12",
            nombre_pdf="Practica_15_3_Persistencia_BD.pdf",
            pdf_bytes=pdf_t2,
        )

        # Asistencias iniciales
        hoy_str = date.today().isoformat()
        self.registrar_asistencia_lote(
            id_materia=mapa_mat["NUBE-304"],
            fecha=hoy_str,
            registros=[
                ("ALU-2026-001", "Presente"),
                ("ALU-2026-002", "Presente"),
                ("ALU-2026-003", "Presente"),
                ("ALU-2026-004", "Retardo"),
                ("ALU-2026-005", "Presente"),
            ],
            registrado_por="PROF-002",
        )

    # ------------------------------------------------------------------
    # Usuarios y Autenticación
    # ------------------------------------------------------------------
    def autenticar_usuario(self, id_usuario: str, rol: str) -> dict | None:
        uid = id_usuario.strip().upper()
        return self._query(
            """
            SELECT id_usuario, nombre_completo, rol, grupo, correo
            FROM usuarios
            WHERE UPPER(id_usuario) = :id_usuario AND rol = :rol
            """,
            {"id_usuario": uid, "rol": rol},
            fetch="one",
        )

    def listar_usuarios(self, rol: str | None = None) -> list[dict]:
        if rol:
            return self._query(
                "SELECT id_usuario, nombre_completo, rol, grupo, correo FROM usuarios WHERE rol = :rol ORDER BY id_usuario",
                {"rol": rol},
                fetch="all",
            )
        return self._query(
            "SELECT id_usuario, nombre_completo, rol, grupo, correo FROM usuarios ORDER BY rol, id_usuario",
            fetch="all",
        )

    # ------------------------------------------------------------------
    # Materias
    # ------------------------------------------------------------------
    def listar_materias(self, id_profesor: str | None = None) -> list[dict]:
        if id_profesor:
            return self._query(
                """
                SELECT m.id_materia, m.clave, m.nombre, m.id_profesor, u.nombre_completo AS profesor
                FROM materias m
                JOIN usuarios u ON m.id_profesor = u.id_usuario
                WHERE m.id_profesor = :id_profesor
                ORDER BY m.clave
                """,
                {"id_profesor": id_profesor},
                fetch="all",
            )
        return self._query(
            """
            SELECT m.id_materia, m.clave, m.nombre, m.id_profesor, u.nombre_completo AS profesor
            FROM materias m
            JOIN usuarios u ON m.id_profesor = u.id_usuario
            ORDER BY m.clave
            """,
            fetch="all",
        )

    # ------------------------------------------------------------------
    # Calificaciones
    # ------------------------------------------------------------------
    def obtener_calificaciones_alumno(self, id_alumno: str) -> list[dict]:
        return self._query(
            """
            SELECT
                m.id_materia,
                m.clave,
                m.nombre AS materia,
                u.nombre_completo AS profesor,
                c.parcial_1,
                c.parcial_2,
                c.parcial_3,
                c.promedio_final,
                COALESCE(c.observaciones, '') AS observaciones,
                COALESCE(c.fecha_actualizacion, '-') AS fecha_actualizacion
            FROM materias m
            JOIN usuarios u ON m.id_profesor = u.id_usuario
            LEFT JOIN calificaciones c
                ON c.id_materia = m.id_materia AND c.id_alumno = :id_alumno
            ORDER BY m.clave
            """,
            {"id_alumno": id_alumno},
            fetch="all",
        )

    def obtener_calificaciones_materia(self, id_materia: int) -> list[dict]:
        return self._query(
            """
            SELECT
                a.id_usuario AS id_alumno,
                a.nombre_completo AS alumno,
                a.grupo,
                c.parcial_1,
                c.parcial_2,
                c.parcial_3,
                c.promedio_final,
                COALESCE(c.observaciones, '') AS observaciones
            FROM usuarios a
            LEFT JOIN calificaciones c
                ON c.id_alumno = a.id_usuario AND c.id_materia = :id_materia
            WHERE a.rol = 'alumno'
            ORDER BY a.id_usuario
            """,
            {"id_materia": id_materia},
            fetch="all",
        )

    def guardar_calificacion(
        self,
        id_alumno: str,
        id_materia: int,
        parcial_1: float | None,
        parcial_2: float | None,
        parcial_3: float | None,
        observaciones: str = "",
        fecha_custom: str | None = None,
    ) -> None:
        notas = [n for n in (parcial_1, parcial_2, parcial_3) if n is not None]
        promedio = round(sum(notas) / len(notas), 2) if notas else None
        fecha_act = fecha_custom or datetime.now().strftime("%Y-%m-%d %H:%M")

        sql = """
            INSERT INTO calificaciones (
                id_alumno, id_materia, parcial_1, parcial_2, parcial_3,
                promedio_final, observaciones, fecha_actualizacion
            )
            VALUES (
                :id_alumno, :id_materia, :parcial_1, :parcial_2, :parcial_3,
                :promedio_final, :observaciones, :fecha_actualizacion
            )
            ON CONFLICT (id_alumno, id_materia) DO UPDATE SET
                parcial_1 = EXCLUDED.parcial_1,
                parcial_2 = EXCLUDED.parcial_2,
                parcial_3 = EXCLUDED.parcial_3,
                promedio_final = EXCLUDED.promedio_final,
                observaciones = EXCLUDED.observaciones,
                fecha_actualizacion = EXCLUDED.fecha_actualizacion
        """
        self._query(
            sql,
            {
                "id_alumno": id_alumno,
                "id_materia": id_materia,
                "parcial_1": parcial_1,
                "parcial_2": parcial_2,
                "parcial_3": parcial_3,
                "promedio_final": promedio,
                "observaciones": observaciones.strip(),
                "fecha_actualizacion": fecha_act,
            },
        )

    # ------------------------------------------------------------------
    # Tareas PDF y Entregas de Alumnos
    # ------------------------------------------------------------------
    def crear_tarea(
        self,
        id_materia: int,
        id_profesor: str,
        titulo: str,
        descripcion: str,
        fecha_limite: str,
        nombre_pdf: str,
        pdf_bytes: bytes,
    ) -> None:
        self._query(
            """
            INSERT INTO tareas (
                id_materia, id_profesor, titulo, descripcion,
                fecha_limite, nombre_archivo_pdf, archivo_pdf_bytes, fecha_creacion
            )
            VALUES (
                :id_materia, :id_profesor, :titulo, :descripcion,
                :fecha_limite, :nombre_archivo_pdf, :archivo_pdf_bytes, :fecha_creacion
            )
            """,
            {
                "id_materia": id_materia,
                "id_profesor": id_profesor,
                "titulo": titulo.strip(),
                "descripcion": descripcion.strip(),
                "fecha_limite": fecha_limite,
                "nombre_archivo_pdf": nombre_pdf,
                "archivo_pdf_bytes": pdf_bytes,
                "fecha_creacion": datetime.now().strftime("%Y-%m-%d %H:%M"),
            },
        )

    def listar_tareas(self, id_materia: int | None = None) -> list[dict]:
        base_sql = """
            SELECT
                t.id_tarea,
                t.id_materia,
                m.clave,
                m.nombre AS materia,
                u.nombre_completo AS profesor,
                t.titulo,
                t.descripcion,
                t.fecha_limite,
                t.nombre_archivo_pdf,
                t.fecha_creacion
            FROM tareas t
            JOIN materias m ON t.id_materia = m.id_materia
            JOIN usuarios u ON t.id_profesor = u.id_usuario
        """
        if id_materia:
            return self._query(
                base_sql + " WHERE t.id_materia = :id_materia ORDER BY t.id_tarea DESC",
                {"id_materia": id_materia},
                fetch="all",
            )
        return self._query(base_sql + " ORDER BY t.id_tarea DESC", fetch="all")

    def obtener_pdf_tarea(self, id_tarea: int) -> tuple[str, bytes] | None:
        row = self._query(
            "SELECT nombre_archivo_pdf, archivo_pdf_bytes FROM tareas WHERE id_tarea = :id_tarea",
            {"id_tarea": id_tarea},
            fetch="one",
        )
        if not row:
            return None
        return row["nombre_archivo_pdf"], bytes(row["archivo_pdf_bytes"])

    def subir_entrega_alumno(
        self,
        id_tarea: int,
        id_alumno: str,
        nombre_archivo: str,
        tipo_archivo: str,
        archivo_bytes: bytes,
        comentario: str = "",
    ) -> None:
        self._query(
            """
            INSERT INTO entregas_alumnos (
                id_tarea, id_alumno, nombre_archivo, tipo_archivo,
                archivo_bytes, comentario, fecha_entrega
            )
            VALUES (
                :id_tarea, :id_alumno, :nombre_archivo, :tipo_archivo,
                :archivo_bytes, :comentario, :fecha_entrega
            )
            """,
            {
                "id_tarea": id_tarea,
                "id_alumno": id_alumno,
                "nombre_archivo": nombre_archivo,
                "tipo_archivo": tipo_archivo,
                "archivo_bytes": archivo_bytes,
                "comentario": comentario.strip(),
                "fecha_entrega": datetime.now().strftime("%Y-%m-%d %H:%M"),
            },
        )

    def listar_entregas_alumno(self, id_alumno: str) -> list[dict]:
        return self._query(
            """
            SELECT
                e.id_entrega,
                e.id_tarea,
                t.titulo AS tarea,
                m.nombre AS materia,
                e.nombre_archivo,
                e.tipo_archivo,
                e.comentario,
                e.fecha_entrega,
                e.calificacion_tarea
            FROM entregas_alumnos e
            JOIN tareas t ON e.id_tarea = t.id_tarea
            JOIN materias m ON t.id_materia = m.id_materia
            WHERE e.id_alumno = :id_alumno
            ORDER BY e.id_entrega DESC
            """,
            {"id_alumno": id_alumno},
            fetch="all",
        )

    def listar_entregas_profesor(self, id_profesor: str) -> list[dict]:
        return self._query(
            """
            SELECT
                e.id_entrega,
                e.id_tarea,
                t.titulo AS tarea,
                m.nombre AS materia,
                e.id_alumno,
                u.nombre_completo AS alumno,
                e.nombre_archivo,
                e.tipo_archivo,
                e.comentario,
                e.fecha_entrega,
                e.calificacion_tarea
            FROM entregas_alumnos e
            JOIN tareas t ON e.id_tarea = t.id_tarea
            JOIN materias m ON t.id_materia = m.id_materia
            JOIN usuarios u ON e.id_alumno = u.id_usuario
            WHERE m.id_profesor = :id_profesor
            ORDER BY e.id_entrega DESC
            """,
            {"id_profesor": id_profesor},
            fetch="all",
        )

    def obtener_archivo_entrega(self, id_entrega: int) -> tuple[str, bytes] | None:
        row = self._query(
            "SELECT nombre_archivo, archivo_bytes FROM entregas_alumnos WHERE id_entrega = :id_entrega",
            {"id_entrega": id_entrega},
            fetch="one",
        )
        if not row:
            return None
        return row["nombre_archivo"], bytes(row["archivo_bytes"])

    def calificar_entrega(self, id_entrega: int, calificacion: float) -> None:
        self._query(
            "UPDATE entregas_alumnos SET calificacion_tarea = :cal WHERE id_entrega = :id_entrega",
            {"cal": calificacion, "id_entrega": id_entrega},
        )

    # ------------------------------------------------------------------
    # Asistencias
    # ------------------------------------------------------------------
    def registrar_asistencia_lote(
        self,
        id_materia: int,
        fecha: str,
        registros: list[tuple[str, str]],
        registrado_por: str,
    ) -> None:
        sql = """
            INSERT INTO asistencias (id_alumno, id_materia, fecha, estado, registrado_por)
            VALUES (:id_alumno, :id_materia, :fecha, :estado, :registrado_por)
            ON CONFLICT (id_alumno, id_materia, fecha) DO UPDATE SET
                estado = EXCLUDED.estado,
                registrado_por = EXCLUDED.registrado_por
        """
        for id_alumno, estado in registros:
            self._query(
                sql,
                {
                    "id_alumno": id_alumno,
                    "id_materia": id_materia,
                    "fecha": fecha,
                    "estado": estado,
                    "registrado_por": registrado_por,
                },
            )

    def obtener_asistencias_materia_fecha(self, id_materia: int, fecha: str) -> dict[str, str]:
        rows = self._query(
            "SELECT id_alumno, estado FROM asistencias WHERE id_materia = :id_materia AND fecha = :fecha",
            {"id_materia": id_materia, "fecha": fecha},
            fetch="all",
        )
        return {r["id_alumno"]: r["estado"] for r in rows}

    def obtener_asistencias_alumno(self, id_alumno: str) -> list[dict]:
        return self._query(
            """
            SELECT
                a.fecha,
                m.clave,
                m.nombre AS materia,
                a.estado
            FROM asistencias a
            JOIN materias m ON a.id_materia = m.id_materia
            WHERE a.id_alumno = :id_alumno
            ORDER BY a.fecha DESC, m.clave
            """,
            {"id_alumno": id_alumno},
            fetch="all",
        )

    def obtener_resumen_asistencia_alumno(self, id_alumno: str) -> dict:
        rows = self.obtener_asistencias_alumno(id_alumno)
        total = len(rows)
        presentes = sum(1 for r in rows if r["estado"] in ("Presente", "Retardo", "Justificado"))
        faltas = sum(1 for r in rows if r["estado"] == "Falta")
        pct = round((presentes / total) * 100, 1) if total > 0 else 100.0
        return {"total": total, "presentes": presentes, "faltas": faltas, "porcentaje": pct}