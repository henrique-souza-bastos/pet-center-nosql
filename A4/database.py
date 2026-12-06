import os

import certifi
import redis
from dotenv import load_dotenv
from neo4j import GraphDatabase, TrustCustomCAs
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

NEO4J_URI = os.getenv("NEO4J_URI")
NEO4J_USERNAME = os.getenv("NEO4J_USERNAME")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD")
NEO4J_DATABASE = os.getenv("NEO4J_DATABASE") or None
if not (NEO4J_URI and NEO4J_USERNAME and NEO4J_PASSWORD):
    raise SystemExit(
        "Defina NEO4J_URI, NEO4J_USERNAME e NEO4J_PASSWORD no arquivo .env (veja .env.exemplo)."
    )

cliente = MongoClient(MONGO_URI)
banco = cliente["patinhas_carinho"]

redis_cliente = redis.Redis.from_url(
    REDIS_URL, decode_responses=True, socket_timeout=3, socket_connect_timeout=3
)

grafo_driver = GraphDatabase.driver(
    NEO4J_URI.replace("+s://", "://", 1),
    auth=(NEO4J_USERNAME, NEO4J_PASSWORD),
    encrypted=True,
    trusted_certificates=TrustCustomCAs(certifi.where()),
    connection_timeout=5,
    max_transaction_retry_time=5,
)
