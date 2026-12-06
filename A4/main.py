import re
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Optional

from bson import ObjectId
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.routing import APIRoute
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pymongo import ReturnDocument
from redis.exceptions import RedisError
from starlette.concurrency import run_in_threadpool

import cache
import consultas
import estatisticas
import grafo
import senhas
from database import ADMIN_SENHA, ADMIN_USUARIO, banco
from modelos import (
    STATUS_EVENTO,
    AtualizacaoStatus,
    EventoSolicitacao,
    Login,
    Pet,
    Prestador,
    ServicoOferecido,
    Tutor,
)

ROTAS_FORA_DA_CONTAGEM = ("/docs", "/redoc", "/openapi.json", "/estatisticas")
SEM_SENHA = {"senha_hash": 0}

portador = HTTPBearer(auto_error=False)


def _usuarios_cadastrados():
    return [
        documento["usuario"]
        for colecao in ("tutores", "prestadores")
        for documento in banco[colecao].find({}, {"usuario": 1, "_id": 0})
    ]


@asynccontextmanager
async def _ao_iniciar(app):
    try:
        cache.preparar(lambda: _usuarios_cadastrados() + [ADMIN_USUARIO])
        estatisticas.preparar()
    except RedisError as erro:
        print(f"Redis indisponível, a API segue só com o MongoDB: {erro}")
    try:
        grafo.preparar()
        grafo.reconstruir(
            list(banco["tutores"].find({}, {"eventos": 0, **SEM_SENHA})),
            list(banco["prestadores"].find({}, SEM_SENHA)),
        )
    except grafo.ERROS as erro:
        print(f"Neo4j indisponível, a API segue sem o grafo: {erro}")
    yield


app = FastAPI(title="Pet Center", lifespan=_ao_iniciar)


@app.middleware("http")
async def _contar_requisicao(request: Request, call_next):
    resposta = await call_next(request)
    rota = request.scope.get("route")
    if rota and not rota.path.startswith(ROTAS_FORA_DA_CONTAGEM):
        await run_in_threadpool(
            estatisticas.registrar_requisicao, f"{request.method} {rota.path}"
        )
    return resposta


def _id_valido(valor):
    try:
        return ObjectId(valor)
    except Exception:
        raise HTTPException(status_code=400, detail=f"id inválido: {valor}")


def _limpar(documento):
    if isinstance(documento, list):
        return [_limpar(item) for item in documento]
    if isinstance(documento, dict):
        return {chave: _limpar(valor) for chave, valor in documento.items()}
    if isinstance(documento, ObjectId):
        return str(documento)
    return documento


def _normalizar_usuario(texto):
    usuario = (texto or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9._-]{3,30}", usuario):
        raise HTTPException(
            status_code=400,
            detail="O usuário deve ter de 3 a 30 caracteres, usando só letras sem "
                   "acento, números, ponto, hífen ou sublinhado (ex.: ana.souza).",
        )
    return usuario


def _usuario_no_banco(usuario):
    return any(
        banco[colecao].find_one({"usuario": usuario}, {"_id": 1})
        for colecao in ("tutores", "prestadores")
    )


def _conferir_usuario_livre(usuario):
    if usuario != ADMIN_USUARIO:
        if not cache.pode_existir(usuario):
            estatisticas.contar("bf_evitou_banco")
            return
        if not _usuario_no_banco(usuario):
            return
    raise HTTPException(
        status_code=409,
        detail=f"O usuário '{usuario}' já está em uso. Escolha outro.",
    )


def _conferir_senha_nova(senha):
    if len(senha) < senhas.TAMANHO_MINIMO:
        raise HTTPException(
            status_code=400,
            detail=f"A senha deve ter pelo menos {senhas.TAMANHO_MINIMO} caracteres.",
        )


def _atualizar_grafo(funcao, *argumentos):
    try:
        funcao(*argumentos)
    except grafo.ERROS as erro:
        print(f"Neo4j indisponível, o grafo será acertado na próxima subida da API: {erro}")


