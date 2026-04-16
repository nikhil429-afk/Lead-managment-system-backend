from fastapi import FastAPI, HTTPException, Request
from register import router as register_route
from leads import router as leads_route
from login import router as login_route
from admin import router as admin_route
from manager import router as manager_route
from user import router as user_route
from fastapi.middleware.cors import CORSMiddleware
from handle_jwt import verify_token


app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def get_user(request : Request):
    auth_header = request.headers.get("Authorization")

    if not auth_header:
        raise HTTPException(status_code=401, detail="Not_Authenticated")
    
    try:
        parts = auth_header.split(" ")
        if len(parts) != 2 or parts[0] != "Bearer":
            raise HTTPException(status_code=401, detail="Invalid token format")
        token = parts[1]
        decode = verify_token(token)
        return decode
    
    except Exception as e:
        raise HTTPException(status_code=401, detail=str(e))

app.include_router(register_route)


app.include_router(leads_route)


app.include_router(login_route)


app.include_router(admin_route)


app.include_router(manager_route)


app.include_router(user_route)


@app.get("/user")
def user_dashboard(request: Request):
    user = get_user(request)
    if user.get("role") != "User":
        raise HTTPException(status_code=403, detail="Access Denied, Only Users can!")
    return {"message": "Welcome User 👤", "user": user}



@app.get("/manager")
def manager_dashboard(request: Request):
    user = get_user(request)
    if user.get("role") != "Manager":
        raise HTTPException(status_code=403, detail="Access Denied, Only Managers can!")
    return {"message": "Welcome Manager 🧑‍💼", "Manager": user}


@app.get("/admin")
def admin_dashboard(request: Request):
    user = get_user(request)
    if user.get("role") != "Admin":
        raise HTTPException(status_code=403, detail="Access Denied, Only Admins can!")
    return {"message": "Welcome Admin ", "Admin": user}
