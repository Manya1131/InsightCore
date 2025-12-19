# agents/report_generator.py
import os
import io
from datetime import datetime

import matplotlib.pyplot as plt
import pandas as pd
import numpy as np
from matplotlib import cm
from PIL import Image as PILImage, ImageDraw, ImageFont
import re

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Image, Table, TableStyle, Flowable
)

from db.mongo_client import db


# ----------------- SMALL FAINT WATERMARK -----------------
class FaintWatermark(Flowable):
    def __init__(self, text="InsightCore"):
        super().__init__()
        self.text = text

    def draw(self):
        self.canv.saveState()
        self.canv.setFont("Helvetica-Bold", 18)
        self.canv.setFillColor(colors.HexColor("#F5F7FA"))
        page_w, page_h = A4
        self.canv.drawString(page_w - 180, page_h - 60, self.text)
        self.canv.restoreState()


# ----------------- SECTION DIVIDER -----------------
class SectionDivider(Flowable):
    def __init__(self, width_pct=1.0, thickness=1, color=colors.HexColor("#E6E9EE")):
        super().__init__()
        self.width_pct = width_pct
        self.thickness = thickness
        self.color = color

    def draw(self):
        page_w, _ = A4
        usable_w = page_w - 96
        x1 = 48
        x2 = x1 + usable_w * self.width_pct
        self.canv.setStrokeColor(self.color)
        self.canv.setLineWidth(self.thickness)
        self.canv.line(x1, 0, x2, 0)


