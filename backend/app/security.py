import os, hashlib, secrets, base64, hmac, time
import jwt
from cryptography.fernet import Fernet
from fastapi import HTTPException
SECRET = os.getenv('JWT_SECRET', 'dev-only-change-this-secret-at-least-32-bytes')
FERNET = Fernet(base64.urlsafe_b64encode(hashlib.sha256(('room:'+SECRET).encode()).digest()))
def hash_password(password):
    salt = secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384,r=8,p=1).hex()
    return salt + ':' + digest
def verify_password(password, encoded):
    salt,digest = encoded.split(':')
    return hmac.compare_digest(hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1).hex(),digest)
def encrypt_room(password): return FERNET.encrypt(password.encode()).decode()
def decrypt_room(secret): return FERNET.decrypt(secret.encode()).decode() if secret else ''
def new_room_password():
    words=['сова','луна','ветер','кедр','море','звезда','лиса','снег','река','небо','облако','солнце']
    return f'{secrets.choice(words)}-{secrets.choice(words)}-{secrets.randbelow(9000)+1000}'
def token(kind, ident, session=None):
    now=int(time.time())
    return jwt.encode({'sub':str(ident),'kind':kind,'sid':session,'iat':now,'exp':now+(86400 if kind=='host' else 604800)},SECRET,algorithm='HS256')
def claims(value):
    try: return jwt.decode(value,SECRET,algorithms=['HS256'],options={'require':['exp','sub','kind']})
    except jwt.InvalidTokenError: raise HTTPException(401,'Недействительный или истёкший токен')
