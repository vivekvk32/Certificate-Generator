import io
import json
import os
import re
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd
from flask import (Flask, flash, jsonify, redirect, render_template, request,
                   send_file, send_from_directory, url_for)
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.util import Inches
from reportlab.pdfgen import canvas as pdf_canvas
import zipfile

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
PROJECTS_DIR = BASE_DIR / "projects"
EXPORTS_DIR = BASE_DIR / "exports"
FONTS_DIR = BASE_DIR / "fonts"
UPLOADS_DIR = DATA_DIR / "uploads"

ALLOWED_KEY_RE = re.compile(r"^[A-Z0-9_]+$")

app = Flask(__name__)
app.secret_key = "bulk-certificate-maker"


def ensure_dirs() -> None:
    for d in [DATA_DIR, PROJECTS_DIR, EXPORTS_DIR, FONTS_DIR, UPLOADS_DIR]:
        d.mkdir(parents=True, exist_ok=True)


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DATA_DIR / "app.db")
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            created_at TEXT NOT NULL,
            template_path TEXT,
            layout_path TEXT
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS batches (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            created_at TEXT NOT NULL,
            excel_filename TEXT,
            status TEXT NOT NULL,
            output_dir TEXT,
            FOREIGN KEY(project_id) REFERENCES projects(id)
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS batch_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            batch_id INTEGER NOT NULL,
            row_index INTEGER NOT NULL,
            output_png_path TEXT,
            status TEXT NOT NULL,
            error_message TEXT,
            FOREIGN KEY(batch_id) REFERENCES batches(id)
        )
        """
    )
    conn.commit()
    conn.close()


def relpath(path: Path) -> str:
    return str(path.relative_to(BASE_DIR)).replace("\\", "/")


def abs_from_rel(rel: str) -> Path:
    return BASE_DIR / rel


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def get_project(project_id: int) -> Optional[sqlite3.Row]:
    conn = get_db()
    project = conn.execute(
        "SELECT * FROM projects WHERE id = ?", (project_id,)
    ).fetchone()
    conn.close()
    return project


def load_layout(project_id: int) -> Dict:
    project = get_project(project_id)
    if not project:
        raise FileNotFoundError("Project not found")
    layout_path = abs_from_rel(project["layout_path"])
    with open(layout_path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_layout(project_id: int, layout: Dict) -> None:
    project = get_project(project_id)
    if not project:
        raise FileNotFoundError("Project not found")
    layout_path = abs_from_rel(project["layout_path"])
    with open(layout_path, "w", encoding="utf-8") as f:
        json.dump(layout, f, indent=2)


def validate_layout(layout: Dict) -> List[str]:
    errors: List[str] = []
    if "canvas" not in layout:
        errors.append("Missing canvas definition")
    if "placeholders" not in layout or not isinstance(layout.get("placeholders"), list):
        errors.append("Missing placeholders array")
        return errors
    keys = []
    for ph in layout["placeholders"]:
        key = str(ph.get("key", "")).strip()
        if not key:
            errors.append("Placeholder key cannot be empty")
            continue
        if not ALLOWED_KEY_RE.match(key):
            errors.append(f"Invalid placeholder key: {key}")
        keys.append(key)
    if len(keys) != len(set(keys)):
        errors.append("Duplicate placeholder keys detected")
    return errors


def list_font_families() -> List[str]:
    families = set()
    if FONTS_DIR.exists():
        for p in FONTS_DIR.glob("*.ttf"):
            name = p.stem
            name = re.sub(r"[-_](Bold|Italic|BoldItalic|Regular)$", "", name, flags=re.I)
            families.add(name)
    defaults = ["Arial", "Times New Roman", "Courier New"]
    families.update(defaults)
    return sorted(families)


def find_font_path(family: str, bold: bool, italic: bool) -> Optional[Path]:
    if not FONTS_DIR.exists():
        return None
    variants = []
    if bold and italic:
        variants = ["BoldItalic", "Bold-Italic", "Bold_Italic", "BI"]
    elif bold:
        variants = ["Bold", "B"]
    elif italic:
        variants = ["Italic", "I"]
    else:
        variants = ["Regular", ""]

    candidates = []
    for p in FONTS_DIR.glob("*.ttf"):
        stem = p.stem.lower()
        if family.lower() in stem:
            candidates.append(p)

    for v in variants:
        for p in candidates:
            if v == "":
                return p
            if v.lower() in p.stem.lower():
                return p
    return candidates[0] if candidates else None


def load_font(family: str, size: int, bold: bool, italic: bool) -> ImageFont.FreeTypeFont:
    font_path = find_font_path(family, bold, italic)
    if font_path and font_path.exists():
        return ImageFont.truetype(str(font_path), size=size)
    for fallback in ["arial.ttf", "DejaVuSans.ttf"]:
        try:
            return ImageFont.truetype(fallback, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def parse_color(color_hex: str) -> Tuple[int, int, int]:
    color_hex = color_hex.strip().lstrip("#")
    if len(color_hex) == 3:
        color_hex = "".join([c * 2 for c in color_hex])
    try:
        return tuple(int(color_hex[i : i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return (0, 0, 0)


def apply_transform(value: str, mode: str) -> str:
    if mode == "upper":
        return value.upper()
    if mode == "lower":
        return value.lower()
    if mode == "title":
        return value.title()
    return value


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int) -> List[str]:
    if not text:
        return [""]
    words = text.split()
    if not words:
        return [""]
    lines: List[str] = []
    current = words[0]
    for word in words[1:]:
        test = current + " " + word
        if draw.textlength(test, font=font) <= max_width:
            current = test
        else:
            lines.append(current)
            current = word
    lines.append(current)

    # Handle long single words
    adjusted: List[str] = []
    for line in lines:
        if draw.textlength(line, font=font) <= max_width:
            adjusted.append(line)
            continue
        chunk = ""
        for ch in line:
            test = chunk + ch
            if draw.textlength(test, font=font) <= max_width:
                chunk = test
            else:
                if chunk:
                    adjusted.append(chunk)
                chunk = ch
        if chunk:
            adjusted.append(chunk)
    return adjusted


def measure_text_block(draw: ImageDraw.ImageDraw, lines: List[str], font: ImageFont.ImageFont, line_spacing: float) -> Tuple[int, int, List[int]]:
    widths = [int(draw.textlength(line, font=font)) for line in lines]
    max_width = max(widths) if widths else 0
    bbox = font.getbbox("Ag")
    line_height = bbox[3] - bbox[1]
    total_height = int(line_height * len(lines) * line_spacing)
    return max_width, total_height, widths


def render_text_on_image(
    img: Image.Image,
    placeholder: Dict,
    value: str,
) -> None:
    draw = ImageDraw.Draw(img)
    font_cfg = placeholder.get("font", {})
    size = int(font_cfg.get("size", 48))
    family = str(font_cfg.get("family", "Arial"))
    bold = bool(font_cfg.get("bold", False))
    italic = bool(font_cfg.get("italic", False))
    underline = bool(font_cfg.get("underline", False))
    color = parse_color(str(font_cfg.get("color", "#000000")))
    alignment = placeholder.get("alignment", "left")
    wrap = bool(placeholder.get("wrap", True))
    fit_mode = placeholder.get("fit_mode", "none")
    line_spacing = float(placeholder.get("line_spacing", 1.2))

    x = int(placeholder.get("x", 0))
    y = int(placeholder.get("y", 0))
    w = int(placeholder.get("width", 100))
    h = int(placeholder.get("height", 50))

    def make_lines(font: ImageFont.ImageFont) -> List[str]:
        if wrap:
            return wrap_text(draw, value, font, w)
        return [value]

    font = load_font(family, size, bold, italic)
    lines = make_lines(font)
    if fit_mode == "shrink":
        min_size = 8
        current_size = size
        while current_size > min_size:
            font = load_font(family, current_size, bold, italic)
            lines = make_lines(font)
            max_width, total_height, _ = measure_text_block(draw, lines, font, line_spacing)
            if max_width <= w and total_height <= h:
                break
            current_size -= 1
    else:
        max_width, total_height, _ = measure_text_block(draw, lines, font, line_spacing)

    max_width, total_height, widths = measure_text_block(draw, lines, font, line_spacing)
    bbox = font.getbbox("Ag")
    line_height = bbox[3] - bbox[1]
    cursor_y = y

    for idx, line in enumerate(lines):
        line_width = widths[idx] if idx < len(widths) else int(draw.textlength(line, font=font))
        if alignment == "center":
            line_x = x + int((w - line_width) / 2)
        elif alignment == "right":
            line_x = x + (w - line_width)
        else:
            line_x = x
        draw.text((line_x, cursor_y), line, font=font, fill=color)
        if underline:
            underline_y = cursor_y + line_height
            draw.line((line_x, underline_y, line_x + line_width, underline_y), fill=color, width=1)
        cursor_y += int(line_height * line_spacing)


def safe_filename(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9_-]+", "_", value.strip())
    return value.strip("_") or "row"


def generate_batch_outputs(
    project: sqlite3.Row,
    batch_id: int,
    df: pd.DataFrame,
    layout: Dict,
    strict_mode: bool,
) -> None:
    output_dir = EXPORTS_DIR / str(batch_id)
    png_dir = output_dir / "png"
    png_dir.mkdir(parents=True, exist_ok=True)

    template_path = abs_from_rel(layout.get("template_path"))
    canvas = layout.get("canvas", {})
    dpi = int(canvas.get("dpi", 300))
    placeholders = layout.get("placeholders", [])

    conn = get_db()
    cur = conn.cursor()

    ok_pngs: List[Path] = []

    for row_index, row in df.iterrows():
        try:
            row_values = {}
            missing_keys = []
            for ph in placeholders:
                key = ph.get("key")
                value = row.get(key, "")
                if pd.isna(value):
                    value = ""
                value = str(value)
                if not value:
                    missing_keys.append(key)
                value = apply_transform(value, ph.get("transform", "none"))
                value = f"{ph.get('prefix', '')}{value}{ph.get('suffix', '')}"
                row_values[key] = value

            if strict_mode and missing_keys:
                raise ValueError("Missing values for: " + ", ".join(missing_keys))

            img = Image.open(template_path).convert("RGBA")
            for ph in placeholders:
                key = ph.get("key")
                render_text_on_image(img, ph, row_values.get(key, ""))

            name_key = "NAME" if "NAME" in row_values else (placeholders[0]["key"] if placeholders else "row")
            safe_name = safe_filename(row_values.get(name_key, ""))
            png_name = f"{row_index + 1}_{safe_name}.png"
            png_path = png_dir / png_name
            img.save(png_path, format="PNG")
            ok_pngs.append(png_path)

            cur.execute(
                """
                INSERT INTO batch_items (batch_id, row_index, output_png_path, status, error_message)
                VALUES (?, ?, ?, ?, ?)
                """,
                (batch_id, int(row_index), relpath(png_path), "ok", None),
            )
        except Exception as exc:
            cur.execute(
                """
                INSERT INTO batch_items (batch_id, row_index, output_png_path, status, error_message)
                VALUES (?, ?, ?, ?, ?)
                """,
                (batch_id, int(row_index), None, "error", str(exc)),
            )
    conn.commit()
    conn.close()

    if not ok_pngs:
        return

    width_px = int(canvas.get("width_px", 0))
    height_px = int(canvas.get("height_px", 0))
    page_width = (width_px / dpi) * 72
    page_height = (height_px / dpi) * 72

    pdf_path = output_dir / "certificates.pdf"
    c = pdf_canvas.Canvas(str(pdf_path), pagesize=(page_width, page_height))
    for png in ok_pngs:
        c.drawImage(str(png), 0, 0, width=page_width, height=page_height)
        c.showPage()
    c.save()

    pptx_path = output_dir / "certificates.pptx"
    prs = Presentation()
    prs.slide_width = Inches(width_px / dpi)
    prs.slide_height = Inches(height_px / dpi)
    blank_layout = prs.slide_layouts[6]
    for png in ok_pngs:
        slide = prs.slides.add_slide(blank_layout)
        slide.shapes.add_picture(str(png), 0, 0, width=prs.slide_width, height=prs.slide_height)
    prs.save(str(pptx_path))

    zip_path = output_dir / "certificates.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for png in ok_pngs:
            zf.write(png, arcname=f"png/{png.name}")


@app.route("/")
def index() -> str:
    conn = get_db()
    projects = conn.execute("SELECT * FROM projects ORDER BY created_at DESC").fetchall()
    conn.close()
    return render_template("index.html", projects=projects)


@app.route("/projects/new", methods=["GET", "POST"])
def new_project() -> str:
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        template = request.files.get("template")
        if not name or not template:
            flash("Project name and template image are required.")
            return redirect(url_for("new_project"))

        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO projects (name, created_at, template_path, layout_path) VALUES (?, ?, ?, ?)",
            (name, now_iso(), "", ""),
        )
        project_id = cur.lastrowid
        project_dir = PROJECTS_DIR / str(project_id)
        project_dir.mkdir(parents=True, exist_ok=True)

        template_path = project_dir / "template.png"
        img = Image.open(template.stream)
        img.save(template_path, format="PNG")
        width_px, height_px = img.size

        layout_path = project_dir / "layout.json"
        layout = {
            "template_path": relpath(template_path),
            "canvas": {"width_px": width_px, "height_px": height_px, "dpi": 300},
            "placeholders": [],
        }
        with open(layout_path, "w", encoding="utf-8") as f:
            json.dump(layout, f, indent=2)

        cur.execute(
            "UPDATE projects SET template_path = ?, layout_path = ? WHERE id = ?",
            (relpath(template_path), relpath(layout_path), project_id),
        )
        conn.commit()
        conn.close()

        return redirect(url_for("editor", project_id=project_id))

    return render_template("new_project.html")


@app.route("/projects/<int:project_id>/delete", methods=["POST"])
def delete_project(project_id: int) -> str:
    project = get_project(project_id)
    if not project:
        flash("Project not found.")
        return redirect(url_for("index"))

    conn = get_db()
    batch_rows = conn.execute(
        "SELECT id, output_dir FROM batches WHERE project_id = ?", (project_id,)
    ).fetchall()
    conn.execute("DELETE FROM batch_items WHERE batch_id IN (SELECT id FROM batches WHERE project_id = ?)", (project_id,))
    conn.execute("DELETE FROM batches WHERE project_id = ?", (project_id,))
    conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
    conn.commit()
    conn.close()

    project_dir = PROJECTS_DIR / str(project_id)
    if project_dir.exists():
        for root, dirs, files in os.walk(project_dir, topdown=False):
            for name in files:
                os.remove(Path(root) / name)
            for name in dirs:
                os.rmdir(Path(root) / name)
        os.rmdir(project_dir)

    for batch in batch_rows:
        if batch["output_dir"]:
            batch_dir = abs_from_rel(batch["output_dir"])
        else:
            batch_dir = EXPORTS_DIR / str(batch["id"])
        if batch_dir.exists():
            for root, dirs, files in os.walk(batch_dir, topdown=False):
                for name in files:
                    os.remove(Path(root) / name)
                for name in dirs:
                    os.rmdir(Path(root) / name)
            os.rmdir(batch_dir)

    flash("Project deleted.")
    return redirect(url_for("index"))


@app.route("/projects/<int:project_id>/editor")
def editor(project_id: int) -> str:
    project = get_project(project_id)
    if not project:
        flash("Project not found.")
        return redirect(url_for("index"))
    template_url = url_for("project_file", project_id=project_id, filename="template.png")
    fonts = list_font_families()
    return render_template("editor.html", project=project, template_url=template_url, fonts=fonts)


@app.route("/projects/<int:project_id>/generate", methods=["GET", "POST"])
def generate(project_id: int) -> str:
    project = get_project(project_id)
    if not project:
        flash("Project not found.")
        return redirect(url_for("index"))

    layout = load_layout(project_id)
    placeholders = layout.get("placeholders", [])
    placeholder_keys = [ph.get("key") for ph in placeholders]

    preview_rows = None
    preview_columns = None
    missing_cols = []
    excel_temp = None

    if request.method == "POST":
        action = request.form.get("action", "preview")
        if action == "preview":
            excel_file = request.files.get("excel")
            if not excel_file:
                flash("Please upload an Excel file (.xlsx).")
                return redirect(url_for("generate", project_id=project_id))

            upload_name = f"{uuid.uuid4().hex}_{excel_file.filename}"
            temp_path = UPLOADS_DIR / upload_name
            excel_file.save(temp_path)
            excel_temp = relpath(temp_path)

            df = pd.read_excel(temp_path)
            missing_cols = [k for k in placeholder_keys if k not in df.columns]
            preview_rows = df.head(10).fillna("").to_dict(orient="records")
            preview_columns = list(df.columns)

        if action == "generate":
            excel_temp = request.form.get("excel_temp")
            batch_name = request.form.get("batch_name", "Batch").strip() or "Batch"
            strict_mode = request.form.get("strict_mode") == "on"

            if not excel_temp or not excel_temp.startswith("data/uploads/"):
                flash("Missing Excel upload. Please preview again.")
                return redirect(url_for("generate", project_id=project_id))

            df = pd.read_excel(abs_from_rel(excel_temp))
            missing_cols = [k for k in placeholder_keys if k not in df.columns]
            if missing_cols:
                flash("Missing columns: " + ", ".join(missing_cols))
                preview_rows = df.head(10).fillna("").to_dict(orient="records")
                preview_columns = list(df.columns)
            else:
                conn = get_db()
                cur = conn.cursor()
                cur.execute(
                    """
                    INSERT INTO batches (project_id, name, created_at, excel_filename, status, output_dir)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (project_id, batch_name, now_iso(), os.path.basename(excel_temp), "running", None),
                )
                batch_id = cur.lastrowid
                output_dir = EXPORTS_DIR / str(batch_id)
                output_dir.mkdir(parents=True, exist_ok=True)
                cur.execute(
                    "UPDATE batches SET output_dir = ? WHERE id = ?",
                    (relpath(output_dir), batch_id),
                )
                conn.commit()
                conn.close()

                try:
                    generate_batch_outputs(project, batch_id, df, layout, strict_mode)
                    conn = get_db()
                    conn.execute(
                        "UPDATE batches SET status = ? WHERE id = ?",
                        ("done", batch_id),
                    )
                    conn.commit()
                    conn.close()
                except Exception as exc:
                    conn = get_db()
                    conn.execute(
                        "UPDATE batches SET status = ? WHERE id = ?",
                        ("failed", batch_id),
                    )
                    conn.commit()
                    conn.close()
                    flash(f"Batch failed: {exc}")
                    return redirect(url_for("generate", project_id=project_id))

                return redirect(url_for("batch_detail", batch_id=batch_id))

    return render_template(
        "generate.html",
        project=project,
        placeholders=placeholders,
        preview_rows=preview_rows,
        preview_columns=preview_columns,
        missing_cols=missing_cols,
        excel_temp=excel_temp,
    )


