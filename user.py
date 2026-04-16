from fastapi import APIRouter, HTTPException, Request, UploadFile, File, Depends
from fastapi.responses import FileResponse, JSONResponse
import mysql.connector
import os, mimetypes, base64
from bs4 import BeautifulSoup
from docx import Document
import openpyxl, json
from reportlab.platypus import SimpleDocTemplate, Paragraph
from pdfminer.high_level import extract_text as pdf_extract_text


router = APIRouter(prefix="/user", tags=["User"])
UPLOADS_DIR = "./Uploaded"

def get_db_connection():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="",
        database="mydatabase"
    )

def get_current_user(request: Request):
    from main import get_user
    return get_user(request)

def get_filepath_for_lead(lead_id: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT filename FROM uploads WHERE id = %s", (lead_id,))
    row = cursor.fetchone()
    cursor.close()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Lead Document Not Found!")
    return row[0], os.path.join(UPLOADS_DIR, row[0])

@router.get("/leads")
def get_leads():
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT id, filename FROM uploads")
    result = cursor.fetchall()
    cursor.close()
    conn.close()

    return {"leads": [{"id": row[0], "name": row[1]} for row in result]}

@router.get('/leads/{lead_id}/file')
def get_file(lead_id: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT filename FROM uploads WHERE id = %s", (lead_id,))
    row = cursor.fetchone()
    cursor.close()
    conn.close()

    if not row:
        raise HTTPException(status_code=404, detail="Lead Document Not Found!")

    filename: str = row[0]
    file_path = os.path.join(UPLOADS_DIR, filename)

    if not os.path.isfile(file_path):
        raise HTTPException(status_code=404, detail=f"File '{filename}' Not Found!")

    mime_type, _ = mimetypes.guess_type(file_path)
    if not mime_type:
        mime_type = "application/octet-stream"

    return FileResponse(path=file_path, media_type=mime_type, headers={
        "Content-Disposition": f"inline; filename=\"{filename}\"",
        "Access-Control-Expose-Headers": "Content-Disposition"
    })


@router.get('/leads/{lead_id}/file/pdf/text')
def get_pdf_text(lead_id: int):
    filename, file_path = get_filepath_for_lead(lead_id)

    if not os.path.isfile(file_path):
        raise HTTPException(status_code=404, detail=f"File '{filename}' Not Found!")

    try:
        text = pdf_extract_text(file_path) or ""
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to extract PDF text: {e}")

    return JSONResponse({"text": text})


@router.put('/leads/{lead_id}/file')
async def update_file_text(lead_id: int, request: Request, user: dict = Depends(get_current_user)):
    filename, file_path = get_filepath_for_lead(lead_id)
    content = await request.body()
    with open(file_path, "wb") as f:
        f.write(content)

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE uploads SET data=%s WHERE id=%s", (content.decode("utf-8"), lead_id))
    conn.commit()
    cursor.close()
    conn.close()

    return {"message": "File Updated Successfully"}


@router.put('/leads/{lead_id}/file/upload')
async def update_file_binary(lead_id: int, file: UploadFile = File(...), user: dict = Depends(get_current_user)):
    filename, file_path = get_filepath_for_lead(lead_id)
    content = await file.read()
    with open(file_path, "wb") as f:
        f.write(content)

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE uploads SET data=%s WHERE id=%s", (base64.b64encode(content).decode("utf-8"), lead_id))
    conn.commit()
    cursor.close()
    conn.close()

    return {"message": "File Updated Successfully"}


@router.put('/leads/{lead_id}/file/pdf')
async def update_pdf(lead_id: int, request: Request, user: dict = Depends(get_current_user)):
    filename, file_path = get_filepath_for_lead(lead_id)
    text = (await request.body()).decode("utf-8")

    doc = SimpleDocTemplate(file_path)
    paragraphs = [Paragraph(line or "&nbsp;") for line in text.split("\n")]
    doc.build(paragraphs)

    with open(file_path, "rb") as f:
        pdf_bytes = f.read()

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE uploads SET data=%s WHERE id=%s", (pdf_bytes, lead_id))
    conn.commit()
    cursor.close()
    conn.close()

    return {"message": "PDF updated"}


@router.put('/leads/{lead_id}/file/docx')
async def update_file_docx(lead_id: int, request: Request, user: dict = Depends(get_current_user)):
    filename, file_path = get_filepath_for_lead(lead_id)
    html_content = (await request.body()).decode("utf-8")

    sap = BeautifulSoup(html_content, "html.parser")
    doc = Document()

    for el in sap.find_all(["p", "h1", "h2", "h3", "h4", "h5", "h6", "li"]):
        text = el.get_text()
        if not text.strip():
            continue

        if el.name.startswith("h"):
            doc.add_heading(text, level=int(el.name[1]))
        elif el.name == "li":
            doc.add_paragraph(text, style="List Bullet")
        else:
            doc.add_paragraph(text)

    doc.save(file_path)

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE uploads SET data=%s WHERE id=%s", (html_content, lead_id))
    conn.commit()
    cursor.close()
    conn.close()

    return {"message": "DOCX updated successfully"}


@router.put('/leads/{lead_id}/file/xlsx')
async def update_file_xlsx(lead_id: int, request: Request):
    filename, file_path = get_filepath_for_lead(lead_id)
    body = await request.body()
    rows = json.loads(body.decode("utf-8"))

    wb = openpyxl.Workbook()
    ws = wb.active

    for row in rows:
        ws.append(row)

    wb.save(file_path)

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE uploads SET data=%s WHERE id=%s", (body.decode("utf-8"), lead_id))
    conn.commit()
    cursor.close()
    conn.close()

    return {"message": "Excel updated successfully"}


@router.put('/leads/{lead_id}/file/csv')
async def update_file_csv(lead_id: int, request: Request, user: dict = Depends(get_current_user)):
    filename, file_path = get_filepath_for_lead(lead_id)
    body = await request.body()
    text_data = body.decode("utf-8")

    with open(file_path, "w", encoding="utf-8", newline="") as f:
        f.write(text_data)

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE uploads SET data=%s WHERE id=%s", (text_data, lead_id))
    conn.commit()
    cursor.close()
    conn.close()

    return {"message": "CSV updated successfully"}
