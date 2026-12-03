"""
Portal de Control Escolar CloudSabes
Implementación en Streamlit Community Cloud conectada a Supabase (PostgreSQL).
"""
from datetime import date
import pandas as pd
import streamlit as st

from database import DatabaseManager
from pdf_generator import generar_boleta_pdf


st.set_page_config(
    page_title="CloudSabes · Control Escolar",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ------------------------------------------------------------------
# Estilos Académicos Personalizados
# ------------------------------------------------------------------
st.markdown(
    """
    <style>
    .stApp {
        background-color: #F4F7FB;
    }
    .cloud-header {
        background: linear-gradient(135deg, #1B365D 0%, #0F4C5C 60%, #006847 100%);
        padding: 1.5rem 2rem;
        border-radius: 14px;
        color: #FFFFFF;
        margin-bottom: 1.25rem;
        box-shadow: 0 6px 18px rgba(27, 54, 93, 0.16);
    }
    .cloud-header h1 {
        margin: 0;
        font-size: 1.75rem;
        font-weight: 700;
        letter-spacing: -0.02em;
        color: #FFFFFF;
    }
    .cloud-header p {
        margin: 0.35rem 0 0 0;
        font-size: 0.95rem;
        color: #E2E8F0;
    }
    .kpi-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-top: 4px solid #1B365D;
        border-radius: 12px;
        padding: 1rem 1.15rem;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
    }
    .kpi-card.green {
        border-top-color: #006847;
    }
    .kpi-label {
        font-size: 0.8rem;
        font-weight: 600;
        text-transform: uppercase;
        color: #64748B;
        letter-spacing: 0.04em;
    }
    .kpi-value {
        font-size: 1.65rem;
        font-weight: 700;
        color: #1B365D;
        margin-top: 0.25rem;
    }
    .task-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-left: 5px solid #006847;
        border-radius: 10px;
        padding: 1rem 1.25rem;
        margin-bottom: 0.85rem;
        box-shadow: 0 2px 6px rgba(15, 23, 42, 0.03);
    }
    .badge-rol {
        display: inline-block;
        padding: 0.2rem 0.65rem;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 600;
        background-color: rgba(255, 255, 255, 0.18);
        color: #FFFFFF;
        margin-bottom: 0.4rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource
def get_db() -> DatabaseManager:
    db = DatabaseManager()
    db.init_db()
    return db


db = get_db()

if "usuario" not in st.session_state:
    st.session_state.usuario = None


def cerrar_sesion() -> None:
    st.session_state.usuario = None
    st.rerun()


# ------------------------------------------------------------------
# Barra Lateral: Sesión Activa
# ------------------------------------------------------------------
with st.sidebar:
    if st.session_state.usuario:
        u = st.session_state.usuario
        st.markdown(f"**Sesión activa:** {u['nombre_completo']}")
        st.caption(f"ID: `{u['id_usuario']}` · Grupo: {u['grupo']}")
        st.caption(f"BD: {db.backend_label}")
        if st.button("Cerrar sesión", use_container_width=True):
            cerrar_sesion()


# ------------------------------------------------------------------
# Pantalla de Acceso (Alumno o Profesor)
# ------------------------------------------------------------------
if st.session_state.usuario is None:
    st.markdown(
        """
        <div class="cloud-header">
            <span class="badge-rol">CloudSABES</span>
            <h1>🎓 Portal de Control Escolar CloudSabes</h1>
            <p>Plataforma académica para consulta de calificaciones, boletas PDF, tareas y registro de asistencias.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    col_izq, col_centro, col_der = st.columns([1, 1.5, 1])
    with col_centro:
        with st.container(border=True):
            st.subheader("Iniciar Sesión")
            st.write("Selecciona tu perfil e ingresa tu identificador institucional.")

            rol_elegido = st.radio(
                "Tipo de usuario",
                options=["alumno", "profesor"],
                format_func=lambda r: "🎒 Alumno" if r == "alumno" else "👨‍🏫 Profesor",
                horizontal=True,
            )

            placeholder_id = "Ej. ALU-001" if rol_elegido == "alumno" else "Ej. PROF-001"
            with st.form("form_login"):
                id_input = st.text_input(
                    "Identificador institucional",
                    placeholder=placeholder_id,
                )
                entrar = st.form_submit_button(
                    "Ingresar al Portal",
                    type="primary",
                    use_container_width=True,
                )

                if entrar:
                    if not id_input.strip():
                        st.warning("Ingresa tu identificador para continuar.")
                    else:
                        user = db.autenticar_usuario(id_input, rol_elegido)
                        if user:
                            st.session_state.usuario = user
                            st.rerun()
                        else:
                            st.error(
                                f"No se encontró un {rol_elegido} con el identificador `{id_input.strip().upper()}`."
                            )

        with st.expander("🔑 Identificadores de prueba precargados"):
            st.markdown(
                "**Alumnos (500 registrados en grados 1°, 2° y 3° grupos A, B y C):**\n"
                "- `ALU-001` — Martínez López Diego Alejandro (1A)\n"
                "- `ALU-002` — Hernández Cruz Camila Sofía (1B)\n"
                "- `ALU-003` — García Ramírez Mateo Sebastián (2A)\n"
                "- `ALU-004` — López Sánchez Renata Valentina (2B)\n"
                "- `ALU-005` — Rodríguez Flores Emiliano Gael (3A)\n\n"
                "**Profesores:**\n"
                "- `PROF-001` — Mtra. Sofía Herrera Campos (Español)\n"
                "- `PROF-002` — Prof. Ricardo Vega Mendoza (Matemáticas)\n"
                "- `PROF-003` — Biol. Andrea Salinas Ortiz (Ciencias)\n"
                "- `PROF-004` — Lic. Miguel Ángel Torres Luna (Historia)\n"
                "- `PROF-005` — Mtra. Gabriela Reyes Navarro (Geografía)"
            )
    st.stop()


# ------------------------------------------------------------------
# PORTAL DEL ALUMNO
# ------------------------------------------------------------------
usuario = st.session_state.usuario

if usuario["rol"] == "alumno":
    st.markdown(
        f"""
        <div class="cloud-header">
            <span class="badge-rol">PORTAL DEL ALUMNO · {usuario['id_usuario']} · GRUPO {usuario['grupo']}</span>
            <h1>Bienvenido, {usuario['nombre_completo']}</h1>
            <p>Consulta tus calificaciones, descarga tu boleta oficial en PDF, revisa tareas y sube tus evidencias.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    califs = db.obtener_calificaciones_alumno(usuario["id_usuario"])
    tareas = db.listar_tareas()
    resumen_asis = db.obtener_resumen_asistencia_alumno(usuario["id_usuario"])
    entregas = db.listar_entregas_alumno(usuario["id_usuario"])

    promedios_validos = [c["promedio_final"] for c in califs if c["promedio_final"] is not None]
    prom_general = sum(promedios_validos) / len(promedios_validos) if promedios_validos else 0.0

    k1, k2, k3, k4 = st.columns(4)
    k1.markdown(
        f'<div class="kpi-card"><div class="kpi-label">Promedio General</div>'
        f'<div class="kpi-value">{prom_general:.2f}</div></div>',
        unsafe_allow_html=True,
    )
    k2.markdown(
        f'<div class="kpi-card green"><div class="kpi-label">Asistencia</div>'
        f'<div class="kpi-value">{resumen_asis["porcentaje"]:.1f}%</div></div>',
        unsafe_allow_html=True,
    )
    k3.markdown(
        f'<div class="kpi-card"><div class="kpi-label">Tareas Activas</div>'
        f'<div class="kpi-value">{len(tareas)}</div></div>',
        unsafe_allow_html=True,
    )
    k4.markdown(
        f'<div class="kpi-card green"><div class="kpi-label">Evidencias Subidas</div>'
        f'<div class="kpi-value">{len(entregas)}</div></div>',
        unsafe_allow_html=True,
    )

    st.write("")
    tab_calif, tab_tareas, tab_asis = st.tabs(
        ["📊 Calificaciones y Boleta PDF", "📄 Tareas PDF y Subir Archivos", "🗓️ Mi Asistencia"]
    )

    with tab_calif:
        col_t, col_b = st.columns([3, 1.2])
        with col_t:
            st.subheader("Historial de Calificaciones")
        with col_b:
            boleta_bytes = generar_boleta_pdf(usuario, califs, resumen_asis)
            st.download_button(
                label="⬇️ Descargar Boleta Oficial (PDF)",
                data=boleta_bytes,
                file_name=f"Boleta_{usuario['id_usuario']}.pdf",
                mime="application/pdf",
                type="primary",
                use_container_width=True,
            )

        df_califs = pd.DataFrame(
            [
                {
                    "Clave": c["clave"],
                    "Materia": c["materia"],
                    "Docente": c["profesor"],
                    "Parcial 1": c["parcial_1"],
                    "Parcial 2": c["parcial_2"],
                    "Parcial 3": c["parcial_3"],
                    "Promedio": c["promedio_final"],
                    "Observaciones": c["observaciones"],
                }
                for c in califs
            ]
        )
        st.dataframe(
            df_califs,
            use_container_width=True,
            hide_index=True,
            column_config={
                "Parcial 1": st.column_config.NumberColumn(format="%.1f"),
                "Parcial 2": st.column_config.NumberColumn(format="%.1f"),
                "Parcial 3": st.column_config.NumberColumn(format="%.1f"),
                "Promedio": st.column_config.NumberColumn(format="%.2f"),
            },
        )

    with tab_tareas:
        col_list, col_up = st.columns([1.25, 1])

        with col_list:
            st.subheader("Tareas Asignadas (PDF)")
            if not tareas:
                st.info("No hay tareas publicadas por el momento.")
            for t in tareas:
                st.markdown(
                    f"""
                    <div class="task-card">
                        <strong>{t['titulo']}</strong><br/>
                        <span style="color:#64748B;font-size:0.85rem;">
                            {t['clave']} · {t['materia']} · Docente: {t['profesor']}
                        </span><br/>
                        <p style="margin:0.5rem 0 0.25rem 0;font-size:0.92rem;">{t['descripcion']}</p>
                        <span style="color:#006847;font-size:0.82rem;font-weight:600;">
                            Fecha límite: {t['fecha_limite']}
                        </span>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                pdf_data = db.obtener_pdf_tarea(t["id_tarea"])
                if pdf_data:
                    nombre_pdf, bytes_pdf = pdf_data
                    st.download_button(
                        label=f"📥 Descargar {nombre_pdf}",
                        data=bytes_pdf,
                        file_name=nombre_pdf,
                        mime="application/pdf",
                        key=f"dl_tarea_{t['id_tarea']}",
                    )

        with col_up:
            st.subheader("Subir Archivo Solicitado")
            with st.container(border=True):
                if tareas:
                    opciones_tareas = {
                        f"[{t['clave']}] {t['titulo']}": t["id_tarea"] for t in tareas
                    }
                    with st.form("form_entrega_alumno", clear_on_submit=True):
                        tarea_sel = st.selectbox("Selecciona la tarea", list(opciones_tareas.keys()))
                        tipo_doc = st.selectbox(
                            "Tipo de documento",
                            ["Tarea / Reporte PDF", "Evidencia Fotográfica", "Credencial / Acta"],
                        )
                        archivo_subido = st.file_uploader(
                            "Adjuntar archivo (PDF, PNG, JPG)",
                            type=["pdf", "png", "jpg", "jpeg"],
                        )
                        comentario = st.text_input("Comentario para el docente (opcional)")
                        enviar_archivo = st.form_submit_button(
                            "Subir Archivo", type="primary", use_container_width=True
                        )

                        if enviar_archivo:
                            if archivo_subido is None:
                                st.warning("Selecciona un archivo antes de enviar.")
                            else:
                                db.subir_entrega_alumno(
                                    id_tarea=opciones_tareas[tarea_sel],
                                    id_alumno=usuario["id_usuario"],
                                    nombre_archivo=archivo_subido.name,
                                    tipo_archivo=tipo_doc,
                                    archivo_bytes=archivo_subido.getvalue(),
                                    comentario=comentario,
                                )
                                st.success("Archivo guardado correctamente en CloudSabes.")
                                st.rerun()
                else:
                    st.info("Espera a que un profesor publique una tarea para subir archivos.")

            st.markdown("#### Mis Archivos Subidos")
            if entregas:
                df_ent = pd.DataFrame(
                    [
                        {
                            "Tarea": e["tarea"],
                            "Archivo": e["nombre_archivo"],
                            "Tipo": e["tipo_archivo"],
                            "Fecha": e["fecha_entrega"],
                            "Calif.": e["calificacion_tarea"] if e["calificacion_tarea"] is not None else "Sin revisar",
                        }
                        for e in entregas
                    ]
                )
                st.dataframe(df_ent, use_container_width=True, hide_index=True)
            else:
                st.caption("Aún no has subido archivos.")

    with tab_asis:
        st.subheader("Registro de Asistencia")
        asistencias = db.obtener_asistencias_alumno(usuario["id_usuario"])
        if asistencias:
            df_as = pd.DataFrame(asistencias)
            df_as.columns = ["Fecha", "Clave", "Materia", "Estado"]
            st.dataframe(df_as, use_container_width=True, hide_index=True)
        else:
            st.info("No tienes registros de asistencia todavía.")


# ------------------------------------------------------------------
# PORTAL DEL PROFESOR
# ------------------------------------------------------------------
else:
    st.markdown(
        f"""
        <div class="cloud-header">
            <span class="badge-rol">PORTAL DOCENTE · {usuario['id_usuario']} · {usuario['grupo']}</span>
            <h1>Bienvenido, {usuario['nombre_completo']}</h1>
            <p>Administra calificaciones por grupo, publica tareas en PDF, revisa entregas y registra asistencias.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    materias_prof = db.listar_materias(usuario["id_usuario"])
    total_alumnos = db.contar_usuarios("alumno")
    grupos_disponibles = db.listar_grupos()
    entregas_prof = db.listar_entregas_profesor(usuario["id_usuario"])
    tareas_prof = [
        t for t in db.listar_tareas() if t["id_materia"] in {m["id_materia"] for m in materias_prof}
    ]

    k1, k2, k3, k4 = st.columns(4)
    k1.markdown(
        f'<div class="kpi-card"><div class="kpi-label">Alumnos Totales</div>'
        f'<div class="kpi-value">{total_alumnos}</div></div>',
        unsafe_allow_html=True,
    )
    k2.markdown(
        f'<div class="kpi-card green"><div class="kpi-label">Grupos Activos</div>'
        f'<div class="kpi-value">{len(grupos_disponibles)}</div></div>',
        unsafe_allow_html=True,
    )
    k3.markdown(
        f'<div class="kpi-card"><div class="kpi-label">Tareas Publicadas</div>'
        f'<div class="kpi-value">{len(tareas_prof)}</div></div>',
        unsafe_allow_html=True,
    )
    k4.markdown(
        f'<div class="kpi-card green"><div class="kpi-label">Entregas Recibidas</div>'
        f'<div class="kpi-value">{len(entregas_prof)}</div></div>',
        unsafe_allow_html=True,
    )

    st.write("")
    if not materias_prof:
        st.warning("No tienes materias asignadas en este ciclo.")
        st.stop()

    mapa_materias = {f"[{m['clave']}] {m['nombre']}": m["id_materia"] for m in materias_prof}

    tab_p_calif, tab_p_tareas, tab_p_asis = st.tabs(
        ["📝 Subir Calificaciones", "📤 Subir Tareas PDF y Entregas", "✅ Registrar Asistencia"]
    )

    # ---- TAB 1: SUBIR CALIFICACIONES POR GRUPO ----
    with tab_p_calif:
        st.subheader("Captura de Calificaciones por Materia y Grupo")
        c_m1, c_g1 = st.columns([2, 1])
        with c_m1:
            mat_sel_label = st.selectbox(
                "Selecciona la materia",
                list(mapa_materias.keys()),
                key="sel_mat_calif",
            )
        with c_g1:
            grupo_calif = st.selectbox(
                "Grupo / Salón",
                grupos_disponibles,
                key="sel_grupo_calif",
            )

        id_mat_sel = mapa_materias[mat_sel_label]
        registros_calif = db.obtener_calificaciones_materia(id_mat_sel, grupo=grupo_calif)

        df_edit = pd.DataFrame(
            [
                {
                    "ID Alumno": r["id_alumno"],
                    "Alumno": r["alumno"],
                    "Grupo": r["grupo"],
                    "Parcial 1": r["parcial_1"],
                    "Parcial 2": r["parcial_2"],
                    "Parcial 3": r["parcial_3"],
                    "Observaciones": r["observaciones"],
                }
                for r in registros_calif
            ]
        )

        st.caption(
            f"Mostrando **{len(df_edit)} alumnos** del grupo **{grupo_calif}**. "
            "Edita las calificaciones (0.0 a 10.0) y presiona **Guardar Calificaciones**."
        )
        df_modificado = st.data_editor(
            df_edit,
            use_container_width=True,
            hide_index=True,
            disabled=["ID Alumno", "Alumno", "Grupo"],
            column_config={
                "Parcial 1": st.column_config.NumberColumn(min_value=0.0, max_value=10.0, step=0.1, format="%.1f"),
                "Parcial 2": st.column_config.NumberColumn(min_value=0.0, max_value=10.0, step=0.1, format="%.1f"),
                "Parcial 3": st.column_config.NumberColumn(min_value=0.0, max_value=10.0, step=0.1, format="%.1f"),
            },
            key=f"editor_calif_{id_mat_sel}_{grupo_calif}",
        )

        if st.button("💾 Guardar Calificaciones", type="primary"):
            filas_guardar = []
            for _, row in df_modificado.iterrows():
                filas_guardar.append(
                    {
                        "id_alumno": row["ID Alumno"],
                        "parcial_1": None if pd.isna(row["Parcial 1"]) else float(row["Parcial 1"]),
                        "parcial_2": None if pd.isna(row["Parcial 2"]) else float(row["Parcial 2"]),
                        "parcial_3": None if pd.isna(row["Parcial 3"]) else float(row["Parcial 3"]),
                        "observaciones": "" if pd.isna(row["Observaciones"]) else str(row["Observaciones"]),
                    }
                )
            db.guardar_calificaciones_lote(id_mat_sel, filas_guardar)
            st.success(f"Calificaciones del grupo {grupo_calif} guardadas correctamente.")
            st.rerun()

    # ---- TAB 2: SUBIR TAREAS PDF Y REVISAR ENTREGAS ----
    with tab_p_tareas:
        col_pub, col_rev = st.columns([1, 1.2])

        with col_pub:
            st.subheader("Publicar Nueva Tarea (PDF)")
            with st.container(border=True):
                with st.form("form_nueva_tarea", clear_on_submit=True):
                    mat_t_label = st.selectbox("Materia", list(mapa_materias.keys()))
                    titulo_t = st.text_input("Título de la tarea", placeholder="Ej. Práctica 4: Despliegue en la Nube")
                    desc_t = st.text_area("Instrucciones breves")
                    fecha_lim = st.date_input("Fecha límite", value=date.today())
                    pdf_t = st.file_uploader("Archivo guía en PDF", type=["pdf"])
                    btn_pub = st.form_submit_button("Publicar Tarea PDF", type="primary", use_container_width=True)

                    if btn_pub:
                        if not titulo_t.strip() or pdf_t is None:
                            st.warning("Completa el título y adjunta un archivo PDF.")
                        else:
                            db.crear_tarea(
                                id_materia=mapa_materias[mat_t_label],
                                id_profesor=usuario["id_usuario"],
                                titulo=titulo_t,
                                descripcion=desc_t or "Revisar el archivo PDF adjunto.",
                                fecha_limite=fecha_lim.isoformat(),
                                nombre_pdf=pdf_t.name,
                                pdf_bytes=pdf_t.getvalue(),
                            )
                            st.success("Tarea publicada correctamente.")
                            st.rerun()

        with col_rev:
            st.subheader("Entregas de Alumnos")
            if not entregas_prof:
                st.info("Aún no hay archivos subidos por los alumnos en tus materias.")
            else:
                for ent in entregas_prof:
                    with st.container(border=True):
                        c_info, c_act = st.columns([2, 1.2])
                        with c_info:
                            st.markdown(f"**{ent['alumno']}** (`{ent['id_alumno']}` · {ent['grupo']})")
                            st.caption(f"{ent['materia']} · {ent['tarea']}")
                            st.write(f"Archivo: `{ent['nombre_archivo']}` ({ent['tipo_archivo']})")
                            if ent["comentario"]:
                                st.caption(f"Comentario: {ent['comentario']}")
                        with c_act:
                            archivo_info = db.obtener_archivo_entrega(ent["id_entrega"])
                            if archivo_info:
                                nom_f, bytes_f = archivo_info
                                st.download_button(
                                    "⬇️ Descargar",
                                    data=bytes_f,
                                    file_name=nom_f,
                                    key=f"dl_ent_{ent['id_entrega']}",
                                    use_container_width=True,
                                )
                            nota_actual = float(ent["calificacion_tarea"]) if ent["calificacion_tarea"] is not None else 10.0
                            nueva_nota = st.number_input(
                                "Calif.",
                                min_value=0.0,
                                max_value=10.0,
                                value=nota_actual,
                                step=0.5,
                                key=f"nota_ent_{ent['id_entrega']}",
                            )
                            if st.button("Calificar", key=f"btn_cal_{ent['id_entrega']}", use_container_width=True):
                                db.calificar_entrega(ent["id_entrega"], nueva_nota)
                                st.success("Nota guardada.")
                                st.rerun()

    # ---- TAB 3: REGISTRAR ASISTENCIA POR GRUPO ----
    with tab_p_asis:
        st.subheader("Pase de Lista / Registro de Asistencia")
        c_m, c_g, c_f = st.columns([2, 1, 1.2])
        with c_m:
            mat_asis_label = st.selectbox(
                "Materia",
                list(mapa_materias.keys()),
                key="sel_mat_asis",
            )
        with c_g:
            grupo_asis = st.selectbox(
                "Grupo / Salón",
                grupos_disponibles,
                key="sel_grupo_asis",
            )
        with c_f:
            fecha_asis = st.date_input("Fecha de sesión", value=date.today(), key="fecha_asis")

        id_mat_asis = mapa_materias[mat_asis_label]
        fecha_str = fecha_asis.isoformat()
        alumnos_grupo = db.listar_usuarios(rol="alumno", grupo=grupo_asis)
        asistencias_previas = db.obtener_asistencias_materia_fecha(id_mat_asis, fecha_str)

        estados_posibles = ["Presente", "Retardo", "Falta", "Justificado"]
        with st.form("form_asistencia"):
            selecciones = []
            for alu in alumnos_grupo:
                estado_def = asistencias_previas.get(alu["id_usuario"], "Presente")
                c1, c2 = st.columns([2, 1.5])
                with c1:
                    st.markdown(f"**{alu['nombre_completo']}** · `{alu['id_usuario']}`")
                with c2:
                    est = st.selectbox(
                        f"Estado_{alu['id_usuario']}",
                        estados_posibles,
                        index=estados_posibles.index(estado_def),
                        label_visibility="collapsed",
                        key=f"asis_{id_mat_asis}_{grupo_asis}_{fecha_str}_{alu['id_usuario']}",
                    )
                selecciones.append((alu["id_usuario"], est))

            guardar_asis = st.form_submit_button(
                f"💾 Guardar Asistencia del Grupo {grupo_asis}",
                type="primary",
                use_container_width=True,
            )
            if guardar_asis:
                db.registrar_asistencia_lote(
                    id_materia=id_mat_asis,
                    fecha=fecha_str,
                    registros=selecciones,
                    registrado_por=usuario["id_usuario"],
                )
                st.success(f"Asistencia del grupo {grupo_asis} ({fecha_str}) guardada correctamente.")
                st.rerun()