@app.route("/projects/<int:project_id>/excel-template")
def excel_template(project_id: int):
    project = get_project(project_id)
    if not project:
        flash("Project not found.")
        return redirect(url_for("index"))
    layout = load_layout(project_id)
    placeholders = layout.get("placeholders", [])
    keys = [ph.get("key") for ph in placeholders if ph.get("key")]
    if not keys:
        flash("Add placeholders before downloading the Excel template.")
        return redirect(url_for("generate", project_id=project_id))

    df = pd.DataFrame(columns=keys)
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Data")
    output.seek(0)
    filename = f"{project['name']}_template.xlsx"
    return send_file(output, as_attachment=True, download_name=filename)


@app.route("/batches/<int:batch_id>")
def batch_detail(batch_id: int) -> str:
    conn = get_db()
    batch = conn.execute("SELECT * FROM batches WHERE id = ?", (batch_id,)).fetchone()
    if not batch:
        conn.close()
        flash("Batch not found.")
        return redirect(url_for("index"))
    items = conn.execute(
        "SELECT * FROM batch_items WHERE batch_id = ? ORDER BY row_index", (batch_id,)
    ).fetchall()
    conn.close()

    output_files = {"pdf": None, "pptx": None, "zip": None}
    if batch["output_dir"]:
        output_dir = abs_from_rel(batch["output_dir"])
        pdf_path = output_dir / "certificates.pdf"
        pptx_path = output_dir / "certificates.pptx"
        zip_path = output_dir / "certificates.zip"
        if pdf_path.exists():
            output_files["pdf"] = url_for("download_export", batch_id=batch_id, filename=pdf_path.name)
        if pptx_path.exists():
            output_files["pptx"] = url_for("download_export", batch_id=batch_id, filename=pptx_path.name)
        if zip_path.exists():
            output_files["zip"] = url_for("download_export", batch_id=batch_id, filename=zip_path.name)

    return render_template("batch_detail.html", batch=batch, items=items, output_files=output_files)


