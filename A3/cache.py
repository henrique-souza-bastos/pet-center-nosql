import json
import secrets

from redis.exceptions import RedisError

import estatisticas
from database import PREFIXO, redis_cliente

CHAVE_BLOOM = PREFIXO + "usuarios"
VALIDADE_LOGIN = 600
VALIDADE_SESSAO = 4 * 60 * 60


def _chave_login(usuario):
    return f"{PREFIXO}login:{usuario}"


def _chave_sessao(token):
    return f"{PREFIXO}sessao:{token}"


def criar_sessao(usuario):
    token = secrets.token_urlsafe(32)
    redis_cliente.set(_chave_sessao(token), usuario, ex=VALIDADE_SESSAO)
    return token


def usuario_da_sessao(token):
    return redis_cliente.getex(_chave_sessao(token), ex=VALIDADE_SESSAO)


def encerrar_sessao(token):
    redis_cliente.delete(_chave_sessao(token))


def preparar(listar_usuarios):
    if redis_cliente.exists(CHAVE_BLOOM):
        return
    redis_cliente.bf().reserve(CHAVE_BLOOM, 0.01, 10000)
    usuarios = listar_usuarios()
    if usuarios:
        redis_cliente.bf().madd(CHAVE_BLOOM, *usuarios)


def consultar_bloom(usuario):
    return bool(redis_cliente.bf().exists(CHAVE_BLOOM, usuario))


def pode_existir(usuario):
    try:
        return consultar_bloom(usuario) or not redis_cliente.exists(CHAVE_BLOOM)
    except RedisError:
        return True


def registrar_usuario(usuario):
    try:
        redis_cliente.bf().add(CHAVE_BLOOM, usuario)
    except RedisError:
        pass


def buscar_conta(usuario):
    try:
        texto = redis_cliente.get(_chave_login(usuario))
    except RedisError:
        return None
    estatisticas.contar("cache_acertos" if texto else "cache_falhas")
    return json.loads(texto) if texto else None


def guardar_conta(usuario, conta):
    try:
        redis_cliente.set(_chave_login(usuario), json.dumps(conta), ex=VALIDADE_LOGIN)
    except RedisError:
        pass


def esquecer_conta(usuario):
    try:
        redis_cliente.delete(_chave_login(usuario))
    except RedisError:
        pass