def _redis_fora_do_ar(consequencia):
    return HTTPException(
        status_code=503, detail=f"O Redis está fora do ar: {consequencia}"
    )


def _login_indisponivel():
    return HTTPException(
        status_code=503,
        detail="O login está indisponível no momento. Tente de novo em instantes.",
    )


def _senha_correta(usuario, senha):
    if usuario == ADMIN_USUARIO:
        return senhas.textos_iguais(senha, ADMIN_SENHA)
    if not cache.pode_existir(usuario):
        estatisticas.contar("bf_evitou_banco")
        return False
    for colecao in ("tutores", "prestadores"):
        documento = banco[colecao].find_one({"usuario": usuario}, {"senha_hash": 1})
        if documento:
            return senhas.senha_confere(senha, documento.get("senha_hash"))
    return False


def _buscar_conta(usuario):
    if usuario == ADMIN_USUARIO:
        return {
            "perfil": "Administrador",
            "dados": {"usuario": usuario, "nome": "Administrador"},
            "origem": "configuracao",
        }
    conta = cache.buscar_conta(usuario)
    if conta:
        return {**conta, "origem": "cache"}

    for colecao, perfil in (("tutores", "Tutor"), ("prestadores", "Prestador")):
        documento = banco[colecao].find_one(
            {"usuario": usuario}, {"eventos": 0, **SEM_SENHA}
        )
        if documento:
            conta = jsonable_encoder({"perfil": perfil, "dados": _limpar(documento)})
            cache.guardar_conta(usuario, conta)
            return {**conta, "origem": "banco"}
    return None


def _usuario_logado(credenciais: Optional[HTTPAuthorizationCredentials] = Depends(portador)):
    if not credenciais:
        raise HTTPException(status_code=401, detail="Entre no sistema para continuar.")
    try:
        usuario = cache.usuario_da_sessao(credenciais.credentials)
    except RedisError:
        raise _login_indisponivel()
    if not usuario:
        raise HTTPException(status_code=401, detail="Sua sessão expirou. Entre de novo.")
    return usuario


def _admin_logado(usuario: str = Depends(_usuario_logado)):
    if usuario != ADMIN_USUARIO:
        raise HTTPException(
            status_code=403, detail="Só o administrador pode ver as estatísticas de uso."
        )
    return usuario


@app.post("/login")
def entrar(login: Login):
    usuario = login.usuario.strip().lower()
    conta = _buscar_conta(usuario) if _senha_correta(usuario, login.senha) else None
    if not conta:
        raise HTTPException(status_code=401, detail="Usuário ou senha incorretos.")
    try:
        token = cache.criar_sessao(usuario)
    except RedisError:
        raise _login_indisponivel()
    if conta["perfil"] != "Administrador":
        estatisticas.registrar_login(usuario)
    return {**conta, "token": token}


@app.get("/conta")
def minha_conta(usuario: str = Depends(_usuario_logado)):
    conta = _buscar_conta(usuario)
    if not conta:
        raise HTTPException(status_code=404, detail="Conta não encontrada. Entre de novo.")
    return conta


@app.post("/logout")
def sair(credenciais: Optional[HTTPAuthorizationCredentials] = Depends(portador)):
    if credenciais:
        try:
            cache.encerrar_sessao(credenciais.credentials)
        except RedisError:
            pass
    return {"mensagem": "Você saiu do sistema."}


@app.post("/tutores")
def criar_tutor(tutor: Tutor):
    documento = tutor.model_dump(exclude={"senha"})
    documento["usuario"] = _normalizar_usuario(tutor.usuario)
    _conferir_senha_nova(tutor.senha)
    _conferir_usuario_livre(documento["usuario"])
    documento["senha_hash"] = senhas.gerar_hash(tutor.senha)
    for pet in documento.get("pets", []):
        pet["pet_id"] = ObjectId()
    try:
        resultado = banco["tutores"].insert_one(documento)
        cache.registrar_usuario(documento["usuario"])
        _atualizar_grafo(grafo.registrar_tutor, documento)
        return {"mensagem": "Tutor cadastrado!", "id": str(resultado.inserted_id)}
    except Exception as erro:
        raise HTTPException(status_code=500, detail=str(erro))


