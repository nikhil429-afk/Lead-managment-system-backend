from jose import jwt
from datetime import datetime, timedelta

SECRET_Key = "mysecretkey"
ALGORITHM = "HS256"

def create_token(username, email, role):

    payload = {
        "username" : username,
        "email" : email,
        "role" : role,
        "exp" : datetime.utcnow() + timedelta(minutes=180),
    }

    token = jwt.encode(payload, SECRET_Key, algorithm = ALGORITHM)
    return token

def verify_token(token):

    decode = jwt.decode(token, SECRET_Key, algorithms = [ALGORITHM])
    return decode