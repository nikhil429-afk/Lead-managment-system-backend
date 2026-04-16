from fastapi import APIRouter, HTTPException, Request, UploadFile, File, Depends
from pydantic import BaseModel, EmailStr
import re, os, pdfplumber, bcrypt, mysql.connector
import pandas as pd
from docx import Document

router = APIRouter(prefix="/admin", tags=["Admin"])

ALLOWED_ROLES = ["User", "Manager", "Admin"]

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


def require_admin(user: dict):
    if user.get("role") != "Admin":
        raise HTTPException(status_code=403, detail="Access denied. Admins only.")

@router.get("/users")
def get_all_users(user: dict = Depends(get_current_user)):
    require_admin(user)

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT id, username, email, role FROM users ORDER BY id ASC")
        users = cursor.fetchall()
        return {"message": "All users fetched successfully", "users": users}
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


@router.get("/users/{user_id}")
def get_user_by_id(user_id: int, request: Request):
    from main import get_user
    user = get_user(request)
    require_admin(user)

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT id, username, email, role FROM users WHERE id = %s", (user_id,))
        found = cursor.fetchone()
        if not found:
            raise HTTPException(status_code=404, detail="User not found")
        return {"message": "User fetched successfully", "user": found}
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


class CreateUserRequest(BaseModel):
    username: str
    email: EmailStr
    password: str
    role: str

@router.post('/users')
def create_user(data: CreateUserRequest, request:Request):
    from main import get_user
    user = get_user(request)
    require_admin(user)

    errors = {}

    username_pattern = r"^[a-zA-Z]{3,50}$"
    if not data.username:
        errors["username"] = "Username should not be empty!"
    elif not re.match(username_pattern, data.username):
        errors["username"] = "Username must be of 3-50 letters Only!"

    if data.role not in ALLOWED_ROLES:
        errors["role"] = f"Invalid role. Allowed: {', '.join(ALLOWED_ROLES)}"

    if errors:
        raise HTTPException(status_code=400, detail=errors)
    
    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT id FROM users WHERE email = %s", (data.email,))
        if cursor.fetchone():
            raise HTTPException(status_code=400, detail={"email": "Email Already Exists!"})
    
        if data.role == "Admin":
            cursor.execute("SELECT id FROM users WHERE role = 'Admin'")
            if cursor.fetchone():
                raise HTTPException(status_code=400, detail={"role": "Admin already exists"})

        if data.role == "Manager":
            cursor.execute("SELECT id FROM users WHERE role = 'Manager'")
            if cursor.fetchone():
                raise HTTPException(status_code=400, detail={"role": "Manager already exists"})
        
        hashed_pwd = bcrypt.hashpw(data.password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

        cursor.execute("INSERT INTO users (username, email, password, role) VALUES (%s, %s, %s, %s)", (data.username, data.email, hashed_pwd, data.role))

        conn.commit()
        new_id = cursor.lastrowid
        return{"message": f"User '{data.username}' Ureated Successfully!", "with ID": new_id}
    
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

class UpdateUserRequest(BaseModel):
    username: str
    role: str

@router.put("/users/{user_id}")
def update_user(user_id: int, data: UpdateUserRequest, request: Request):
    from main import get_user
    user = get_user(request)
    require_admin(user)

    if data.role not in ALLOWED_ROLES:
        raise HTTPException(status_code=400, detail=f"Invalid role. Allowed roles: {', '.join(ALLOWED_ROLES)}")

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT id FROM users WHERE id = %s", (user_id,))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="User not found")

        if data.role == "Admin":
            cursor.execute("SELECT id FROM users WHERE role = 'Admin' AND id != %s", (user_id,))
            if cursor.fetchone():
                raise HTTPException(status_code=400, detail="Another Admin already exists. Cannot assign Admin role.")

        cursor.execute(
            "UPDATE users SET username = %s, role = %s WHERE id = %s",
            (data.username, data.role, user_id)
        )
        conn.commit()
        return {"message": f"User {user_id} updated successfully!"}
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


class RoleUpdateRequest(BaseModel):
    role: str

@router.patch("/users/{user_id}/role")
def change_role(user_id: int, data: RoleUpdateRequest, request: Request):
    from main import get_user
    user = get_user(request)
    require_admin(user)

    if data.role not in ALLOWED_ROLES:
        raise HTTPException(status_code=400, detail="Invalid role!")

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT id, role FROM users WHERE id = %s", (user_id,))
        target = cursor.fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="User not found")

        if data.role == "Admin":
            cursor.execute("SELECT id FROM users WHERE role = 'Admin' AND id != %s", (user_id,))
            if cursor.fetchone():
                raise HTTPException(status_code=400, detail="Another Admin already exists.")

        cursor.execute("UPDATE users SET role = %s WHERE id = %s", (data.role, user_id))
        conn.commit()
        return {"message": f"Role changed to '{data.role}' for user {user_id} ✅"}
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


@router.delete("/users/{user_id}")
def delete_user(user_id: int, request: Request):
    from main import get_user
    user = get_user(request)
    require_admin(user)

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT id, role, email FROM users WHERE id = %s", (user_id,))
        target = cursor.fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="User not found")

        if target["role"] == "Admin":
            raise HTTPException(status_code=400, detail="Admin cannot delete their own account.")

        cursor.execute("DELETE FROM users WHERE id = %s", (user_id,))
        conn.commit()
        return {"message": f"User '{target['email']}' deleted successfully 🗑️"}
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


@router.post("/upload")
async def upload_file( file: UploadFile = File(...), user: dict = Depends(get_current_user)):
    require_admin(user)

    try:
        Uploaded_Folder = './Uploaded'
        os.makedirs(Uploaded_Folder, exist_ok=True)
        file_path = os.path.join(Uploaded_Folder, file.filename)
        
        with open(file_path, "wb") as f:
            content = await file.read()
            f.write(content)
        
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("""CREATE TABLE IF NOT EXISTS uploads (
                       id INT Not NULL AUTO_INCREMENT PRIMARY KEY,
                       filename VARCHAR(255),
                       filepath VARCHAR(255),
                       data LONGTEXT
                       );""")
        
        filename = file.filename
        path = file_path

        ext = filename.split(".")[-1].lower()
        data = ""

        if ext in ["txt","html","js","ts","py","css", "java", "csv"]:
            with open(path, "r", encoding="utf-8") as f:
                data = f.read()

        elif ext == "csv":
            df = pd.read_csv(path)
            data = df.to_json()


        elif ext in ["xls", "xlsx"]:
            df = pd.read_excel(path)
            data = df.to_json()

        elif ext in ["doc", "docx"]:
            doc = Document(path)
            full_text = [p.text for p in doc.paragraphs if p.text.strip()]
            df = pd.DataFrame(full_text, columns=["content"])
            data = "\n".join(full_text)

        elif ext == "pdf":
            text = ""
            with pdfplumber.open(path) as pdf:
                for page in pdf.pages:
                    text += page.extract_text() or ""
            data = text

        else:
            data = "Unsupported file type"

        query = "INSERT IGNORE INTO uploads (filename, filepath, data) VALUES (%s, %s, %s)"
        cursor.execute(query, (filename, path, data))

        conn.commit()
        cursor.close()
        conn.close()

        return {"message": "File Uploaded Successfully!"}

    except Exception as e:
        print("UPLOAD ERROR:", e)
        raise HTTPException(status_code=500, detail=str(e))


