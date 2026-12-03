import os

import redis
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI")
if not MONGO_URI:
    raise SystemExit("Defina MONGO_URI no arquivo .env (veja .env.exemplo).")

REDIS_URL = os.getenv("REDIS_URL")
if not REDIS_URL:
    raise SystemExit("Defina REDIS_URL no arquivo .env (veja .env.exemplo).")

ADMIN_USUARIO = (os.getenv("ADMIN_USUARIO") or "admin").strip().lower()
ADMIN_SENHA = os.getenv("ADMIN_SENHA")
if not ADMIN_SENHA:
    raise SystemExit("Defina ADMIN_SENHA no arquivo .env (veja .env.exemplo).")
PREFIXO = "petcenter:"

cliente = MongoClient(MONGO_URI)
banco = cliente["patinhas_carinho"]

redis_cliente = redis.Redis.from_url(
    REDIS_URL, decode_responses=True, socket_timeout=3, socket_connect_timeout=3
)
