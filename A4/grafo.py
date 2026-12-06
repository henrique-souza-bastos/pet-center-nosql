from neo4j import RoutingControl
from neo4j.exceptions import DriverError, Neo4jError

from database import NEO4J_DATABASE as BANCO
from database import grafo_driver

ERROS = (Neo4jError, DriverError)
ROTULOS = ["Tutor", "Pet", "Prestador", "Servico"]
RELACIONAMENTOS = ["TEM", "OFERECE", "CONTRATOU"]

NOVOS_TUTORES = """
UNWIND $tutores AS dados
MERGE (tutor:Tutor {id: dados.id})
SET tutor += dados
"""

NOVOS_PETS = """
UNWIND $pets AS item
MATCH (tutor:Tutor {id: item.dono_id})
MERGE (pet:Pet {id: item.dados.id})
SET pet += item.dados
MERGE (tutor)-[:TEM]->(pet)
"""

NOVOS_PRESTADORES = """
UNWIND $prestadores AS dados
MERGE (prestador:Prestador {id: dados.id})
SET prestador += dados
"""

NOVOS_SERVICOS = """
UNWIND $servicos AS item
MATCH (prestador:Prestador {id: item.dono_id})
MERGE (servico:Servico {id: item.dados.id})
SET servico += item.dados
MERGE (prestador)-[:OFERECE]->(servico)
"""

NOVOS_ATENDIMENTOS = """
UNWIND $atendimentos AS item
MATCH (pet:Pet {id: item.pet_id})
MATCH (servico:Servico {id: item.servico_id})
MERGE (pet)-[contrato:CONTRATOU {evento_id: item.evento_id}]->(servico)
SET contrato.data = item.data, contrato.valor_total = item.valor_total
"""

APAGAR_ATENDIMENTO = """
MATCH ()-[contrato:CONTRATOU {evento_id: $evento_id}]->()
DELETE contrato
"""

RECOMENDACOES = """
MATCH (pet:Pet {id: $pet_id})-[:CONTRATOU]->(:Servico)<-[:CONTRATOU]-(outro:Pet)
      -[:CONTRATOU]->(sugestao:Servico)<-[:OFERECE]-(prestador:Prestador)
WHERE outro <> pet
  AND NOT EXISTS { (pet)-[:CONTRATOU]->(sugestao) }
  AND (size(sugestao.especies_aceitas) = 0 OR pet.especie IN sugestao.especies_aceitas)
  AND (size(sugestao.portes_aceitos) = 0 OR pet.porte IN sugestao.portes_aceitos)
  AND (NOT pet.possui_alergia OR sugestao.aceita_alergia)
WITH sugestao, prestador, collect(DISTINCT outro.nome) AS pets
RETURN sugestao.id AS servico_id, prestador.id AS prestador_id,
       prestador.nome AS prestador_nome, sugestao.tipo AS tipo,
       sugestao.descricao AS descricao, sugestao.valor AS valor,
       size(pets) AS pets_em_comum, pets
ORDER BY pets_em_comum DESC, valor ASC
LIMIT 3
"""

CENTRALIDADE_PRESTADORES = """
MATCH (prestador:Prestador)
OPTIONAL MATCH (prestador)-[:OFERECE]->(:Servico)<-[contrato:CONTRATOU]-(pet:Pet)<-[:TEM]-(tutor:Tutor)
RETURN prestador.nome AS prestador, count(DISTINCT pet) AS pets,
       count(DISTINCT tutor) AS tutores, count(contrato) AS atendimentos
ORDER BY pets DESC, atendimentos DESC, prestador
"""

CENTRALIDADE_SERVICOS = """
MATCH (prestador:Prestador)-[:OFERECE]->(servico:Servico)
OPTIONAL MATCH (servico)<-[contrato:CONTRATOU]-(pet:Pet)
RETURN prestador.nome AS prestador, servico.tipo AS tipo, servico.descricao AS descricao,
       count(DISTINCT pet) AS pets, count(contrato) AS atendimentos
ORDER BY pets DESC, atendimentos DESC, prestador
"""

CONTAGEM_NOS = "MATCH (no) RETURN labels(no)[0] AS rotulo, count(*) AS total"
CONTAGEM_RELACIONAMENTOS = "MATCH ()-[ligacao]->() RETURN type(ligacao) AS tipo, count(*) AS total"

NOS_DO_DESENHO = """
MATCH (no)
RETURN no.id AS id, labels(no)[0] AS rotulo,
       coalesce(no.nome, no.tipo + ' ' + no.descricao) AS nome
"""

LIGACOES_DO_DESENHO = """
MATCH (origem)-[ligacao]->(destino)
RETURN origem.id AS de, destino.id AS para, type(ligacao) AS tipo, count(*) AS vezes
"""


def _escrever(*comandos):
    def transacao(tx):
        for consulta, parametros in comandos:
            tx.run(consulta, parametros).consume()

    with grafo_driver.session(database=BANCO) as sessao:
        sessao.execute_write(transacao)


