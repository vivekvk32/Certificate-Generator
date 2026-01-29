# Bulk Certificate Maker

Local, offline-first desktop web app to design certificate layouts and generate bulk certificates from Excel. Runs on localhost with Flask, stores data locally in SQLite and project folders.

## Setup

```bash
python -m venv venv
```

Windows:
```bash
venv\Scripts\activate
```

Mac/Linux:
```bash
source venv/bin/activate
```

Install dependencies:
```bash
pip install -r requirements.txt
```

Run the app:
```bash
python app\server.py
```

Open in browser: `http://127.0.0.1:5000`

## Project Structure

```
app/
  server.py
  templates/
  static/
    css/
    js/
  data/
    app.db
  projects/
    <project_id>/
      template.png
      layout.json
  exports/
    <batch_id>/
      png/
      certificates.pdf
      certificates.pptx
      certificates.zip
  fonts/
```

## Notes

- Place `.ttf` font files in `app/fonts/` (Regular/Bold/Italic variants supported by filename patterns like `Family-Bold.ttf`).
- The app falls back to system fonts if a matching bundled font is not found.

## How to Use

1) Create a project  
   - Click “New Project” and upload a PNG/JPG template.

2) Add placeholders  
   - Click “Add Placeholder”.  
   - Keys must be unique and use only `A-Z`, `0-9`, `_` (for example `NAME`, `USN`, `ISSUE_DATE`).  
   - Drag to move, drag the resize handle to resize.  
   - Use the right-side panel to edit font, alignment, wrap, shrink-to-fit, etc.

3) Prepare Excel  
   - The Excel column headers must exactly match the placeholder keys.

4) Generate  
   - Upload the Excel file, preview rows, then click “Generate”.
   - Download PNG ZIP, PDF, or PPTX from the batch page.

## Sample Data

A simple sample template and Excel file can be generated for testing:

```bash
python scripts\generate_sample_data.py
```

This creates:
- `app/static/sample_template.png`
- `sample.xlsx`

You can create a new project using the sample template to test the editor and generator.
