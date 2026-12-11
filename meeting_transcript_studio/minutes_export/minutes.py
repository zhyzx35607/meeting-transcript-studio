"""将已有转写片段排版为适合中文打印的会议纪要 PDF。"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from datetime import date
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    KeepTogether,
    PageTemplate,
    Paragraph,
)

FONT_NAME = "STSong-Light"


def _text(value: object, label: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{label}必须是文字")
    return value.strip()


def _timecode(value: object) -> str:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError("转写片段时间无效")
    seconds = float(value)
    if not math.isfinite(seconds) or seconds < 0:
        raise ValueError("转写片段时间无效")
    total_seconds = int(seconds)
    hours, remainder = divmod(total_seconds, 3600)
    minutes, whole_seconds = divmod(remainder, 60)
    return f"{hours:02}:{minutes:02}:{whole_seconds:02}"


def _date_label(value: str | date | None) -> str:
    if value is None:
        value = date.today()
    if isinstance(value, date):
        return value.strftime("%Y年%m月%d日")
    if not isinstance(value, str):
        raise TypeError("会议日期必须是日期或 YYYY-MM-DD 文字")
    try:
        return date.fromisoformat(value).strftime("%Y年%m月%d日")
    except ValueError as error:
        raise ValueError("会议日期格式应为 YYYY-MM-DD") from error


def _segment_paragraphs(
    segment: Mapping[str, object],
    show_speakers: bool,
    show_timestamps: bool,
    styles: dict[str, ParagraphStyle],
) -> list[Paragraph]:
    text = _text(segment.get("text"), "片段正文")
    if not text:
        return []

    labels = []
    if show_timestamps:
        start = _timecode(segment.get("start"))
        end = _timecode(segment.get("end"))
        labels.append(f"{start}–{end}")
    if show_speakers:
        speaker = segment.get("speaker")
        speaker_label = speaker.strip() if isinstance(speaker, str) and speaker.strip() else "未标注"
        labels.append(escape(speaker_label))

    body = Paragraph(escape(text).replace("\n", "<br/>"), styles["transcript"])
    if not labels:
        return [body]

    heading = "　·　".join(labels)
    return [
        Paragraph(f"<font color='#7d756d'>{heading}</font>", styles["segment-meta"]),
        body,
    ]


def _draw_page(canvas: object, document: BaseDocTemplate) -> None:
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor("#e6e1da"))
    canvas.setLineWidth(0.5)
    canvas.line(20 * mm, 15 * mm, A4[0] - 20 * mm, 15 * mm)
    canvas.setFont(FONT_NAME, 8)
    canvas.setFillColor(colors.HexColor("#817970"))
    canvas.drawString(20 * mm, 10 * mm, "会议纪要")
    canvas.drawRightString(A4[0] - 20 * mm, 10 * mm, f"第 {document.page} 页")
    canvas.restoreState()


def render_minutes_pdf(
    meeting_name: str,
    segments: Iterable[Mapping[str, object]],
    summary: str = "",
    show_speakers: bool = True,
    show_timestamps: bool = True,
    meeting_date: str | date | None = None,
) -> bytes:
    """生成纪要 PDF 字节流，支持中文、分页和可选的说话人及时间戳。"""
    title = _text(meeting_name, "会议名称") or "未命名会议"
    summary_text = _text(summary, "会议摘要")
    if not isinstance(show_speakers, bool) or not isinstance(show_timestamps, bool):
        raise TypeError("段落显示选项必须是布尔值")
    if isinstance(segments, (str, bytes)):
        raise TypeError("转写片段必须是列表")

    segment_list = list(segments)
    if any(not isinstance(segment, Mapping) for segment in segment_list):
        raise TypeError("转写片段格式无效")

    pdfmetrics.registerFont(UnicodeCIDFont(FONT_NAME))
    page_width, page_height = A4
    output = BytesIO()
    document = BaseDocTemplate(
        output,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=19 * mm,
        bottomMargin=22 * mm,
        title=title,
        author="听记会议转写工作台",
        subject="会议纪要",
    )
    frame = Frame(
        document.leftMargin,
        document.bottomMargin,
        page_width - document.leftMargin - document.rightMargin,
        page_height - document.topMargin - document.bottomMargin,
        id="minutes",
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
    )
    document.addPageTemplates([PageTemplate(id="minutes", frames=[frame], onPage=_draw_page)])

    base_styles = getSampleStyleSheet()
    styles = {
        "title": ParagraphStyle(
            "MinutesTitle",
            parent=base_styles["Title"],
            fontName=FONT_NAME,
            fontSize=23,
            leading=31,
            alignment=TA_LEFT,
            textColor=colors.HexColor("#23211f"),
            spaceAfter=5 * mm,
        ),
        "date": ParagraphStyle(
            "MinutesDate",
            fontName=FONT_NAME,
            fontSize=10,
            leading=16,
            textColor=colors.HexColor("#706960"),
            spaceAfter=8 * mm,
        ),
        "section": ParagraphStyle(
            "MinutesSection",
            fontName=FONT_NAME,
            fontSize=13,
            leading=19,
            textColor=colors.HexColor("#38332e"),
            spaceBefore=3 * mm,
            spaceAfter=2 * mm,
        ),
        "summary": ParagraphStyle(
            "MinutesSummary",
            fontName=FONT_NAME,
            fontSize=10,
            leading=17,
            textColor=colors.HexColor("#393530"),
            backColor=colors.HexColor("#f5f3ef"),
            borderColor=colors.HexColor("#e9e5df"),
            borderWidth=0.5,
            borderPadding=8,
            spaceAfter=5 * mm,
            wordWrap="CJK",
        ),
        "segment-meta": ParagraphStyle(
            "MinutesSegmentMeta",
            fontName=FONT_NAME,
            fontSize=8.5,
            leading=13,
            spaceBefore=3 * mm,
            spaceAfter=0.7 * mm,
            wordWrap="CJK",
        ),
        "transcript": ParagraphStyle(
            "MinutesTranscript",
            fontName=FONT_NAME,
            fontSize=10,
            leading=17,
            textColor=colors.HexColor("#252320"),
            spaceAfter=1.5 * mm,
            wordWrap="CJK",
        ),
    }

    story = [
        Paragraph(escape(title), styles["title"]),
        Paragraph(f"会议日期　{_date_label(meeting_date)}", styles["date"]),
        Paragraph("会议摘要", styles["section"]),
        Paragraph(escape(summary_text).replace("\n", "<br/>") or "　", styles["summary"]),
        Paragraph("会议内容", styles["section"]),
    ]

    for segment in segment_list:
        paragraphs = _segment_paragraphs(
            segment, show_speakers, show_timestamps, styles
        )
        if paragraphs:
            story.append(KeepTogether(paragraphs))

    document.build(story)
    return output.getvalue()