@app.get("/tutores")
def listar_tutores():
    return _limpar(list(banco["tutores"].find({}, SEM_SENHA).limit(100)))


@app.post("/tutores/{tutor_id}/pets")
def adicionar_pet(tutor_id: str, pet: Pet):
    documento = pet.model_dump()
    documento["pet_id"] = ObjectId()
    tutor = banco["tutores"].find_one_and_update(
        {"_id": _id_valido(tutor_id)},
        {"$push": {"pets": documento}},
        projection={"usuario": 1},
        return_document=ReturnDocument.AFTER,
    )
    if not tutor:
        raise HTTPException(status_code=404, detail="Tutor não encontrado")
    cache.esquecer_conta(tutor["usuario"])
    _atualizar_grafo(grafo.registrar_pet, tutor["_id"], documento)
    return {"mensagem": "Pet adicionado ao tutor!", "pet_id": str(documento["pet_id"])}


@app.post("/prestadores")
def criar_prestador(prestador: Prestador):
    documento = prestador.model_dump(exclude={"senha"})
    documento["usuario"] = _normalizar_usuario(prestador.usuario)
    _conferir_senha_nova(prestador.senha)
    _conferir_usuario_livre(documento["usuario"])
    documento["senha_hash"] = senhas.gerar_hash(prestador.senha)
    for servico in documento.get("servicos_oferecidos", []):
        servico["servico_id"] = ObjectId()
    try:
        resultado = banco["prestadores"].insert_one(documento)
        cache.registrar_usuario(documento["usuario"])
        _atualizar_grafo(grafo.registrar_prestador, documento)
        return {"mensagem": "Prestador cadastrado!", "id": str(resultado.inserted_id)}
    except Exception as erro:
        raise HTTPException(status_code=500, detail=str(erro))


@app.get("/prestadores")
def listar_prestadores():
    return _limpar(list(banco["prestadores"].find({}, SEM_SENHA).limit(100)))


@app.post("/prestadores/{prestador_id}/servicos")
def adicionar_servico(prestador_id: str, servico: ServicoOferecido):
    if servico.tipo not in ("Passeio", "Hospedagem"):
        raise HTTPException(status_code=400, detail="Tipo deve ser Passeio ou Hospedagem")
    if servico.tipo == "Hospedagem" and not servico.max_diarias:
        raise HTTPException(
            status_code=400,
            detail="Na hospedagem, informe quantas diárias estão disponíveis (1 a 10).",
        )
    documento = servico.model_dump()
    documento["servico_id"] = ObjectId()
    prestador = banco["prestadores"].find_one_and_update(
        {"_id": _id_valido(prestador_id)},
        {"$push": {"servicos_oferecidos": documento}},
        projection={"usuario": 1},
        return_document=ReturnDocument.AFTER,
    )
    if not prestador:
        raise HTTPException(status_code=404, detail="Prestador não encontrado")
    cache.esquecer_conta(prestador["usuario"])
    _atualizar_grafo(grafo.registrar_servico, prestador["_id"], documento)
    return {
        "mensagem": "Serviço adicionado ao prestador!",
        "servico_id": str(documento["servico_id"]),
    }


@app.get("/servicos")
def listar_servicos():
    catalogo = []
    for prestador in banco["prestadores"].find():
        for servico in prestador.get("servicos_oferecidos", []):
            item = _limpar(dict(servico))
            item["prestador_id"] = str(prestador["_id"])
            item["prestador_nome"] = prestador.get("nome")
            catalogo.append(item)
    return catalogo


def _conferir_compatibilidade(pet, servico):
    nome = pet.get("nome", "pet")
    especies = servico.get("especies_aceitas") or []
    portes = servico.get("portes_aceitos") or []
    if especies and pet.get("especie") not in especies:
        return f"{nome} é {pet.get('especie')} e o serviço aceita: {', '.join(especies)}."
    if portes and pet.get("porte") not in portes:
        return f"{nome} é de porte {pet.get('porte')} e o serviço aceita: {', '.join(portes)}."
    if pet.get("possui_alergia") and not servico.get("aceita_animais_com_alergia_doenca"):
        return f"{nome} tem alergia/doença e esse serviço não aceita."
    return None


