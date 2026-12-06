import hashlib
import hmac
import secrets

ITERACOES = 200_000
TAMANHO_MINIMO = 6


def gerar_hash(senha):
    sal = secrets.token_bytes(16)
    resumo = hashlib.pbkdf2_hmac("sha256", senha.encode(), sal, ITERACOES)
    return f"{sal.hex()}${resumo.hex()}"


def senha_confere(senha, guardado):
    try:
        sal_hex, resumo_hex = guardado.split("$")
        sal = bytes.fromhex(sal_hex)
    except (AttributeError, ValueError):
        return False
    resumo = hashlib.pbkdf2_hmac("sha256", senha.encode(), sal, ITERACOES)
    return hmac.compare_digest(resumo.hex(), resumo_hex)


def textos_iguais(digitado, esperado):
    return hmac.compare_digest(digitado.encode(), esperado.encode())
