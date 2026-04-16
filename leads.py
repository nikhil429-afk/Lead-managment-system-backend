from fastapi import APIRouter, HTTPException, Request, Depends, Query
from pydantic import BaseModel, EmailStr, StringConstraints
from typing import Annotated, Optional
import re, mysql.connector
from datetime import datetime, timedelta


router = APIRouter()

class PostLead(BaseModel):
    username: str
    email: EmailStr
    phone: Annotated[str, StringConstraints(pattern=r'^[6-9]\d{9}$')]
    company: str
    source: str


class UpdateLead(BaseModel):
    username: str
    email: EmailStr
    phone: Annotated[str, StringConstraints(pattern=r'^[6-9]\d{9}$')]
    company: str
    source: str


class PostReply(BaseModel):
    reply_type: str
    message: Optional[str] = ""


class DateRange(BaseModel):
    start_day: datetime
    end_day: datetime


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


def require_admin_or_manager(user: dict):
    if user.get("role") not in ["Admin", "Manager"]:
        raise HTTPException(status_code=403, detail="Access denied!. Admins and Managers Only.")


def ensure_leads_table(cursor):
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS leads (
            id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
            username VARCHAR(255),
            email VARCHAR(191),
            phone VARCHAR(15),
            company VARCHAR(255),
            source VARCHAR(100),
            status VARCHAR(100),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP )""")
    try:
        cursor.execute("ALTER TABLE leads ADD COLUMN status VARCHAR(50) DEFAULT 'new'")
    except Exception:
        pass


def ensure_replies_table(cursor):
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS lead_replies (
            id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
            lead_id INT NOT NULL,
            user_id INT,
            reply_type VARCHAR(50) NOT NULL,
            message TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (lead_id) REFERENCES leads(id) ON DELETE CASCADE )""")


def validate_lead_fields(username: str, email: str, company: str, source=None) -> dict:
    errors = {}
    username_pattern = r"^[a-zA-Z\s]{3,50}$"
    email_pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"

    if not username.strip():
        errors["username"] = "Username cannot be Empty!"
    elif not re.match(username_pattern, username):
        errors["username"] = "Username must be 3-50 letters Only!"

    if not email.strip():
        errors["email"] = "Email cannot be empty!"
    elif not re.match(email_pattern, email):
        errors["email"] = "Invalid Email Address!"

    if not company.strip():
        errors["company"] = "Company name cannot be Empty!"

    if not source:
        errors["source"] = "Source name cannot be Empty!"

    return errors


@router.get("/leads")
def get_leads(user: dict = Depends(get_current_user)):
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        ensure_leads_table(cursor)
        cursor.execute("SELECT * FROM leads ORDER BY id DESC")
        leads = cursor.fetchall()
        for lead in leads:
            if lead.get("created_at"):
                lead["created_at"] = str(lead["created_at"])
        return {"message": "Leads fetched successfully!", "leads": leads}
    finally:
        if cursor: cursor.close()
        if conn: conn.close()


@router.get("/leads/stats")
def get_lead_stats(user: dict = Depends(get_current_user)):
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        ensure_leads_table(cursor)
        cursor.execute("SELECT COUNT(*) AS total FROM leads")
        total = cursor.fetchone()["total"]
        cursor.execute("SELECT COUNT(*) AS cnt FROM leads WHERE status = 'new'")
        new_leads = cursor.fetchone()["cnt"]
        cursor.execute("SELECT COUNT(*) AS cnt FROM leads WHERE status = 'converted'")
        converted = cursor.fetchone()["cnt"]
        cursor.execute("SELECT COUNT(*) AS cnt FROM leads WHERE status = 'contacted'")
        contacted = cursor.fetchone()["cnt"]
        pending = total - converted - contacted
        if pending < 0:
            pending = 0
        return {
            "total": total,
            "new": new_leads,
            "converted": converted,
            "contacted": contacted,
            "pending": pending,
        }
    finally:
        if cursor: cursor.close()
        if conn: conn.close()


