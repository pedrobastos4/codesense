"""Relatórios em JSON e PDF, montados só com dados gravados."""

from __future__ import annotations

import io
import re
from collections.abc import Sequence
from datetime import UTC, datetime
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models import AIReview, Analysis, AnalyzedFile, Dependency, Issue, Repository
from app.schemas.api import AnalysisDetail, EdgeOut, FileOut, IssueOut, ReviewOut

SEVERITY = {"critical": "Crítica", "high": "Alta", "medium": "Média", "low": "Baixa", "info": "Informativa"}
CATEGORY = {
    "complexity": "Complexidade", "size": "Tamanho", "duplication": "Duplicação", "naming": "Nomenclatura",
    "unused": "Código sem uso", "bad_practice": "Má prática", "lint": "Lint", "organization": "Organização",
    "architecture": "Arquitetura", "security": "Segurança",
}  # fmt: skip
CONFIDENCE = {"high": "alta", "medium": "média", "low": "baixa"}
SEVERITY_COLOR = {"critical": "#c2255c", "high": "#d9480f", "medium": "#b08900", "low": "#3b6fd4", "info": "#6b7280"}
MAX_PDF_ISSUES = 60
INK, MUTED, LINE, ACCENT = (colors.HexColor(c) for c in ("#171a2b", "#5c6178", "#d9dbe6", "#6c4df6"))


def build_json(repository: Repository, analysis: Analysis, issues: Sequence[Issue], files: Sequence[AnalyzedFile],
               edges: Sequence[Dependency], review: AIReview | None) -> dict:  # fmt: skip
    return {
        "report_version": 1,
        "generated_at": datetime.now(UTC).isoformat(),
        "repository": {
            "name": repository.name,
            "source_type": repository.source_type,
            "url": repository.source_ref if repository.source_type == "github" else None,
        },
        "analysis": AnalysisDetail.model_validate(analysis).model_dump(
            mode="json", exclude={"severity", "category_scores", "limitations", "stage", "progress", "error"}
        ),
        "deterministic_findings": [IssueOut.model_validate(i).model_dump(mode="json") for i in issues],
        "files": [FileOut.model_validate(f).model_dump(mode="json") for f in files],
        "dependencies": [EdgeOut.model_validate(e).model_dump(mode="json") for e in edges],
        "ai_recommendations": ReviewOut.model_validate(review).model_dump(mode="json") if review else None,
        "limitations": analysis.limitations,
    }


def _clean(text: object) -> str:
    """A fonte padrão do PDF cobre só cp1252."""
    value = str(text).replace("→", ">").replace("\t", "    ")
    return escape(value.encode("cp1252", "replace").decode("cp1252"))


def _style(name: str, **options) -> ParagraphStyle:
    base = {"fontName": "Helvetica", "fontSize": 9.5, "leading": 13.5, "textColor": INK}
    return ParagraphStyle(name, **(base | options))


BODY = _style("body", spaceAfter=4)
SMALL = _style("small", fontSize=8, leading=11, textColor=MUTED)
TITLE = _style("title", fontName="Helvetica-Bold", fontSize=24, leading=29)
H2 = _style("h2", fontName="Helvetica-Bold", fontSize=14, leading=18, spaceBefore=14, spaceAfter=6)
H3 = _style("h3", fontName="Helvetica-Bold", fontSize=10, leading=13.5)
CODE = _style("code", fontName="Courier", fontSize=7.3, leading=9.6, backColor=colors.HexColor("#f3f4f9"),
              borderPadding=4, spaceBefore=5, spaceAfter=7)  # fmt: skip
SCORE = _style("score", fontName="Helvetica-Bold", fontSize=34, leading=38, textColor=ACCENT, alignment=TA_CENTER)
CENTER = _style("center", fontSize=8, leading=11, textColor=MUTED, alignment=TA_CENTER)