@app.route("/projects/<int:project_id>/file/<path:filename>")
def project_file(project_id: int, filename: str):
    project_dir = PROJECTS_DIR / str(project_id)
    return send_from_directory(project_dir, filename)


@app.route("/exports/<int:batch_id>/<path:filename>")
def download_export(batch_id: int, filename: str):
    export_dir = EXPORTS_DIR / str(batch_id)
    return send_from_directory(export_dir, filename, as_attachment=True)


@app.route("/api/projects/<int:project_id>/layout", methods=["GET", "POST"])
def api_layout(project_id: int):
    if request.method == "GET":
        try:
            layout = load_layout(project_id)
        except FileNotFoundError:
            return jsonify({"error": "Project not found"}), 404
        return jsonify(layout)

    layout = request.get_json(force=True)
    errors = validate_layout(layout)
    if errors:
        return jsonify({"ok": False, "errors": errors}), 400
    save_layout(project_id, layout)
    return jsonify({"ok": True})


@app.route("/api/projects/<int:project_id>/placeholders/add", methods=["POST"])
def api_add_placeholder(project_id: int):
    data = request.get_json(force=True)
    key = str(data.get("key", "")).strip()
    if not key or not ALLOWED_KEY_RE.match(key):
        return jsonify({"ok": False, "error": "Invalid placeholder key"}), 400

    layout = load_layout(project_id)
    if any(ph.get("key") == key for ph in layout.get("placeholders", [])):
        return jsonify({"ok": False, "error": "Duplicate placeholder key"}), 400

    placeholder = {
        "id": uuid.uuid4().hex,
        "key": key,
        "x": int(data.get("x", 0)),
        "y": int(data.get("y", 0)),
        "width": int(data.get("width", 400)),
        "height": int(data.get("height", 80)),
        "font": {
            "family": data.get("font_family", "Arial"),
            "size": int(data.get("font_size", 48)),
            "color": data.get("font_color", "#000000"),
            "bold": bool(data.get("bold", False)),
            "italic": bool(data.get("italic", False)),
            "underline": bool(data.get("underline", False)),
        },
        "alignment": data.get("alignment", "left"),
        "wrap": bool(data.get("wrap", True)),
        "fit_mode": data.get("fit_mode", "none"),
        "line_spacing": float(data.get("line_spacing", 1.2)),
        "transform": data.get("transform", "none"),
        "prefix": data.get("prefix", ""),
        "suffix": data.get("suffix", ""),
        "sample_text": data.get("sample_text", "Sample"),
    }

    layout.setdefault("placeholders", []).append(placeholder)
    save_layout(project_id, layout)
    return jsonify({"ok": True, "placeholder": placeholder})


