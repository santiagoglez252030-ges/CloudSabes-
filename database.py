"""
Capa de Persistencia de Datos para CloudSabes (100% Supabase PostgreSQL).

Se conecta exclusivamente a Supabase usando DATABASE_URL desde st.secrets o variables de entorno.
"""
from __future__ import annotations

import os
from datetime import datetime, date
from typing import Any

from sqlalchemy import create_engine, text

from pdf_generator import generar_tarea_pdf_ejemplo

GRUPOS_PLANTEL = ["1A", "1B", "1C", "2A", "2B", "2C", "3A", "3B", "3C"]


def _get_database_url() -> str:
    """Obtiene la URI de conexión de Supabase desde st.secrets o variables de entorno."""
    url = os.environ.get("DATABASE_URL")
    if not url:
        try:
            import streamlit as st

            if "DATABASE_URL" in st.secrets:
                url = str(st.secrets["DATABASE_URL"]).strip()
        except Exception:
            url = None

    if not url:
        raise RuntimeError(
            "Falta configurar DATABASE_URL con tu cadena de conexión de Supabase en "
            "Streamlit Cloud (Settings -> Secrets) o en .streamlit/secrets.toml."
        )

    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+psycopg://", 1)
    elif url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)

    if "sslmode=" not in url:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}sslmode=require"

    return url