@app.post("/eventos")
def solicitar_evento(pedido: EventoSolicitacao):
    tutor = banco["tutores"].find_one({"_id": _id_valido(pedido.tutor_id)})
    if not tutor:
        raise HTTPException(status_code=404, detail="Tutor não encontrado")

    prestador = banco["prestadores"].find_one({"_id": _id_valido(pedido.prestador_id)})
    if not prestador:
        raise HTTPException(status_code=404, detail="Prestador não encontrado")

    servico = next(
        (
            s for s in prestador.get("servicos_oferecidos", [])
            if str(s.get("servico_id")) == pedido.servico_id
        ),
        None,
    )
    if not servico:
        raise HTTPException(status_code=404, detail="Serviço não encontrado nesse prestador")

    ids_pets = set(pedido.pets_envolvidos)
    pets = [p for p in tutor.get("pets", []) if str(p.get("pet_id")) in ids_pets]
    if not pets:
        raise HTTPException(status_code=400, detail="Escolha pelo menos um pet seu.")

    for pet in pets:
        problema = _conferir_compatibilidade(pet, servico)
        if problema:
            raise HTTPException(status_code=400, detail=problema)

    if servico.get("tipo") == "Hospedagem":
        diarias = pedido.qtde_diarias or 1
        disponiveis = servico.get("max_diarias") or 10
        if diarias > disponiveis:
            raise HTTPException(
                status_code=400,
                detail=f"Esse serviço tem no máximo {disponiveis} diárias disponíveis.",
            )
        valor_total = float(servico.get("valor", 0)) * diarias
        data_fim = pedido.data_inicio + timedelta(days=diarias)
    else:
        diarias = None
        valor_total = float(servico.get("valor", 0))
        data_fim = pedido.data_inicio

    documento = {
        "evento_id": ObjectId(),
        "tipo_evento": servico.get("tipo"),
        "status": "Solicitado",
        "data_inicio": pedido.data_inicio,
        "data_fim": data_fim,
        "qtde_diarias": diarias,
        "valor_total": valor_total,
        "tutor_id": tutor["_id"],
        "prestador_id": prestador["_id"],
        "servico_id": servico.get("servico_id"),
        "pets_envolvidos": [p["pet_id"] for p in pets],
        "snapshot": {
            "tutor_nome": tutor.get("nome"),
            "prestador_nome": prestador.get("nome"),
            "pets_nomes": [p.get("nome") for p in pets],
        },
    }
    try:
        banco["prestadores"].update_one(
            {"_id": prestador["_id"]}, {"$push": {"eventos": documento}}
        )
        banco["tutores"].update_one(
            {"_id": tutor["_id"]}, {"$push": {"eventos": documento}}
        )
        return {
            "mensagem": "Solicitação enviada! Aguarde o prestador aceitar.",
            "id": str(documento["evento_id"]),
            "valor_total": valor_total,
        }
    except Exception as erro:
        raise HTTPException(status_code=500, detail=str(erro))


@app.get("/eventos")
def listar_eventos(
    tutor_id: Optional[str] = None,
    prestador_id: Optional[str] = None,
    status: Optional[str] = None,
):
    if tutor_id:
        eventos = consultas.listar_eventos("tutores", _id_valido(tutor_id), status)
    elif prestador_id:
        eventos = consultas.listar_eventos("prestadores", _id_valido(prestador_id), status)
    else:
        eventos = consultas.listar_eventos("prestadores", None, status)
    return _limpar(eventos)