@router.get("/leads/chart/daily")
def get_leads_per_day(
    start: datetime = Query(...),
    end: datetime = Query(...),
    user: dict = Depends(get_current_user)
):
    conn = None
    cursor = None
    total_days = (end - start).days + 1
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        ensure_leads_table(cursor)

        chart_data = []
        for i in range(20):
            day = start + timedelta(days=i)
            cursor.execute("SELECT COUNT(*) AS cnt FROM leads WHERE DATE(created_at) = %s", (day.date(),))
            row = cursor.fetchone()
            chart_data.append({
                "label": day.strftime("%b %d"),
                "value": row["cnt"] if row else 0,
            })

        return {"chart": chart_data}
    except Exception:
        return {"chart": [{"label": "", "value": 0} for _ in range(20)]}
    finally:
        if cursor: cursor.close()
        if conn: conn.close()


@router.get("/leads/chart/conversion")
def get_conversion_ratio(
    start: datetime = Query(...),
    end: datetime = Query(...),
    user: dict = Depends(get_current_user)
):
    conn = None
    cursor = None
    total_days = (end - start).days + 1
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        ensure_leads_table(cursor)

        chart_data = []
        for i in range(20):
            day = start + timedelta(days=i)
            cursor.execute("SELECT COUNT(*) AS total FROM leads WHERE DATE(created_at) = %s", (day.date(),))
            total = cursor.fetchone()["total"] or 0

            cursor.execute("SELECT COUNT(*) AS converted FROM leads WHERE status = 'converted' AND DATE(created_at) = %s", (day.date(),))
            converted = cursor.fetchone()["converted"] or 0

            ratio = round((converted / total) * 100, 1) if total > 0 else 0
            chart_data.append({
                "label": day.strftime("%b %d"),
                "total": total,
                "converted": converted,
                "ratio": ratio,
            })

        return {"chart": chart_data}
    except Exception:
        return {"chart": [{"label": "", "total": 0, "converted": 0, "ratio": 0} for _ in range(20)]}
    finally:
        if cursor: cursor.close()
        if conn: conn.close()


@router.get("/leads/chart/status")
def get_leads_by_status(user: dict = Depends(get_current_user)):
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        ensure_leads_table(cursor)
        statuses = ["new", "contacted", "converted"]
        chart_data = []

        for s in statuses:
            cursor.execute("SELECT COUNT(*) AS cnt FROM leads WHERE status = %s", (s,))
            row = cursor.fetchone()
            chart_data.append({"label": s.capitalize(), "value": row["cnt"] if row else 0})
        cursor.execute("SELECT COUNT(*) AS cnt FROM leads WHERE status NOT IN ('new','contacted','converted') OR status IS NULL")
        row = cursor.fetchone()
        if row and row["cnt"] > 0:
            chart_data.append({"label": "Other", "value": row["cnt"]})
        return {"chart": chart_data}
    
    except Exception:
        return {"chart": []}
    finally:
        if cursor: cursor.close()
        if conn: conn.close()


@router.post("/leads")
def post_lead(lead: PostLead, user: dict = Depends(get_current_user)):
    require_admin_or_manager(user)
    errors = validate_lead_fields(lead.username, str(lead.email), lead.company, lead.source)
    if errors:
        raise HTTPException(status_code=400, detail=errors)

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        ensure_leads_table(cursor)

        cursor.execute("SELECT id FROM leads WHERE email = %s AND phone = %s", (lead.email, lead.phone))
        if cursor.fetchone():
            raise HTTPException(status_code=400, detail={"message": "Lead with these Credentials Already Exists!"})

        query = "INSERT INTO leads (username, email, phone, company, source, status) VALUES (%s, %s, %s, %s, %s, 'new')"
        cursor.execute(query, (lead.username, str(lead.email), lead.phone, lead.company, lead.source))
        conn.commit()
        return {"message": "Lead posted successfully!"}
    finally:
        if cursor: cursor.close()
        if conn: conn.close()


