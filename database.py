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
            ("ALU-001", "Martínez López Diego Alejandro", "alumno", "304 CDIA", "diego.martinez@cloudsabes.edu.mx"),
            ("ALU-002", "Hernández Cruz Camila Sofía", "alumno", "304 CDIA", "camila.hernandez@cloudsabes.edu.mx"),
            ("ALU-003", "García Ramírez Mateo Sebastián", "alumno", "304 CDIA", "mateo.garcia@cloudsabes.edu.mx"),
            ("ALU-004", "López Sánchez Renata Valentina", "alumno", "304 CDIA", "renata.lopez@cloudsabes.edu.mx"),
            ("ALU-005", "Rodríguez Flores Emiliano Gael", "alumno", "304 CDIA", "emiliano.rodriguez@cloudsabes.edu.mx"),
            ("PROF-001", "Mtra. Sofía Herrera Campos", "profesor", "Docente Español", "s.herrera@cloudsabes.edu.mx"),
            ("PROF-002", "Prof. Ricardo Vega Mendoza", "profesor", "Docente Matemáticas", "r.vega@cloudsabes.edu.mx"),
            ("PROF-003", "Biol. Andrea Salinas Ortiz", "profesor", "Docente Ciencias", "a.salinas@cloudsabes.edu.mx"),
            ("PROF-004", "Lic. Miguel Ángel Torres Luna", "profesor", "Docente Historia", "m.torres@cloudsabes.edu.mx"),
            ("PROF-005", "Mtra. Gabriela Reyes Navarro", "profesor", "Docente Geografía", "g.reyes@cloudsabes.edu.mx"),
            ("PROF-006", "Lic. Eduardo Paredes Silva", "profesor", "Docente Formación Cívica", "e.paredes@cloudsabes.edu.mx"),
            ("PROF-007", "Prof. Daniel Castro Domínguez", "profesor", "Docente Inglés", "d.castro@cloudsabes.edu.mx"),
            ("PROF-008", "Mtra. Valeria Fuentes Morales", "profesor", "Docente Artes", "v.fuentes@cloudsabes.edu.mx"),
            ("PROF-009", "Prof. Javier Ortega Carrillo", "profesor", "Docente Educación Física", "j.ortega@cloudsabes.edu.mx"),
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
            ("ESP-304", "Español", "PROF-001"),
            ("MAT-304", "Matemáticas", "PROF-002"),
            ("CIE-304", "Ciencias", "PROF-003"),
            ("HIS-304", "Historia", "PROF-004"),
            ("GEO-304", "Geografía", "PROF-005"),
            ("FCE-304", "Formación Cívica y Ética", "PROF-006"),
            ("ING-304", "Inglés", "PROF-007"),
            ("ART-304", "Artes", "PROF-008"),
            ("EDF-304", "Educación Física", "PROF-009"),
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
            # ALU-001
            ("ALU-001", mapa_mat["ESP-304"], 9.5, 9.8, 9.7, "Excelente comprensión lectora"),
            ("ALU-001", mapa_mat["MAT-304"], 9.2, 9.4, 9.6, "Muy buen desempeño en problemas"),
            ("ALU-001", mapa_mat["CIE-304"], 9.0, 9.3, 9.1, "Buen trabajo en laboratorio"),
            ("ALU-001", mapa_mat["HIS-304"], 9.4, 9.5, 9.5, "Excelente línea del tiempo"),
            ("ALU-001", mapa_mat["GEO-304"], 9.1, 9.0, 9.3, "Mapas conceptuales completos"),
            ("ALU-001", mapa_mat["FCE-304"], 9.6, 9.7, 9.8, "Participación activa en clase"),
            ("ALU-001", mapa_mat["ING-304"], 9.1, 9.2, 9.4, "Buena pronunciación y entrega"),
            ("ALU-001", mapa_mat["ART-304"], 9.8, 9.7, 9.9, "Gran creatividad en proyectos"),
            ("ALU-001", mapa_mat["EDF-304"], 9.5, 9.6, 9.6, "Excelente actitud deportiva"),
            # ALU-002
            ("ALU-002", mapa_mat["ESP-304"], 9.0, 9.2, 9.4, "Buen desempeño en equipo"),
            ("ALU-002", mapa_mat["MAT-304"], 9.5, 9.6, 9.7, "Participación constante"),
            ("ALU-002", mapa_mat["CIE-304"], 9.2, 9.1, 9.4, "Reportes de práctica claros"),
            ("ALU-002", mapa_mat["HIS-304"], 8.9, 9.1, 9.2, "Buena síntesis histórica"),
            ("ALU-002", mapa_mat["GEO-304"], 9.3, 9.4, 9.5, "Entrega puntual de trabajos"),
            ("ALU-002", mapa_mat["FCE-304"], 9.4, 9.5, 9.6, "Respeto y liderazgo positivo"),
            ("ALU-002", mapa_mat["ING-304"], 9.3, 9.5, 9.6, "Excelente vocabulario"),
            ("ALU-002", mapa_mat["ART-304"], 9.6, 9.7, 9.8, "Trabajos muy bien presentados"),
            ("ALU-002", mapa_mat["EDF-304"], 9.2, 9.3, 9.5, "Buen rendimiento físico"),
            # ALU-003
            ("ALU-003", mapa_mat["ESP-304"], 8.8, 9.1, 9.3, "Entrega puntual de evidencias"),
            ("ALU-003", mapa_mat["MAT-304"], 8.6, 8.9, 9.1, "Mejoría notable en parciales"),
            ("ALU-003", mapa_mat["CIE-304"], 9.1, 9.2, 9.3, "Buena investigación experimental"),
            ("ALU-003", mapa_mat["HIS-304"], 8.7, 8.8, 9.0, "Participación en debates"),
            ("ALU-003", mapa_mat["GEO-304"], 9.0, 9.1, 9.2, "Buen análisis cartográfico"),
            ("ALU-003", mapa_mat["FCE-304"], 9.2, 9.3, 9.4, "Compromiso con el grupo"),
            ("ALU-003", mapa_mat["ING-304"], 8.5, 8.8, 9.0, "Progreso constante en lectura"),
            ("ALU-003", mapa_mat["ART-304"], 9.4, 9.5, 9.5, "Buena técnica y limpieza"),
            ("ALU-003", mapa_mat["EDF-304"], 9.6, 9.7, 9.8, "Destacado en actividades físicas"),
            # ALU-004
            ("ALU-004", mapa_mat["ESP-304"], 9.3, 9.4, 9.5, "Redacción clara y ordenada"),
            ("ALU-004", mapa_mat["MAT-304"], 8.9, 9.0, 9.2, "Buen dominio de ejercicios"),
            ("ALU-004", mapa_mat["CIE-304"], 9.4, 9.5, 9.6, "Excelente exposición científica"),
            ("ALU-004", mapa_mat["HIS-304"], 9.2, 9.3, 9.4, "Análisis crítico destacado"),
            ("ALU-004", mapa_mat["GEO-304"], 9.1, 9.2, 9.3, "Muy buena participación"),
            ("ALU-004", mapa_mat["FCE-304"], 9.5, 9.6, 9.7, "Actitud colaborativa"),
            ("ALU-004", mapa_mat["ING-304"], 9.0, 9.2, 9.3, "Buena comprensión auditiva"),
            ("ALU-004", mapa_mat["ART-304"], 9.7, 9.8, 9.9, "Sobresaliente expresión artística"),
            ("ALU-004", mapa_mat["EDF-304"], 9.3, 9.4, 9.5, "Asistencia y disciplina constante"),
            # ALU-005
            ("ALU-005", mapa_mat["ESP-304"], 8.7, 8.9, 9.1, "Buen avance en ortografía"),
            ("ALU-005", mapa_mat["MAT-304"], 9.1, 9.3, 9.4, "Agilidad en cálculo mental"),
            ("ALU-005", mapa_mat["CIE-304"], 8.9, 9.0, 9.2, "Buen trabajo en equipo"),
            ("ALU-005", mapa_mat["HIS-304"], 9.0, 9.2, 9.3, "Presentaciones bien documentadas"),
            ("ALU-005", mapa_mat["GEO-304"], 8.8, 9.0, 9.1, "Cumplimiento en tareas"),
            ("ALU-005", mapa_mat["FCE-304"], 9.3, 9.4, 9.5, "Participación respetuosa"),
            ("ALU-005", mapa_mat["ING-304"], 8.9, 9.1, 9.2, "Buena práctica oral"),
            ("ALU-005", mapa_mat["ART-304"], 9.2, 9.3, 9.4, "Creatividad constante"),
            ("ALU-005", mapa_mat["EDF-304"], 9.5, 9.6, 9.7, "Gran entusiasmo en clase"),
        ]
        for id_alu, id_mat, p1, p2, p3, obs in califs_seed:
            self.guardar_calificacion(id_alu, id_mat, p1, p2, p3, obs, fecha_custom=ahora)

        pdf_t1 = generar_tarea_pdf_ejemplo(
            titulo="Actividad 1: Ensayo de Comprensión Lectora",
            materia="Español",
            profesor="Mtra. Sofía Herrera Campos",
            instrucciones=(
                "1. Lee el texto asignado en clase.<br/>"
                "2. Redacta un resumen de una cuartilla con introducción, desarrollo y conclusión.<br/>"
                "3. Sube tu documento en formato PDF antes de la fecha límite."
            ),
            fecha_limite="2026-12-08",
        )
        pdf_t2 = generar_tarea_pdf_ejemplo(
            titulo="Práctica 2: Resolución de Ecuaciones Lineales",
            materia="Matemáticas",
            profesor="Prof. Ricardo Vega Mendoza",
            instrucciones=(
                "1. Resuelve los 10 ejercicios de ecuaciones de primer grado.<br/>"
                "2. Incluye el procedimiento completo paso a paso.<br/>"
                "3. Sube tu evidencia en PDF o fotografía clara."
            ),
            fecha_limite="2026-12-12",
        )

        self.crear_tarea(
            id_materia=mapa_mat["ESP-304"],
            id_profesor="PROF-001",
            titulo="Actividad 1: Ensayo de Comprensión Lectora",
            descripcion="Redactar un resumen de una cuartilla sobre la lectura de la semana.",
            fecha_limite="2026-12-08",
            nombre_pdf="Guia_Actividad_1_Espanol.pdf",
            pdf_bytes=pdf_t1,
        )
        self.crear_tarea(
            id_materia=mapa_mat["MAT-304"],
            id_profesor="PROF-002",
            titulo="Práctica 2: Ecuaciones Lineales",
            descripcion="Resolver la serie de ejercicios con procedimiento completo.",
            fecha_limite="2026-12-12",
            nombre_pdf="Practica_2_Matematicas.pdf",
            pdf_bytes=pdf_t2,
        )

        # Asistencias iniciales
        hoy_str = date.today().isoformat()
        self.registrar_asistencia_lote(
            id_materia=mapa_mat["ESP-304"],
            fecha=hoy_str,
            registros=[
                ("ALU-001", "Presente"),
                ("ALU-002", "Presente"),
                ("ALU-003", "Presente"),
                ("ALU-004", "Retardo"),
                ("ALU-005", "Presente"),
            ],
            registrado_por="PROF-001",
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