@app.route("/api/projects/<int:project_id>/placeholders/update", methods=["POST"])
def api_update_placeholder(project_id: int):
    data = request.get_json(force=True)
    placeholder_id = data.get("id")
    updated = data.get("updated_fields", {})

    layout = load_layout(project_id)
    placeholders = layout.get("placeholders", [])
    target = next((ph for ph in placeholders if ph.get("id") == placeholder_id), None)
    if not target:
        return jsonify({"ok": False, "error": "Placeholder not found"}), 404

    if "key" in updated:
        new_key = str(updated.get("key", "")).strip()
        if not new_key or not ALLOWED_KEY_RE.match(new_key):
            return jsonify({"ok": False, "error": "Invalid placeholder key"}), 400
        if any(ph.get("key") == new_key and ph.get("id") != placeholder_id for ph in placeholders):
            return jsonify({"ok": False, "error": "Duplicate placeholder key"}), 400
        target["key"] = new_key

    for field in ["x", "y", "width", "height", "alignment", "wrap", "fit_mode", "line_spacing", "transform", "prefix", "suffix", "sample_text"]:
        if field in updated:
            target[field] = updated[field]

    if "font" in updated:
        target.setdefault("font", {}).update(updated["font"])

    save_layout(project_id, layout)
    return jsonify({"ok": True})


@app.route("/api/projects/<int:project_id>/placeholders/delete", methods=["POST"])
def api_delete_placeholder(project_id: int):
    data = request.get_json(force=True)
    placeholder_id = data.get("id")
    layout = load_layout(project_id)
    placeholders = layout.get("placeholders", [])
    layout["placeholders"] = [ph for ph in placeholders if ph.get("id") != placeholder_id]
    save_layout(project_id, layout)
    return jsonify({"ok": True})


if __name__ == "__main__":
    ensure_dirs()
    init_db()
    app.run(host="127.0.0.1", port=5000, debug=True)