@router.put("/leads/{lead_id}")
def update_lead(lead_id: int, lead: UpdateLead, user: dict = Depends(get_current_user)):
    require_admin_or_manager(user)
    errors = validate_lead_fields(lead.username, str(lead.email), lead.company, lead.source)
    if errors:
        raise HTTPException(status_code=400, detail=errors)

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        ensure_leads_table(cursor)

        cursor.execute("SELECT id FROM leads WHERE id = %s", (lead_id,))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="Lead not found!")

        cursor.execute("SELECT id FROM leads WHERE email = %s AND id != %s", (str(lead.email), lead_id))
        if cursor.fetchone():
            raise HTTPException(status_code=400, detail={"email": "Another lead with this email already exists!"})

        cursor.execute("UPDATE leads SET username = %s, email = %s, phone = %s, company = %s, source = %s WHERE id = %s",
            (lead.username, str(lead.email), lead.phone, lead.company, lead.source, lead_id))
        conn.commit()
        return {"message": f"Lead {lead_id} updated successfully!"}
    finally:
        if cursor: cursor.close()
        if conn: conn.close()


@router.delete("/leads/{lead_id}")
def delete_lead(lead_id: int, user: dict = Depends(get_current_user)):
    require_admin_or_manager(user)
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        ensure_leads_table(cursor)

        cursor.execute("SELECT id, username FROM leads WHERE id = %s", (lead_id,))
        target = cursor.fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="Lead not found!")

        cursor.execute("DELETE FROM leads WHERE id = %s", (lead_id,))
        conn.commit()
        return {"message": f"Lead '{target['username']}' deleted successfully!"}
    finally:
        if cursor: cursor.close()
        if conn: conn.close()


@router.get("/leads/{lead_id}/replies")
def get_replies(lead_id: int, user: dict = Depends(get_current_user)):
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        ensure_replies_table(cursor)
        cursor.execute("SELECT * FROM lead_replies WHERE lead_id = %s ORDER BY created_at ASC", (lead_id,))
        replies = cursor.fetchall()
        for r in replies:
            if r.get("created_at"):
                r["created_at"] = str(r["created_at"])
        return {"replies": replies}
    finally:
        if cursor: cursor.close()
        if conn: conn.close()


@router.post("/leads/{lead_id}/replies")
def post_reply(lead_id: int, body: PostReply, user: dict = Depends(get_current_user)):
    allowed_types = {"converted", "contacted", "reply"}
    if body.reply_type not in allowed_types:
        raise HTTPException(status_code=400, detail=f"reply_type must be one of: {', '.join(allowed_types)}")

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        ensure_leads_table(cursor)
        ensure_replies_table(cursor)

        cursor.execute("SELECT id FROM leads WHERE id = %s", (lead_id,))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="Lead not found!")

        user_id = user.get("id")
        user_name = user.get("username", "User")
        cursor.execute("INSERT INTO lead_replies (lead_id, user_id, reply_type, message) VALUES (%s, %s, %s, %s)",
                       (lead_id, user_id, body.reply_type, body.message or ""))

        if body.reply_type in ("converted", "contacted"):
            cursor.execute("UPDATE leads SET status = %s WHERE id = %s", (body.reply_type, lead_id))

        conn.commit()
        return {"message": "Reply posted successfully!"}
    finally:
        if cursor: cursor.close()
        if conn: conn.close()


@router.get("/leads/replies/all")
def get_all_replies(user: dict = Depends(get_current_user)):
    require_admin_or_manager(user)
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        ensure_replies_table(cursor)
        cursor.execute("""
            SELECT r.*, l.username AS lead_name, l.email AS lead_email, l.status AS lead_status
            FROM lead_replies r
            JOIN leads l ON r.lead_id = l.id
            ORDER BY r.created_at DESC
        """)
        replies = cursor.fetchall()
        for r in replies:
            if r.get("created_at"):
                r["created_at"] = str(r["created_at"])
        return {"replies": replies}
    finally:
        if cursor: cursor.close()
        if conn: conn.close()
