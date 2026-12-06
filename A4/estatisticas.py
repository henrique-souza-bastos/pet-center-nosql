from datetime import date, timedelta

from redis.exceptions import RedisError

from database import PREFIXO, redis_cliente

CHAVE_CMS_ROTAS = PREFIXO + "cms:rotas"
CHAVE_CMS_LOGINS = PREFIXO + "cms:logins"
CONTADORES = ["logins", "cache_acertos", "cache_falhas", "bf_evitou_banco"]


def _chave_unicos(dia):
    return f"{PREFIXO}unicos:{dia.isoformat()}"


def _chave_contador(nome):
    return f"{PREFIXO}contador:{nome}"


def preparar():
    for chave in (CHAVE_CMS_ROTAS, CHAVE_CMS_LOGINS):
        if not redis_cliente.exists(chave):
            redis_cliente.cms().initbyprob(chave, 0.001, 0.01)


def contar(nome):
    try:
        redis_cliente.incr(_chave_contador(nome))
    except RedisError:
        pass


def registrar_login(usuario):
    try:
        redis_cliente.pfadd(_chave_unicos(date.today()), usuario)
        redis_cliente.cms().incrby(CHAVE_CMS_LOGINS, [usuario], [1])
        redis_cliente.incr(_chave_contador("logins"))
    except RedisError:
        pass


def registrar_requisicao(rota):
    try:
        redis_cliente.cms().incrby(CHAVE_CMS_ROTAS, [rota], [1])
    except RedisError:
        pass


def _frequencias(chave, itens, campo_item, campo_total):
    if not itens:
        return []
    totais = redis_cliente.cms().query(chave, *itens)
    linhas = [
        {campo_item: item, campo_total: total}
        for item, total in zip(itens, totais) if total > 0
    ]
    return sorted(linhas, key=lambda linha: linha[campo_total], reverse=True)


def painel(rotas, usuarios, chave_bloom):
    hoje = date.today()
    dias = [hoje - timedelta(days=atras) for atras in range(29, -1, -1)]
    chaves_dias = [_chave_unicos(dia) for dia in dias]

    leitura = redis_cliente.pipeline()
    for chave in chaves_dias:
        leitura.pfcount(chave)
    leitura.pfcount(*chaves_dias[-7:])
    leitura.pfcount(*chaves_dias)
    for nome in CONTADORES:
        leitura.get(_chave_contador(nome))
    for chave in (chave_bloom, chaves_dias[-1], CHAVE_CMS_ROTAS, CHAVE_CMS_LOGINS):
        leitura.memory_usage(chave)
    respostas = leitura.execute()

    por_dia = respostas[:30]
    semana, mes = respostas[30:32]
    contadores = respostas[32:32 + len(CONTADORES)]
    memorias = respostas[32 + len(CONTADORES):]

    bloom = redis_cliente.bf().info(chave_bloom)
    sketch = redis_cliente.cms().info(CHAVE_CMS_ROTAS)

    return {
        "usuarios_unicos": {
            "hoje": por_dia[-1],
            "ultimos_7_dias": semana,
            "ultimos_30_dias": mes,
            "por_dia": [
                {"dia": dia.isoformat(), "usuarios_unicos": total}
                for dia, total in zip(dias, por_dia)
            ],
        },
        "contadores": {
            nome: int(valor or 0) for nome, valor in zip(CONTADORES, contadores)
        },
        "rotas": _frequencias(CHAVE_CMS_ROTAS, rotas, "rota", "requisicoes"),
        "logins_por_usuario": _frequencias(CHAVE_CMS_LOGINS, usuarios, "usuario", "logins"),
        "estruturas": [
            {
                "estrutura": "Bloom filter",
                "chave": chave_bloom,
                "memoria_bytes": memorias[0] or 0,
                "uso": "Nomes de usuário já cadastrados",
                "detalhe": f"{bloom.insertedNum} usuários de até {bloom.capacity}, 1% de falso positivo",
            },
            {
                "estrutura": "HyperLogLog",
                "chave": chaves_dias[-1],
                "memoria_bytes": memorias[1] or 0,
                "uso": "Usuários únicos do dia (uma chave por dia)",
                "detalhe": "Erro padrão de 0,81%",
            },
            {
                "estrutura": "Count-min sketch",
                "chave": CHAVE_CMS_ROTAS,
                "memoria_bytes": memorias[2] or 0,
                "uso": "Requisições por funcionalidade",
                "detalhe": f"{sketch.width} colunas × {sketch.depth} linhas, {sketch.count} contagens",
            },
            {
                "estrutura": "Count-min sketch",
                "chave": CHAVE_CMS_LOGINS,
                "memoria_bytes": memorias[3] or 0,
                "uso": "Logins por usuário",
                "detalhe": "Pode contar a mais, nunca a menos",
            },
        ],
    }
