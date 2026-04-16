from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, EmailStr
import mysql.connector
import bcrypt
from handle_jwt import create_token

router = APIRouter()

class LoginRequest(BaseModel):
    email: EmailStr
    pwd: str

def get_db_connection():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="",
        database="mydatabase"
    )

@router.post("/login")
def login(data: LoginRequest):
    conn = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT * FROM users WHERE email = %s", (data.email,))
        user = cursor.fetchone()

        if not user:
            raise HTTPException( status_code=404, detail={"email": "User not registered"})

        stored_password = user["password"]

        if isinstance(stored_password, str):
            stored_password = stored_password.encode("utf-8")

        if not bcrypt.checkpw( data.pwd.encode("utf-8"), stored_password):
            raise HTTPException( status_code=401, detail={"pwd": "Invalid password"})
        
        token = create_token(user["username"], user["email"], user["role"])

        return {
            "message": "Login successful",
            "token": token,
            "user": {
                "username": user["username"],
                "email": user["email"],
                "role": user["role"]
                }
            }
    
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()