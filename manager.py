from fastapi import APIRouter, HTTPException, UploadFile, File, Depends, Request
import mysql.connector
import os
from werkzeug.utils import secure_filename


router = APIRouter(prefix="/manager", tags=["Manager"])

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


def require_manager(user: dict):
    if user.get("role") != "Manager":
        raise HTTPException(status_code=403, detail="Access denied. Managers only.")


@router.get("/users")
def get_all_users( user: dict = Depends(get_current_user)):
    require_manager(user)



@router.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    user: dict = Depends(get_current_user)
):
    require_manager(user)

    try:
        Uploaded_Folder = 'uploaded'
        os.makedirs(Uploaded_Folder, exist_ok=True)

        filename = secure_filename(file.filename)
        file_path = os.path.join(Uploaded_Folder, filename)

        with open(file_path, "wb") as f:
            content = await file.read()
            f.write(content)
        
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("""CREATE TABLE IF NOT EXISTS uploads (
                       id INT Not NULL AUTO_INCREMENT PRIMARY KEY,
                       filename VARCHAR(255),
                       filepath VARCHAR(255)
                       );
                       """)
        
        query = ("INSERT INTO uploads (filename, filepath) VALUES (%s, %s)")
        cursor.execute(query, (file.filename, file_path))
        conn.commit()

        cursor.close()
        conn.close()

        return {"message": "File uploaded successfully"}

    except Exception as e:
        print("UPLOAD ERROR:", e)
        raise HTTPException(status_code=500, detail=str(e))
    