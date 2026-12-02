"""
Capa de Lógica de Negocio (equivalente a Cloud Functions en Actividad 44):
Generación dinámica de boletas oficiales y tareas de muestra en PDF.
"""
from io import BytesIO
from datetime import datetime
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    HRFlowable,
)


NAVY = colors.HexColor("#1B365D")
TEAL = colors.HexColor("#006847")
LIGHT_BG = colors.HexColor("#F1F5F9")
BORDER_GRAY = colors.HexColor("#CBD5E1")
TEXT_DARK = colors.HexColor("#1E293B")
TEXT_MUTED = colors.HexColor("#64748B")


def generar_boleta_pdf(
    alumno: dict,
    calificaciones: list[dict],
    resumen_asistencia: dict,
) -> bytes:
    """Genera la boleta oficial de calificaciones del alumno en formato PDF."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=1.8 * cm,
        leftMargin=1.8 * cm,
        topMargin=1.6 * cm,
        bottomMargin=1.6 * cm,
        title=f"Boleta_{alumno['id_usuario']}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "TitleCloudSabes",
        parent=styles["Heading1"],
        fontSize=16,
        textColor=NAVY,
        spaceAfter=2,
        fontName="Helvetica-Bold",
    )
    subtitle_style = ParagraphStyle(
        "SubtitleCloudSabes",
        parent=styles["Normal"],
        fontSize=10,
        textColor=TEAL,
        spaceAfter=10,
        fontName="Helvetica-Bold",
    )
    normal_style = ParagraphStyle(
        "BodyCloudSabes",
        parent=styles["Normal"],
        fontSize=9.5,
        textColor=TEXT_DARK,
        leading=13,
    )
    muted_style = ParagraphStyle(
        "MutedCloudSabes",
        parent=styles["Normal"],
        fontSize=8.5,
        textColor=TEXT_MUTED,
        leading=11,
    )

    elements = []

    # Encabezado institucional
    elements.append(Paragraph("PORTAL DE CONTROL ESCOLAR CLOUDSABES", title_style))
    elements.append(
        Paragraph(
            "CONALEP Plantel León II · Ciencia de Datos e Inteligencia Artificial · Boleta Oficial de Calificaciones",
            subtitle_style,
        )
    )
    elements.append(HRFlowable(width="100%", thickness=1.5, color=NAVY, spaceAfter=12))

    # Datos del estudiante
    fecha_emision = datetime.now().strftime("%d/%m/%Y %H:%M")
    info_data = [
        ["Matrícula / ID:", alumno["id_usuario"], "Grupo:", alumno["grupo"]],
        ["Nombre del Alumno:", alumno["nombre_completo"], "Correo:", alumno["correo"]],
        ["Fecha de Emisión:", fecha_emision, "Ciclo:", "Semestre 2026-2"],
    ]
    info_table = Table(info_data, colWidths=[3.2 * cm, 6.8 * cm, 2.5 * cm, 5.4 * cm])
    info_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), LIGHT_BG),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("TEXTCOLOR", (0, 0), (-1, -1), TEXT_DARK),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("BOX", (0, 0), (-1, -1), 0.75, BORDER_GRAY),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER_GRAY),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(info_table)
    elements.append(Spacer(1, 14))

    # Tabla de calificaciones
    table_rows = [
        ["Clave", "Materia", "Parcial 1", "Parcial 2", "Parcial 3", "Promedio", "Estatus"]
    ]

    promedios = []
    for c in calificaciones:
        p1 = f"{c['parcial_1']:.1f}" if c["parcial_1"] is not None else "-"
        p2 = f"{c['parcial_2']:.1f}" if c["parcial_2"] is not None else "-"
        p3 = f"{c['parcial_3']:.1f}" if c["parcial_3"] is not None else "-"
        prom_val = c["promedio_final"]
        if prom_val is not None:
            promedios.append(prom_val)
            prom_str = f"{prom_val:.1f}"
            estatus = "Aprobado" if prom_val >= 7.0 else "En riesgo"
        else:
            prom_str = "-"
            estatus = "Pendiente"

        table_rows.append(
            [
                c["clave"],
                Paragraph(c["materia"], normal_style),
                p1,
                p2,
                p3,
                prom_str,
                estatus,
            ]
        )

    grades_table = Table(
        table_rows,
        colWidths=[2.1 * cm, 6.2 * cm, 1.8 * cm, 1.8 * cm, 1.8 * cm, 2.0 * cm, 2.2 * cm],
        repeatRows=1,
    )
    grades_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 9),
                ("ALIGN", (0, 0), (-1, 0), "CENTER"),
                ("ALIGN", (2, 1), (-1, -1), "CENTER"),
                ("ALIGN", (0, 1), (0, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("FONTSIZE", (0, 1), (-1, -1), 9),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
                ("BOX", (0, 0), (-1, -1), 0.75, NAVY),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER_GRAY),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(grades_table)
    elements.append(Spacer(1, 14))

    # Resumen académico
    promedio_general = sum(promedios) / len(promedios) if promedios else 0.0
    total_asis = resumen_asistencia.get("total", 0)
    presentes = resumen_asistencia.get("presentes", 0)
    pct_asis = (presentes / total_asis * 100) if total_asis > 0 else 100.0

    summary_data = [
        [
            f"Promedio General: {promedio_general:.2f}",
            f"Asistencia Registrada: {pct_asis:.1f}% ({presentes}/{total_asis} sesiones)",
        ]
    ]
    summary_table = Table(summary_data, colWidths=[8.95 * cm, 8.95 * cm])
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#ECFDF5")),
                ("TEXTCOLOR", (0, 0), (-1, -1), TEAL),
                ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("BOX", (0, 0), (-1, -1), 0.8, TEAL),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ]
        )
    )
    elements.append(summary_table)
    elements.append(Spacer(1, 20))

    elements.append(
        Paragraph(
            "Documento generado automáticamente por la capa de lógica de negocio de CloudSabes. "
            "Válido para consulta académica interna del plantel.",
            muted_style,
        )
    )

    doc.build(elements)
    return buffer.getvalue()


def generar_tarea_pdf_ejemplo(titulo: str, materia: str, profesor: str, instrucciones: str, fecha_limite: str) -> bytes:
    """Genera un archivo PDF de ejemplo para las tareas precargadas en la base de datos."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=2.0 * cm,
        leftMargin=2.0 * cm,
        topMargin=1.8 * cm,
        bottomMargin=1.8 * cm,
    )
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("H1", parent=styles["Heading1"], fontSize=15, textColor=NAVY, spaceAfter=4)
    h2 = ParagraphStyle("H2", parent=styles["Normal"], fontSize=10, textColor=TEAL, fontName="Helvetica-Bold", spaceAfter=10)
    body = ParagraphStyle("Body", parent=styles["Normal"], fontSize=10.5, textColor=TEXT_DARK, leading=15)

    elements = [
        Paragraph("CLOUDSABES · GUÍA DE ACTIVIDAD ACADÉMICA", h1),
        Paragraph(f"Materia: {materia} | Docente: {profesor}", h2),
        HRFlowable(width="100%", thickness=1, color=NAVY, spaceAfter=12),
        Paragraph(f"<b>Título:</b> {titulo}", body),
        Spacer(1, 6),
        Paragraph(f"<b>Fecha límite de entrega:</b> {fecha_limite}", body),
        Spacer(1, 12),
        Paragraph("<b>Instrucciones:</b>", body),
        Spacer(1, 4),
        Paragraph(instrucciones, body),
        Spacer(1, 18),
        Paragraph(
            "<i>Sube tu evidencia en formato PDF o imagen desde tu portal de alumno CloudSabes.</i>",
            body,
        ),
    ]
    doc.build(elements)
    return buffer.getvalue()