@app.patch("/eventos/{evento_id}/status")
def atualizar_status(evento_id: str, atualizacao: AtualizacaoStatus):
    if atualizacao.status not in STATUS_EVENTO:
        raise HTTPException(
            status_code=400,
            detail=f"Status inválido. Use um destes: {', '.join(STATUS_EVENTO)}",
        )
    id_evento = _id_valido(evento_id)
    alteracao = {"$set": {"eventos.$.status": atualizacao.status}}
    prestador = banco["prestadores"].find_one_and_update(
        {"eventos.evento_id": id_evento},
        alteracao,
        projection={"eventos.$": 1},
    )
    if not prestador:
        raise HTTPException(status_code=404, detail="Evento não encontrado")
    banco["tutores"].update_one({"eventos.evento_id": id_evento}, alteracao)
    evento = {**prestador["eventos"][0], "status": atualizacao.status}
    _atualizar_grafo(grafo.atualizar_atendimento, evento)
    return {"mensagem": f"Evento agora está como '{atualizacao.status}'."}


def _pet_do_tutor(tutor_id, pet_id):
    tutor = banco["tutores"].find_one({"_id": _id_valido(tutor_id)}, {"pets": 1})
    if not tutor:
        raise HTTPException(status_code=404, detail="Tutor não encontrado")

    pet = next(
        (p for p in tutor.get("pets", []) if str(p.get("pet_id")) == pet_id),
        None,
    )
    if not pet:
        raise HTTPException(
            status_code=404,
            detail="Pet não encontrado: ele precisa estar cadastrado nesse tutor.",
        )
    return pet


@app.get("/tutores/{tutor_id}/pets/{pet_id}/servicos-compativeis")
def listar_servicos_compativeis(tutor_id: str, pet_id: str):
    pet = _pet_do_tutor(tutor_id, pet_id)
    return _limpar(consultas.servicos_compativeis(pet))


@app.get("/tutores/{tutor_id}/pets/{pet_id}/recomendacoes")
def recomendar_servicos(tutor_id: str, pet_id: str):
    pet = _pet_do_tutor(tutor_id, pet_id)
    try:
        return grafo.recomendar(str(pet["pet_id"]))
    except grafo.ERROS:
        raise HTTPException(
            status_code=503,
            detail="As recomendações estão indisponíveis no momento. Tente de novo em instantes.",
        )


@app.get("/prestadores/{prestador_id}/faturamento")
def consultar_faturamento(prestador_id: str):
    id_prestador = _id_valido(prestador_id)
    if not banco["prestadores"].find_one({"_id": id_prestador}, {"_id": 1}):
        raise HTTPException(status_code=404, detail="Prestador não encontrado")
    return consultas.faturamento_prestador(id_prestador)


def _rotas_contadas():
    return [
        f"{metodo} {rota.path}"
        for rota in app.routes
        if isinstance(rota, APIRoute) and not rota.path.startswith(ROTAS_FORA_DA_CONTAGEM)
        for metodo in sorted(rota.methods)
    ]


ESTATISTICAS_INDISPONIVEIS = "as estatísticas de uso estão indisponíveis no momento."


@app.get("/estatisticas")
def consultar_estatisticas(admin: str = Depends(_admin_logado)):
    try:
        return estatisticas.painel(
            _rotas_contadas(), _usuarios_cadastrados(), cache.CHAVE_BLOOM
        )
    except RedisError:
        raise _redis_fora_do_ar(ESTATISTICAS_INDISPONIVEIS)


@app.get("/estatisticas/grafo")
def consultar_grafo(admin: str = Depends(_admin_logado)):
    try:
        return {**grafo.resumo(), "centralidade": grafo.centralidade()}
    except grafo.ERROS:
        raise HTTPException(
            status_code=503,
            detail="O Neo4j está fora do ar: o grafo está indisponível no momento.",
        )


@app.get("/estatisticas/bloom/{usuario}")
def testar_bloom(usuario: str, admin: str = Depends(_admin_logado)):
    usuario = usuario.strip().lower()
    try:
        talvez = cache.consultar_bloom(usuario)
    except RedisError:
        raise _redis_fora_do_ar(ESTATISTICAS_INDISPONIVEIS)
    return {
        "usuario": usuario,
        "pode_existir": talvez,
        "existe_no_banco": (
            (usuario == ADMIN_USUARIO or _usuario_no_banco(usuario)) if talvez else None
        ),
    }