def _ler(consulta, **parametros):
    registros, _, _ = grafo_driver.execute_query(
        consulta, parametros, database_=BANCO, routing_=RoutingControl.READ
    )
    return [registro.data() for registro in registros]


def _descricao(servico):
    if servico.get("tipo") == "Hospedagem":
        return f"até {servico.get('max_diarias') or 10} diárias"
    return servico.get("tempo_duracao") or ""


def _dados_conta(conta):
    return {"id": str(conta["_id"]), "usuario": conta.get("usuario"), "nome": conta.get("nome")}


def _dados_pet(dono_id, pet):
    return {
        "dono_id": str(dono_id),
        "dados": {
            "id": str(pet["pet_id"]),
            "nome": pet.get("nome"),
            "especie": pet.get("especie"),
            "porte": pet.get("porte"),
            "possui_alergia": bool(pet.get("possui_alergia")),
        },
    }


def _dados_servico(dono_id, servico):
    return {
        "dono_id": str(dono_id),
        "dados": {
            "id": str(servico["servico_id"]),
            "tipo": servico.get("tipo"),
            "descricao": _descricao(servico),
            "valor": float(servico.get("valor") or 0),
            "especies_aceitas": list(servico.get("especies_aceitas") or []),
            "portes_aceitos": list(servico.get("portes_aceitos") or []),
            "aceita_alergia": bool(servico.get("aceita_animais_com_alergia_doenca")),
        },
    }


def _atendimentos(evento):
    if evento.get("status") != "Concluído":
        return []
    return [
        {
            "evento_id": str(evento["evento_id"]),
            "pet_id": str(pet_id),
            "servico_id": str(evento["servico_id"]),
            "data": evento["data_inicio"].date(),
            "valor_total": float(evento.get("valor_total") or 0),
        }
        for pet_id in evento.get("pets_envolvidos", [])
    ]


def _comandos_tutores(tutores):
    return [
        (NOVOS_TUTORES, {"tutores": [_dados_conta(t) for t in tutores]}),
        (NOVOS_PETS, {"pets": [
            _dados_pet(t["_id"], pet) for t in tutores for pet in t.get("pets", [])
        ]}),
    ]


def _comandos_prestadores(prestadores):
    return [
        (NOVOS_PRESTADORES, {"prestadores": [_dados_conta(p) for p in prestadores]}),
        (NOVOS_SERVICOS, {"servicos": [
            _dados_servico(p["_id"], servico)
            for p in prestadores for servico in p.get("servicos_oferecidos", [])
        ]}),
    ]


def preparar():
    for rotulo in ROTULOS:
        grafo_driver.execute_query(
            f"CREATE CONSTRAINT {rotulo.lower()}_id IF NOT EXISTS "
            f"FOR (no:{rotulo}) REQUIRE no.id IS UNIQUE",
            database_=BANCO,
        )


def reconstruir(tutores, prestadores):
    atendimentos = [
        item for p in prestadores for evento in p.get("eventos", [])
        for item in _atendimentos(evento)
    ]
    _escrever(
        ("MATCH (no) DETACH DELETE no", {}),
        *_comandos_tutores(tutores),
        *_comandos_prestadores(prestadores),
        (NOVOS_ATENDIMENTOS, {"atendimentos": atendimentos}),
    )


def registrar_tutor(tutor):
    _escrever(*_comandos_tutores([tutor]))


def registrar_prestador(prestador):
    _escrever(*_comandos_prestadores([prestador]))


def registrar_pet(tutor_id, pet):
    _escrever((NOVOS_PETS, {"pets": [_dados_pet(tutor_id, pet)]}))


def registrar_servico(prestador_id, servico):
    _escrever((NOVOS_SERVICOS, {"servicos": [_dados_servico(prestador_id, servico)]}))


def atualizar_atendimento(evento):
    _escrever(
        (APAGAR_ATENDIMENTO, {"evento_id": str(evento["evento_id"])}),
        (NOVOS_ATENDIMENTOS, {"atendimentos": _atendimentos(evento)}),
    )


def recomendar(pet_id):
    return _ler(RECOMENDACOES, pet_id=pet_id)


def centralidade():
    return {
        "prestadores": _ler(CENTRALIDADE_PRESTADORES),
        "servicos": _ler(CENTRALIDADE_SERVICOS),
    }


def resumo():
    nos = {linha["rotulo"]: linha["total"] for linha in _ler(CONTAGEM_NOS)}
    ligacoes = {linha["tipo"]: linha["total"] for linha in _ler(CONTAGEM_RELACIONAMENTOS)}
    return {
        "nos": {rotulo: nos.get(rotulo, 0) for rotulo in ROTULOS},
        "relacionamentos": {tipo: ligacoes.get(tipo, 0) for tipo in RELACIONAMENTOS},
        "desenho": {"nos": _ler(NOS_DO_DESENHO), "ligacoes": _ler(LIGACOES_DO_DESENHO)},
    }