# ================= REPORT GENERATOR AGENT =================
class ReportGeneratorAgent:
    def __init__(self):
        self.output_folder = "reports"
        os.makedirs(self.output_folder, exist_ok=True)

        self.styles = getSampleStyleSheet()
        self.styles.add(ParagraphStyle(name="ReportTitle", fontSize=34, alignment=1, leading=40, textColor=colors.HexColor("#0B2540")))
        self.styles.add(ParagraphStyle(name="CoverSub", fontSize=12, leading=14, alignment=1, textColor=colors.HexColor("#6B7280")))
        self.styles.add(ParagraphStyle(name="SectionTitle", fontSize=14, spaceBefore=12, spaceAfter=6, textColor=colors.HexColor("#0B2540"), leading=16))
        self.styles.add(ParagraphStyle(name="Body", fontSize=11, leading=16))
        self.styles.add(ParagraphStyle(name="Muted", fontSize=9, textColor=colors.HexColor("#6B7280"), leading=12))
        self.styles.add(ParagraphStyle(name="Subhead", fontSize=12, leading=14, textColor=colors.HexColor("#0B2540")))

        self._apply_plot_style()
        self.base_font = "Helvetica"

    # ----------------- Plot Style -----------------
    def _apply_plot_style(self):
        try:
            plt.style.use("seaborn-v0_8-darkgrid")
        except Exception:
            pass

    # ----------------- DB Fetch -----------------
    def _get_data(self, query):
        q = query.lower().strip()
        articles = list(db["articles"].find({"query": q}))
        trend = db["trends"].find_one({"query": q}, sort=[("date", -1)])
        competitor = db["competitor_activity"].find_one({"query": q}, sort=[("date", -1)])
        strategy = db["strategies"].find_one({"query": q}, sort=[("date", -1)])
        return articles, trend, competitor, strategy

    # ----------------- Helpers -----------------
    def _clean_lines(self, text):
        """
        Normalize text into a list of lines suitable for bullet output.
        Handles • bullets, hyphens, en/em-dashes, and numbered lists like '1.' or '1)'.
        Returns an empty list when input is falsy.
        """
        if not text:
            return []
        # Normalize common bullet markers to newlines
        t = text
        # Replace explicit asterisk bullets with newlines
        t = t.replace("*", "\n")
        # replace numbered list markers (e.g., '1. ', '2) ')
        t = re.sub(r"(?m)^\s*\d+[\.)]\s+", "\n", t)
        # replace bullets and dashes with newline
        t = t.replace("•", "\n")
        t = t.replace("- ", "\n")
        t = t.replace("– ", "\n")
        t = t.replace("— ", "\n")
        # Split long paragraphs into sentences if we still have a single long line
        # This helps when the source text is a long paragraph with multiple trend points.
        t = re.sub(r"\n+", "\n", t)
        stripped = t.strip()
        # If there's only one logical block and it contains multiple sentences, split by sentence enders
        if stripped and "\n" not in stripped and len(stripped) > 120 and re.search(r"[\.\?!]\s+", stripped):
            parts = [p.strip() for p in re.split(r'(?<=[\.\?!])\s+', stripped) if p.strip()]
            # return parts directly (they will be trimmed below)
            lines = parts
        else:
            lines = [l.strip() for l in t.split("\n") if l.strip()]
        return lines

    def _bullets(self, lines):
        """Return a list of Flowables (Paragraph + Spacer) for given lines."""
        if not lines:
            return [Paragraph("No data available.", self.styles["Body"]), Spacer(1, 8)]
        flow = []
        bullet_style = ParagraphStyle(name="BulletList", parent=self.styles["Body"], leftIndent=12, leading=14)
        for l in lines:
            flow.append(Paragraph(f"• {l}", bullet_style))
            flow.append(Spacer(1, 6))
        return flow

    def _numbered(self, lines):
        """Return numbered list Flowables."""
        if not lines:
            return [Paragraph("No data available.", self.styles["Body"]), Spacer(1, 8)]
        flow = []
        num_style = ParagraphStyle(name="NumberList", parent=self.styles["Body"], leftIndent=6, leading=14)
        for i, l in enumerate(lines, 1):
            flow.append(Paragraph(f"{i}. {l}", num_style))
            flow.append(Spacer(1, 6))
        return flow

    # ----------------- KPI Image -----------------
    def _make_kpi_image(self, total_articles, avg_sentiment):
        img = PILImage.new("RGB", (800, 140), (255, 255, 255))
        draw = ImageDraw.Draw(img)
        draw.text((30, 40), f"Articles: {total_articles}", fill=(0, 0, 0))
        draw.text((400, 40), f"Avg Sentiment: {avg_sentiment or 'N/A'}", fill=(0, 0, 0))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        return buf

    # ----------------- Charts -----------------
    def _grouped_competitor_bytes(self, brand_label, brand_avg, comp_avgs, title):
        labels = [brand_label] + [c[0] for c in comp_avgs]
        scores = [brand_avg] + [c[1] or 0.0 for c in comp_avgs]

        fig, ax = plt.subplots(figsize=(7, 3))
        ax.bar(labels, scores)
        ax.set_ylim(-1, 1)
        ax.set_title(title)
        buf = io.BytesIO()
        fig.savefig(buf, format="png", bbox_inches="tight")
        plt.close(fig)
        buf.seek(0)
        return buf

    def _pie_bytes(self, df):
        counts = df["sentiment_label"].value_counts()
        fig, ax = plt.subplots()
        ax.pie(counts.values, labels=counts.index, autopct="%1.1f%%")
        buf = io.BytesIO()
        fig.savefig(buf, format="png")
        plt.close(fig)
        buf.seek(0)
        return buf

    def _line_bytes(self, df):
        # Create a clearer time-series plot with markers, date formatting and slightly higher DPI
        try:
            import matplotlib.dates as mdates
        except Exception:
            mdates = None

        fig, ax = plt.subplots(figsize=(8, 2.5), dpi=120)
        try:
            plot_df = df.dropna(subset=["publishedAt", "sentiment_score"]).sort_values("publishedAt")
            if plot_df.empty:
                ax.text(0.5, 0.5, "No time-series data", ha="center", va="center")
            else:
                ax.plot(plot_df["publishedAt"], plot_df["sentiment_score"], marker='o', linewidth=1, markersize=4, alpha=0.9)
                # rolling average to smooth noisy lines when many datapoints
                if len(plot_df) >= 5:
                    try:
                        rolling = plot_df.set_index("publishedAt")["sentiment_score"].rolling("3D").mean()
                        ax.plot(rolling.index, rolling.values, color="#1f77b4", linewidth=1, alpha=0.6)
                    except Exception:
                        pass
                ax.axhline(0, color="gray", linewidth=0.6, alpha=0.6)
                ax.set_ylabel("Sentiment")
                ax.set_ylim(-1, 1)
                if mdates is not None:
                    ax.xaxis.set_major_locator(mdates.AutoDateLocator())
                    ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(mdates.AutoDateLocator()))
                    fig.autofmt_xdate(rotation=25)
        except Exception:
            ax.text(0.5, 0.5, "Error plotting time-series", ha="center", va="center")

        ax.grid(alpha=0.25)
        buf = io.BytesIO()
        fig.savefig(buf, format="png", bbox_inches="tight", pad_inches=0.08)
        plt.close(fig)
        buf.seek(0)
        return buf

    # ----------------- Page Helpers -----------------
    def _add_page_num(self, canvas, doc):
        canvas.drawRightString(A4[0] - 40, 20, f"Page {canvas.getPageNumber()}")

    def _add_header(self, canvas, doc):
        canvas.drawString(40, A4[1] - 30, "InsightCore — Market Intelligence")

    def _draw_watermark(self, canvas):
        # lightweight watermark drawing (does not occupy flowable space)
        canvas.saveState()
        canvas.setFont("Helvetica-Bold", 18)
        canvas.setFillColor(colors.HexColor("#F5F7FA"))
        page_w, page_h = A4
        canvas.drawString(page_w - 180, page_h - 60, "InsightCore")
        canvas.restoreState()

    # ================= MAIN METHOD =================
    def generate_report(self, query):
        query = query.lower().strip()
        articles, trend, competitor_doc, strategy = self._get_data(query)

        filename = os.path.join(self.output_folder, f"{query}_market_report.pdf")
        doc = SimpleDocTemplate(filename, pagesize=A4)
        story = []

        # COVER
        story.append(Spacer(1, 18))
        story.append(Paragraph(query.title(), self.styles["ReportTitle"]))
        story.append(Spacer(1, 6))
        story.append(Paragraph("Market Intelligence & Competitive Sentiment Analysis", self.styles["CoverSub"]))
        story.append(Spacer(1, 12))

        # executive summary block (use one_liner if available else compose)
        exec_text = None
        if trend and trend.get("one_liner"):
            exec_text = trend.get("one_liner")
        elif trend and trend.get("summary"):
            # Prefer cleaned, sentence/bullet-split lines for the executive summary
            summary = trend.get("summary") or ""
            lines = self._clean_lines(summary)
            if lines:
                # If there are multiple lines, join with <br/> so ReportLab Paragraph renders them on separate lines
                if len(lines) == 1:
                    exec_text = lines[0]
                else:
                    # limit the number of lines to avoid huge header box
                    max_lines = 6
                    joined = "<br/>".join(lines[:max_lines])
                    if len(lines) > max_lines:
                        joined += "..."
                    exec_text = joined
            else:
                exec_text = (summary[:500] + "...") if len(summary) > 500 else summary
        else:
            parts = []
            if articles:
                parts.append(f"Based on {len(articles)} articles analyzed.")
            if competitor_doc and competitor_doc.get("summary"):
                parts.append("Competitor insights available.")
            if strategy and strategy.get("strategy_summary"):
                parts.append("Strategy recommendations provided.")
            exec_text = " ".join(parts) if parts else "AI-generated market overview for this query."

        # Executive summary box removed — trends are shown later in the report

        df = pd.DataFrame(articles) if articles else pd.DataFrame()
        if not df.empty:
            df["sentiment_label"] = df["sentiment"].apply(lambda s: s.get("label") if isinstance(s, dict) else None)
            df["sentiment_score"] = df["sentiment"].apply(lambda s: s.get("compound") if isinstance(s, dict) else None)
            df["publishedAt"] = pd.to_datetime(df.get("publishedAt"), errors="coerce")

            # KPI table (clean metrics display)
            try:
                avg_sent = df["sentiment_score"].mean()
            except Exception:
                avg_sent = None
            kpi_tbl = Table([
                [Paragraph("Articles analyzed", self.styles["Muted"]), Paragraph("Avg Sentiment (compound)", self.styles["Muted"])],
                [Paragraph(str(len(df)), self.styles["Body"]), Paragraph(f"{avg_sent:.2f}" if avg_sent is not None and not pd.isna(avg_sent) else "N/A", self.styles["Body"]) ]
            ], colWidths=[220, 220])
            kpi_tbl.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F8FAFB")),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#E6E9EE")),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ]))
            story.append(kpi_tbl)
            story.append(Spacer(1, 10))

            # Charts with captions side-by-side
            left = None
            right = None
            try:
                pie_buf = self._pie_bytes(df)
                left = Image(pie_buf, 180, 180)
                left.hAlign = 'CENTER'
            except Exception:
                left = None
            try:
                line_buf = self._line_bytes(df)
                # ensure embedded image width does not exceed the table column width
                right = Image(line_buf, 340, 170)
                right.hAlign = 'CENTER'
            except Exception:
                right = None

            if left and right:
                tbl = Table([[left, right]], colWidths=[200, 340])
                tbl.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
                story.append(tbl)
            elif left:
                story.append(left)
            elif right:
                story.append(right)

        # Competitor comparison
        if competitor_doc and competitor_doc.get("competitors"):
            comps = competitor_doc["competitors"]
            comp_avgs = []
            for c in comps:
                if not df.empty and "competitor" in df.columns:
                    scores = df[df["competitor"] == c]["sentiment_score"]
                    avg = scores.mean() if not scores.empty else None
                else:
                    avg = None
                comp_avgs.append((c, avg))

            try:
                buf = self._grouped_competitor_bytes(query.title(), (df["sentiment_score"].mean() if not df.empty else None), comp_avgs, "Brand vs Competitors")
                story.append(Paragraph("Brand vs Competitors", self.styles["Subhead"]))
                story.append(Image(buf, 480, 170))
            except Exception:
                pass

        # --- Sections: Trends, Competitor Highlights, Strategy
        story.append(Spacer(1, 8))

        story.append(Paragraph("Emerging Market Trends", self.styles["SectionTitle"]))
        trend_lines = self._clean_lines(trend.get("summary") if trend else "")
        if not trend_lines:
            story.append(Paragraph(trend.get("one_liner") if trend and trend.get("one_liner") else "No trend summary available.", self.styles["Body"]))
        elif len(trend_lines) == 1:
            story.append(Paragraph(trend_lines[0], self.styles["Body"]))
        else:
            story.extend(self._bullets(trend_lines))

        story.append(Spacer(1, 6))
        story.append(Paragraph("Competitor Highlights", self.styles["SectionTitle"]))
        comp_lines = self._clean_lines(competitor_doc.get("summary") if competitor_doc else "")
        if not comp_lines:
            story.append(Paragraph("No competitor highlights available.", self.styles["Body"]))
        elif len(comp_lines) == 1:
            story.append(Paragraph(comp_lines[0], self.styles["Body"]))
        else:
            story.extend(self._bullets(comp_lines))

        story.append(Spacer(1, 6))
        story.append(Paragraph("Strategic Recommendations", self.styles["SectionTitle"]))
        strat_lines = self._clean_lines(strategy.get("strategy_summary") if strategy else "")
        if not strat_lines:
            story.append(Paragraph("No strategy recommendations available. Run the Strategy Agent to generate them.", self.styles["Body"]))
        elif len(strat_lines) == 1:
            story.append(Paragraph(strat_lines[0], self.styles["Body"]))
        else:
            # Use numbered recommendations for a professional feel
            story.extend(self._numbered(strat_lines))

        # build PDF
        doc.build(
            story,
            onFirstPage=lambda c, d: (self._draw_watermark(c), self._add_page_num(c, d)),
            onLaterPages=lambda c, d: (self._add_header(c, d), self._draw_watermark(c), self._add_page_num(c, d)),
        )

        return filename