def _table(rows: list[list], widths: list[float]) -> Table:
    body = [[cell if hasattr(cell, "wrap") else Paragraph(_clean(cell), BODY) for cell in row] for row in rows]
    table = Table(body, colWidths=[w * mm for w in widths], hAlign="LEFT", repeatRows=1)
    table.setStyle(
        TableStyle([
            ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f3f4f9")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ])
    )  # fmt: skip
    return table


def _code(text: str) -> Paragraph:
    lines = [line[:115] for line in text.split("\n")[:12]]
    body = "<br/>".join(re.sub(r"^ +", lambda m: "&nbsp;" * len(m[0]), _clean(line)) for line in lines)
    return Paragraph(body, CODE)


def _location(issue: Issue) -> str:
    if issue.start_line is None:
        return issue.path
    end = f"-{issue.end_line}" if issue.end_line and issue.end_line != issue.start_line else ""
    return f"{issue.path}:{issue.start_line}{end}"


def _share(value: float) -> str:
    return "<1%" if 0 < value < 0.01 else f"{value:.0%}"


def _number(value: float | None, suffix: str = "") -> str:
    return "sem dados" if value is None else f"{value:g}".replace(".", ",") + suffix


def _overview(repository: Repository, analysis: Analysis) -> list:
    metrics, quality = analysis.metrics, analysis.quality or {}
    ratio = metrics.get("duplication_ratio")
    score = "–" if analysis.score is None else f"{analysis.score:.0f}"
    facts = _table([
        ["Informação", "Valor"],
        ["Origem", repository.source_ref if repository.source_type == "github" else
            {"upload": "Arquivo .zip enviado", "local": "Projeto local"}[repository.source_type]],
        ["Commit", (analysis.commit_sha or "não disponível")[:12]],
        ["Arquivos e diretórios", f"{analysis.file_count} arquivos em {analysis.dir_count} diretórios"],
        ["Linhas de código", f"{analysis.sloc:,}".replace(",", ".")],
        ["Linguagens", ", ".join(f"{x['name']} {_share(x['share'])}" for x in analysis.languages if x["is_code"]) or "–"],
        ["Frameworks", ", ".join(f["name"] for f in analysis.frameworks) or "nenhum identificado"],
    ], [42, 88])  # fmt: skip
    score_box = Table([[Paragraph(score, SCORE)], [Paragraph(f"Quality Score de 0 a 100<br/>Conceito {analysis.grade or '–'}", CENTER)]],
                      colWidths=[40 * mm])  # fmt: skip
    head = Table([[facts, score_box]], colWidths=[133 * mm, 41 * mm])
    head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    return [
        Paragraph(_clean(repository.name), TITLE),
        Paragraph(
            f"Relatório de qualidade de código · análise de {analysis.created_at:%d/%m/%Y %H:%M} UTC · "
            f"motor {analysis.engine_version}", SMALL,
        ),
        Spacer(1, 12), head,
        Paragraph("Composição da nota", H2),
        _table([["Categoria", "Nota", "Peso", "O que é medido"], *(
            [c["label"], _number(c["score"]), f"{c['weight']:.0%}", c["measure"]] for c in quality.get("categories", [])
        )], [36, 18, 16, 104]),
        Paragraph("Métricas", H2),
        _table([["Métrica", "Valor"],
            ["Funções", metrics.get("function_count")],
            ["Complexidade ciclomática média", _number(metrics.get("avg_complexity"))],
            ["Complexidade ciclomática máxima", _number(metrics.get("max_complexity"))],
            ["Linhas duplicadas", _number(None if ratio is None else round(ratio * 100, 1), "%")],
            ["Maintainability Index médio (Radon, só Python)", _number(metrics.get("maintainability_index"))],
            ["Achados", " · ".join(f"{SEVERITY[k]}: {metrics['severity'][k]}" for k in SEVERITY if metrics["severity"].get(k)) or "nenhum"],
        ], [90, 84]),
        Paragraph("Principais fontes de dívida técnica", H2),
        _table([["Fonte", "Ocorrências", "Parte da penalidade"], *(
            [d["label"], d["count"], f"{d['share']:.0%}"] for d in quality.get("debt_by_rule", [])[:8]
        )], [104, 30, 40]),
    ]  # fmt: skip


def _architecture(analysis: Analysis, files: Sequence[AnalyzedFile], edges: Sequence[Dependency]) -> list:
    connected = sorted(files, key=lambda f: -(f.fan_in + f.fan_out))[:10]
    connected = [f for f in connected if f.fan_in + f.fan_out]
    story: list = [
        Paragraph("Arquitetura e dependências", H2),
        Paragraph(f"{len(edges)} dependências internas extraídas dos imports; {len(analysis.cycles)} ciclos.", BODY),
    ]
    if connected:
        story.append(_table([["Módulo", "Importado por", "Importa", "Instabilidade"], *(
            [f.path, f.fan_in, f.fan_out, _number(f.instability)] for f in connected
        )], [98, 28, 22, 26]))  # fmt: skip
    for cycle in analysis.cycles[:10]:
        story.append(Paragraph(f"<b>Ciclo:</b> {_clean(' → '.join([*cycle, cycle[0]]))}", BODY))
    if analysis.external_dependencies:
        names = ", ".join(sorted({d["name"] for d in analysis.external_dependencies})[:60])
        story.append(Paragraph(f"<b>Dependências externas declaradas:</b> {_clean(names)}", BODY))
    return story


def _findings(issues: Sequence[Issue]) -> list:
    story: list = [
        Paragraph("Achados da análise estática", H2),
        Paragraph("Resultados determinísticos, produzidos por ferramentas e não por IA.", SMALL),
    ]
    if not issues:
        story.append(Paragraph("Nenhum achado.", BODY))
    for issue in issues[:MAX_PDF_ISSUES]:
        color = SEVERITY_COLOR[issue.severity]
        block = [
            Spacer(1, 6),
            Paragraph(f'<font color="{color}">{SEVERITY[issue.severity]}</font> · {_clean(issue.title)}', H3),
            Paragraph(
                f"{_clean(_location(issue))} · {CATEGORY[issue.category]} · {_clean(issue.rule_id)} · "
                f"confiança {CONFIDENCE[issue.confidence]}", SMALL,
            ),
            Paragraph(_clean(issue.message), BODY),
        ]  # fmt: skip
        if issue.evidence:
            block.append(_code(issue.evidence))
        story.append(KeepTogether(block))
    if len(issues) > MAX_PDF_ISSUES:
        story.append(Paragraph(
            f"O PDF mostra os {MAX_PDF_ISSUES} achados mais graves de {len(issues)}. O relatório JSON traz todos.", BODY
        ))  # fmt: skip
    return story


def _ai(review: AIReview | None) -> list:
    story: list = [Paragraph("Recomendações geradas por IA", H2)]
    if review is None:
        return [*story, Paragraph("Nenhuma revisão com IA foi gerada para esta análise.", BODY)]
    story += [
        Paragraph(
            f"Sugestões do modelo {_clean(review.model)}. Podem conter erros e precisam de revisão humana.", SMALL
        ),
        Paragraph(_clean(review.summary), BODY),
    ]
    for item in review.recommendations:
        block = [
            Spacer(1, 6),
            Paragraph(f"{item.priority}. {_clean(item.title)}", H3),
            Paragraph(f"{_clean(_location(item.issue))} · confiança {CONFIDENCE[item.confidence]}", SMALL),
            Paragraph(_clean(item.explanation), BODY),
            Paragraph(f"<b>Consequência:</b> {_clean(item.consequence)}", BODY),
            Paragraph(f"<b>Recomendação:</b> {_clean(item.recommendation)}", BODY),
        ]
        if item.example:
            block.append(_code(item.example))
        story.append(KeepTogether(block))
    return story


def _footer(canvas, document) -> None:
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, 10 * mm, "CodeSense")
    canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Página {document.page}")
    canvas.restoreState()


def build_pdf(repository: Repository, analysis: Analysis, issues: Sequence[Issue], files: Sequence[AnalyzedFile],
              edges: Sequence[Dependency], review: AIReview | None) -> bytes:  # fmt: skip
    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm, bottomMargin=18 * mm,
        title=f"CodeSense: {repository.name}", author="CodeSense",
    )  # fmt: skip
    story = [
        *_overview(repository, analysis), *_architecture(analysis, files, edges), PageBreak(), *_findings(issues),
        *_ai(review), Paragraph("Limitações desta análise", H2),
        *(Paragraph(f"• {_clean(note)}", BODY) for note in analysis.limitations),
    ]  # fmt: skip
    document.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buffer.getvalue()