class DatabaseManager:
    """Gestor de base de datos exclusivo para Supabase (PostgreSQL)."""

    def __init__(self) -> None:
        self.database_url = _get_database_url()
        self.backend_label = "Supabase PostgreSQL (Nube)"
        self._engine = create_engine(
            self.database_url,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=10,
            connect_args={"prepare_threshold": None},
        )

    def _query(
        self,
        sql: str,
        params: dict[str, Any] | None = None,
        fetch: str = "none",
    ) -> Any:
        """Ejecuta una consulta parametrizada en Supabase."""
        params = params or {}
        stmt = text(sql)
        with self._engine.begin() as conn:
            res = conn.execute(stmt, params)
            if fetch == "all":
                return [dict(row._mapping) for row in res.fetchall()]
            if fetch == "one":
                row = res.fetchone()
                return dict(row._mapping) if row else None
            return None

    def _executemany(self, sql: str, rows: list[dict[str, Any]]) -> None:
        """Inserción por lotes optimizada para Supabase."""
        if not rows:
            return
        with self._engine.begin() as conn:
            conn.execute(text(sql), rows)

    def init_db(self) -> None:
        """Crea las tablas relacionales en Supabase si no existen y carga los 500 alumnos iniciales."""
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

        with self._engine.begin() as conn:
            for ddl in ddl_statements:
                conn.execute(text(ddl))

        self._seed_demo_data()

    def _seed_demo_data(self) -> None:
        """Carga 500 alumnos (grados 1, 2, 3 grupos A, B, C), 9 profesores y 9 materias."""
        existe = self._query("SELECT COUNT(*) AS total FROM usuarios", fetch="one")
        if existe and existe["total"] > 0:
            return

        alumnos_base = [
            ("ALU-001", "Martínez López Diego Alejandro", "1A"),
            ("ALU-002", "Hernández Cruz Camila Sofía", "1B"),
            ("ALU-003", "García Ramírez Mateo Sebastián", "2A"),
            ("ALU-004", "López Sánchez Renata Valentina", "2B"),
            ("ALU-005", "Rodríguez Flores Emiliano Gael", "3A"),
        ]

        apellidos = [
            "García", "Hernández", "Martínez", "López", "González",
            "Pérez", "Rodríguez", "Sánchez", "Ramírez", "Cruz",
            "Flores", "Gómez", "Morales", "Vázquez", "Reyes",
            "Jiménez", "Torres", "Díaz", "Gutiérrez", "Ruiz",
            "Mendoza", "Aguilar", "Ortiz", "Moreno", "Castillo",
        ]
        nombres = [
            "Sofía", "Santiago", "Valentina", "Mateo", "Regina",
            "Sebastián", "Camila", "Leonardo", "Renata", "Diego",
            "Valeria", "Emiliano", "Ximena", "Daniel", "Natalia",
            "Alejandro", "Mariana", "Gael", "Victoria", "Lucas",
        ]

        usuarios_batch: list[dict[str, Any]] = []

        for uid, nombre_c, grupo in alumnos_base:
            usuarios_batch.append(
                {
                    "id_usuario": uid,
                    "nombre_completo": nombre_c,
                    "rol": "alumno",
                    "grupo": grupo,
                    "correo": f"{uid.lower()}@cloudsabes.edu.mx",
                }
            )

        for i in range(6, 501):
            uid = f"ALU-{i:03d}"
            ap1 = apellidos[(i * 3) % len(apellidos)]
            ap2 = apellidos[(i * 7 + 5) % len(apellidos)]
            nom1 = nombres[(i * 5) % len(nombres)]
            nom2 = nombres[(i * 11 + 3) % len(nombres)]
            if nom1 == nom2:
                nom2 = nombres[(i * 11 + 4) % len(nombres)]
            grupo = GRUPOS_PLANTEL[(i - 1) % len(GRUPOS_PLANTEL)]
            usuarios_batch.append(
                {
                    "id_usuario": uid,
                    "nombre_completo": f"{ap1} {ap2} {nom1} {nom2}",
                    "rol": "alumno",
                    "grupo": grupo,
                    "correo": f"{uid.lower()}@cloudsabes.edu.mx",
                }
            )

        profesores_seed = [
            ("PROF-001", "Mtra. Sofía Herrera Campos", "profesor", "Docente Español", "s.herrera@cloudsabes.edu.mx"),
            ("PROF-002", "Prof. Ricardo Vega Mendoza", "profesor", "Docente Matemáticas", "r.vega@cloudsabes.edu.mx"),
            ("PROF-003", "Biol. Andrea Salinas Ortiz", "profesor", "Docente Ciencias Naturales", "a.salinas@cloudsabes.edu.mx"),
            ("PROF-004", "Lic. Miguel Ángel Torres Luna", "profesor", "Docente Historia", "m.torres@cloudsabes.edu.mx"),
            ("PROF-005", "Mtra. Gabriela Reyes Navarro", "profesor", "Docente Geografía", "g.reyes@cloudsabes.edu.mx"),
            ("PROF-006", "Lic. Eduardo Paredes Silva", "profesor", "Docente Formación Cívica", "e.paredes@cloudsabes.edu.mx"),
            ("PROF-007", "Prof. Daniel Castro Domínguez", "profesor", "Docente Inglés", "d.castro@cloudsabes.edu.mx"),
            ("PROF-008", "Mtra. Valeria Fuentes Morales", "profesor", "Docente Artes", "v.fuentes@cloudsabes.edu.mx"),
            ("PROF-009", "Prof. Javier Ortega Carrillo", "profesor", "Docente Educación Física", "j.ortega@cloudsabes.edu.mx"),
            ("PROF-010", "Mtra. Elena Navarro Quiroz", "profesor", "Docente Filosofía", "e.navarro@cloudsabes.edu.mx"),
            ("PROF-011", "Ing. Mauricio Delgado Ríos", "profesor", "Docente Tecnología", "m.delgado@cloudsabes.edu.mx"),
            ("PROF-012", "Lic. Karla Méndez Rosales", "profesor", "Docente Vida Saludable", "k.mendez@cloudsabes.edu.mx"),
        ]
        for uid, nombre, rol, grupo, correo in profesores_seed:
            usuarios_batch.append(
                {
                    "id_usuario": uid,
                    "nombre_completo": nombre,
                    "rol": rol,
                    "grupo": grupo,
                    "correo": correo,
                }
            )

        self._executemany(
            """
            INSERT INTO usuarios (id_usuario, nombre_completo, rol, grupo, correo)
            VALUES (:id_usuario, :nombre_completo, :rol, :grupo, :correo)
            """,
            usuarios_batch,
        )

        materias_seed = [
            ("ESP-101", "Español", "PROF-001"),
            ("MAT-101", "Matemáticas", "PROF-002"),
            ("CIE-101", "Ciencias Naturales", "PROF-003"),
            ("HIS-101", "Historia", "PROF-004"),
            ("GEO-101", "Geografía", "PROF-005"),
            ("FCE-101", "Formación Cívica y Ética", "PROF-006"),
            ("ING-101", "Inglés", "PROF-007"),
            ("ART-101", "Artes", "PROF-008"),
            ("EDF-101", "Educación Física", "PROF-009"),
            ("FIL-101", "Filosofía", "PROF-010"),
            ("TEC-101", "Tecnología", "PROF-011"),
            ("VSA-101", "Vida Saludable", "PROF-012"),
        ]
        self._executemany(
            "INSERT INTO materias (clave, nombre, id_profesor) VALUES (:clave, :nombre, :id_profesor)",
            [{"clave": c, "nombre": n, "id_profesor": p} for c, n, p in materias_seed],
        )

        materias = self.listar_materias()
        ahora = datetime.now().strftime("%Y-%m-%d %H:%M")

        observaciones_pool = [
            "Excelente desempeño en clase",
            "Entrega puntual de actividades",
            "Buena participación y trabajo en equipo",
            "Dominio sólido de los temas",
            "Progreso constante durante el parcial",
        ]

        califs_batch: list[dict[str, Any]] = []
        for idx_alu in range(1, 501):
            uid = f"ALU-{idx_alu:03d}"
            for idx_mat, mat in enumerate(materias):
                base = 8.2 + ((idx_alu + idx_mat * 2) % 15) * 0.1
                p1 = round(min(10.0, base), 1)
                p2 = round(min(10.0, base + 0.2), 1)
                p3 = round(min(10.0, base + 0.3), 1)
                prom = round((p1 + p2 + p3) / 3, 2)
                obs = observaciones_pool[(idx_alu + idx_mat) % len(observaciones_pool)]
                califs_batch.append(
                    {
                        "id_alumno": uid,
                        "id_materia": mat["id_materia"],
                        "parcial_1": p1,
                        "parcial_2": p2,
                        "parcial_3": p3,
                        "promedio_final": prom,
                        "observaciones": obs,
                        "fecha_actualizacion": ahora,
                    }
                )

        self._executemany(
            """
            INSERT INTO calificaciones (
                id_alumno, id_materia, parcial_1, parcial_2, parcial_3,
                promedio_final, observaciones, fecha_actualizacion
            )
            VALUES (
                :id_alumno, :id_materia, :parcial_1, :parcial_2, :parcial_3,
                :promedio_final, :observaciones, :fecha_actualizacion
            )
            """,
            califs_batch,
        )

        mapa_mat = {m["clave"]: m["id_materia"] for m in materias}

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
            id_materia=mapa_mat["ESP-101"],
            id_profesor="PROF-001",
            titulo="Actividad 1: Ensayo de Comprensión Lectora",
            descripcion="Redactar un resumen de una cuartilla sobre la lectura de la semana.",
            fecha_limite="2026-12-08",
            nombre_pdf="Guia_Actividad_1_Espanol.pdf",
            pdf_bytes=pdf_t1,
        )
        self.crear_tarea(
            id_materia=mapa_mat["MAT-101"],
            id_profesor="PROF-002",
            titulo="Práctica 2: Ecuaciones Lineales",
            descripcion="Resolver la serie de ejercicios con procedimiento completo.",
            fecha_limite="2026-12-12",
            nombre_pdf="Practica_2_Matematicas.pdf",
            pdf_bytes=pdf_t2,
        )

        hoy_str = date.today().isoformat()
        asis_batch = [
            {
                "id_alumno": f"ALU-{i:03d}",
                "id_materia": mapa_mat["ESP-101"],
                "fecha": hoy_str,
                "estado": "Retardo" if i % 15 == 0 else "Presente",
                "registrado_por": "PROF-001",
            }
            for i in range(1, 501)
        ]
        self._executemany(
            """
            INSERT INTO asistencias (id_alumno, id_materia, fecha, estado, registrado_por)
            VALUES (:id_alumno, :id_materia, :fecha, :estado, :registrado_por)
            """,
            asis_batch,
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

    def listar_usuarios(self, rol: str | None = None, grupo: str | None = None) -> list[dict]:
        if rol and grupo:
            return self._query(
                """
                SELECT id_usuario, nombre_completo, rol, grupo, correo
                FROM usuarios
                WHERE rol = :rol AND grupo = :grupo
                ORDER BY id_usuario
                """,
                {"rol": rol, "grupo": grupo},
                fetch="all",
            )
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

    def contar_usuarios(self, rol: str) -> int:
        row = self._query(
            "SELECT COUNT(*) AS total FROM usuarios WHERE rol = :rol",
            {"rol": rol},
            fetch="one",
        )
        return int(row["total"]) if row else 0

    def listar_grupos(self) -> list[str]:
        rows = self._query(
            "SELECT DISTINCT grupo FROM usuarios WHERE rol = 'alumno' ORDER BY grupo",
            fetch="all",
        )
        return [r["grupo"] for r in rows] if rows else GRUPOS_PLANTEL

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

    def obtener_calificaciones_materia(self, id_materia: int, grupo: str | None = None) -> list[dict]:
        if grupo:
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
                WHERE a.rol = 'alumno' AND a.grupo = :grupo
                ORDER BY a.id_usuario
                """,
                {"id_materia": id_materia, "grupo": grupo},
                fetch="all",
            )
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

    def guardar_calificaciones_lote(self, id_materia: int, filas: list[dict[str, Any]]) -> None:
        """Guarda en lote las calificaciones modificadas de un grupo en Supabase."""
        fecha_act = datetime.now().strftime("%Y-%m-%d %H:%M")
        batch = []
        for f in filas:
            p1, p2, p3 = f["parcial_1"], f["parcial_2"], f["parcial_3"]
            notas = [n for n in (p1, p2, p3) if n is not None]
            promedio = round(sum(notas) / len(notas), 2) if notas else None
            batch.append(
                {
                    "id_alumno": f["id_alumno"],
                    "id_materia": id_materia,
                    "parcial_1": p1,
                    "parcial_2": p2,
                    "parcial_3": p3,
                    "promedio_final": promedio,
                    "observaciones": f.get("observaciones", "").strip(),
                    "fecha_actualizacion": fecha_act,
                }
            )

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
        self._executemany(sql, batch)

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
                u.grupo,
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
        batch = [
            {
                "id_alumno": id_alu,
                "id_materia": id_materia,
                "fecha": fecha,
                "estado": est,
                "registrado_por": registrado_por,
            }
            for id_alu, est in registros
        ]
        self._executemany(sql, batch)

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
