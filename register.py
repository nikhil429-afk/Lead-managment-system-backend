from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, EmailStr
import mysql.connector
import bcrypt, re


router = APIRouter()


class RegisterRequest(BaseModel):
    username: str
    email: EmailStr
    pwd: str
    conf_pwd: str


def get_db_connection():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="",
        database="mydatabase"
    )


@router.post("/register")
def register(data: RegisterRequest):

    errors = {}

    username_pattern = r"^[a-zA-Z]{3,50}$"
    if not data.username:
        errors["username"] = "Username should not be empty"
    elif not re.match(username_pattern, data.username):
        errors["username"] = "Username must be 3-50 letters only"

    password_pattern = r"^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)[A-Za-z\d@$#%!]{6,15}$"
    if not data.pwd:
        errors["pwd"] = "Password should not be empty"
    elif not re.search(password_pattern, data.pwd):
        errors["pwd"] = "Password must contain uppercase, lowercase, number (6-15 chars)"

    if data.pwd != data.conf_pwd:
        errors["conf_pwd"] = "Passwords do not match"

    if errors:
        raise HTTPException(status_code=400, detail=errors)

    admin_pattern = r'^[a-zA-Z0-9._%+-]+@admin\.com$'
    manager_pattern = r'^[a-zA-Z0-9._%+-]+@manager\.com$'

    if re.match(admin_pattern, data.email):
        role = "Admin"
    elif re.match(manager_pattern, data.email):
        role = "Manager"
    else:
        role = "User"

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
    except mysql.connector.Error as err:
        raise HTTPException(status_code=500, detail=str(err))

    cursor.execute("""CREATE TABLE IF NOT EXISTS users (
                   id INT AUTO_INCREMENT PRIMARY KEY,
                   username VARCHAR(50),
                   email VARCHAR(100) UNIQUE,
                   password VARCHAR(255),
                   role VARCHAR(20))"""
                   )

    cursor.execute("SELECT * FROM users WHERE email = %s", (data.email,))
    if cursor.fetchone():
        cursor.close()
        conn.close()
        raise HTTPException(status_code=400, detail={"email": "Email already exists"})

    if role == "Admin":
        cursor.execute("SELECT * FROM users WHERE role = 'Admin'")
        if cursor.fetchone():
            cursor.close()
            conn.close()
            raise HTTPException(status_code=400, detail={"email": "Admin already exists!"})

    if role == "Manager":
        cursor.execute("SELECT * FROM users WHERE role = 'Manager'")
        if cursor.fetchone():
            cursor.close()
            conn.close()
            raise HTTPException(status_code=400, detail={"email": "Manager already exists!"})

    hashed_pwd = bcrypt.hashpw(data.pwd.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

    query = "INSERT INTO users (username, email, password, role) VALUES (%s, %s, %s, %s)"
    values = (data.username, data.email, hashed_pwd, role)

    cursor.execute(query, values)
    conn.commit()

    cursor.close()
    conn.close()

    return {
        "message": f"{role} registered successfully"
    }