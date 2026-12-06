from datetime import date, datetime, time, timedelta
from urllib.parse import quote

import requests
import streamlit as st

API_URL = "http://127.0.0.1:8000"
FORMATO = "DD/MM/YYYY"

ESPECIES = ["Cachorro", "Gato", "Outro"]
PORTES = ["Pequeno", "Médio", "Grande"]

SEM_CONEXAO = "Não foi possível conectar ao Pet Center. Tente de novo em instantes."
FUNCIONALIDADES = {
    "POST /login": "Entrar",
    "GET /conta": "Recarregar a conta",
    "POST /logout": "Sair",
    "POST /tutores": "Criar conta de tutor",
    "GET /tutores": "Listar tutores",
    "POST /tutores/{tutor_id}/pets": "Cadastrar pet",
    "POST /prestadores": "Criar conta de prestador",
    "GET /prestadores": "Listar prestadores",
    "POST /prestadores/{prestador_id}/servicos": "Cadastrar serviço",
    "GET /servicos": "Ver serviços disponíveis",
    "POST /eventos": "Solicitar serviço",
    "GET /eventos": "Ver agendamentos e solicitações",
    "PATCH /eventos/{evento_id}/status": "Aceitar ou recusar solicitação",
    "GET /tutores/{tutor_id}/pets/{pet_id}/servicos-compativeis": "Serviços para o meu pet",
    "GET /tutores/{tutor_id}/pets/{pet_id}/recomendacoes": "Recomendados para o meu pet",
    "GET /prestadores/{prestador_id}/faturamento": "Faturamento",
}
CORES_GRAFO = {
    "Tutor": "#F8CBAD", "Pet": "#C5E0B4", "Servico": "#FFE699", "Prestador": "#BDD7EE",
}

HOJE = date.today()
MIN_ADULTO, MIN_PET = date(1930, 1, 1), date(1995, 1, 1)
MAX_AGENDA = HOJE + timedelta(days=365)

st.set_page_config(page_title="Pet Center", page_icon="🐾", layout="centered")
st.title("🐾 Pet Center")


def cabecalho():
    token = st.session_state.get("token")
    return {"Authorization": f"Bearer {token}"} if token else {}


def buscar(caminho):
    try:
        resposta = requests.get(f"{API_URL}{caminho}", headers=cabecalho(), timeout=10)
        if resposta.status_code == 200:
            return resposta.json()
    except requests.exceptions.ConnectionError:
        st.error(SEM_CONEXAO)
    return []


def enviar(caminho, payload, sucesso="Cadastrado com sucesso!"):
    try:
        resposta = requests.post(
            f"{API_URL}{caminho}", json=payload, headers=cabecalho(), timeout=10
        )
        if resposta.status_code == 200:
            st.success(sucesso)
            return True
        st.error(f"Não deu certo: {resposta.json().get('detail')}")
    except requests.exceptions.ConnectionError:
        st.error(SEM_CONEXAO)
    return False


def mudar_status(evento_id, status):
    try:
        resposta = requests.patch(
            f"{API_URL}/eventos/{evento_id}/status", json={"status": status},
            headers=cabecalho(), timeout=10,
        )
        if resposta.status_code == 200:
            return True
        st.error(f"Não deu certo: {resposta.json().get('detail')}")
    except requests.exceptions.ConnectionError:
        st.error(SEM_CONEXAO)
    return False


def br(valor, com_hora=False):
    if not valor:
        return "—"
    texto = str(valor)
    try:
        momento = datetime.fromisoformat(texto.replace("Z", "+00:00"))
        return momento.strftime("%d/%m/%Y %H:%M" if com_hora else "%d/%m/%Y")
    except ValueError:
        try:
            return datetime.strptime(texto[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
        except ValueError:
            return texto


def rotulo_servico(s):
    if s.get("tipo") == "Hospedagem":
        return (
            f"{s.get('prestador_nome')} · Hospedagem · R$ {s.get('valor', 0):.2f} a diária"
            f" (até {s.get('max_diarias') or 10} diárias)"
        )
    return (
        f"{s.get('prestador_nome')} · Passeio {s.get('tempo_duracao') or ''}"
        f" · R$ {s.get('valor', 0):.2f}"
    )


def juntar_nomes(nomes):
    return nomes[0] if len(nomes) == 1 else f"{', '.join(nomes[:-1])} e {nomes[-1]}"


def nome_do_servico(tipo, descricao):
    return f"{tipo} ({descricao})" if tipo == "Hospedagem" else f"{tipo} {descricao}"


def desenho_do_grafo(desenho):
    linhas = [
        "digraph {",
        "rankdir=LR; ranksep=1.2;",
        'node [shape=box, style="filled,rounded", fontname="Helvetica", fontsize=11];',
        'edge [fontname="Helvetica", fontsize=9, color="#7F7F7F"];',
    ]
    for no in desenho["nos"]:
        nome = str(no["nome"]).replace('"', "'")
        cor = CORES_GRAFO.get(no["rotulo"], "#D9D9D9")
        linhas.append(f'"{no["id"]}" [label="{nome}", fillcolor="{cor}"];')
    for ligacao in desenho["ligacoes"]:
        rotulo = ligacao["tipo"] + (f" ×{ligacao['vezes']}" if ligacao["vezes"] > 1 else "")
        if ligacao["tipo"] == "OFERECE":
            linhas.append(
                f'"{ligacao["para"]}" -> "{ligacao["de"]}" [label="{rotulo}", dir=back];'
            )
        else:
            linhas.append(f'"{ligacao["de"]}" -> "{ligacao["para"]}" [label="{rotulo}"];')
    linhas.append("}")
    return "\n".join(linhas)


st.session_state.setdefault("token", None)
st.session_state.setdefault("tela", "inicio")
st.session_state.setdefault("aviso", None)


def ir_para(tela):
    st.session_state["tela"] = tela
    st.rerun()


def entrar_na_conta(usuario, senha):
    try:
        resposta = requests.post(
            f"{API_URL}/login", json={"usuario": usuario, "senha": senha}, timeout=10
        )
        if resposta.status_code == 200:
            st.session_state["token"] = resposta.json()["token"]
            return True
        st.error(resposta.json().get("detail"))
    except requests.exceptions.ConnectionError:
        st.error(SEM_CONEXAO)
    return False


def sair_da_conta(aviso=None):
    try:
        requests.post(f"{API_URL}/logout", headers=cabecalho(), timeout=10)
    except requests.exceptions.ConnectionError:
        pass
    st.session_state["token"] = None
    st.session_state["aviso"] = aviso
    ir_para("login" if aviso else "inicio")


def carregar_conta():
    try:
        resposta = requests.get(f"{API_URL}/conta", headers=cabecalho(), timeout=10)
        if resposta.status_code == 200:
            return resposta.json()
        if resposta.status_code in (401, 404):
            sair_da_conta(resposta.json().get("detail"))
        st.error(resposta.json().get("detail"))
    except requests.exceptions.ConnectionError:
        st.error(SEM_CONEXAO)
    return None


if not st.session_state["token"]:
    tela = st.session_state["tela"]

    if tela == "inicio":
        st.subheader("Boas-vindas!")
        st.write("Passeios e hospedagem para o seu pet, com quem entende do assunto.")
        with st.container(border=True):
            if st.button("Entrar", type="primary", use_container_width=True):
                ir_para("login")
            if st.button("Criar conta", use_container_width=True):
                ir_para("cadastro")

    elif tela == "login":
        st.subheader("Entrar")
        if st.session_state["aviso"]:
            st.warning(st.session_state["aviso"])
            st.session_state["aviso"] = None
        with st.form("form_login"):
            usuario = st.text_input("Usuário", placeholder="Ex: ana.souza")
            senha = st.text_input("Senha", type="password")
            entrar = st.form_submit_button("Entrar", type="primary", use_container_width=True)
        if entrar:
            usuario = usuario.strip().lower()
            if not (usuario and senha):
                st.warning("Digite o seu usuário e a sua senha.")
            elif entrar_na_conta(usuario, senha):
                ir_para("inicio")
        st.caption("Ainda não tem conta?")
        if st.button("Criar conta"):
            ir_para("cadastro")
        if st.button("← Voltar"):
            ir_para("inicio")

    else:
        st.subheader("Criar conta")
        tipo_conta = st.radio(
            "Quero me cadastrar como", ["Tutor", "Prestador"], horizontal=True,
            captions=["Tenho pet e procuro serviços", "Ofereço passeio ou hospedagem"],
        )
        with st.form("form_cadastro"):
            usuario = st.text_input(
                "Usuário (é com ele que você vai entrar)", placeholder="Ex: ana.souza",
                help="De 3 a 30 caracteres: letras sem acento, números, ponto, hífen ou sublinhado.",
            )
            senha = st.text_input(
                "Senha", type="password", help="Pelo menos 6 caracteres."
            )
            confirmacao = st.text_input("Confirme a senha", type="password")
            nome = st.text_input(
                "Nome completo" if tipo_conta == "Tutor" else "Nome (seu ou do estabelecimento)",
                placeholder="Ex: Ana Souza" if tipo_conta == "Tutor" else "Ex: João Passeios",
            )
            endereco = st.text_input(
                "Endereço", placeholder="Ex: Rua Goiás, 100 - Santa Mônica, Uberlândia/MG"
            )
            telefone = st.text_input("Telefone", placeholder="Ex: (34) 99999-0001")
            nascimento = st.date_input(
                "Data de nascimento", value=date(1995, 1, 1),
                min_value=MIN_ADULTO, max_value=HOJE, format=FORMATO,
            )
            if tipo_conta == "Prestador":
                tipos = st.selectbox("O que você oferece?", ["Passeio", "Hospedagem", "Ambos"])
            criar = st.form_submit_button("Criar conta", type="primary", use_container_width=True)

        if criar:
            usuario = usuario.strip().lower()
            if not (usuario and nome.strip() and telefone.strip() and senha):
                st.warning("Preencha pelo menos usuário, senha, nome e telefone.")
            elif len(senha) < 6:
                st.warning("A senha deve ter pelo menos 6 caracteres.")
            elif senha != confirmacao:
                st.warning("As duas senhas não são iguais.")
            else:
                corpo = {
                    "usuario": usuario, "senha": senha,
                    "nome": nome.strip(), "endereco": endereco.strip(),
                    "telefone": telefone.strip(), "data_nascimento": nascimento.isoformat(),
                }
                if tipo_conta == "Prestador":
                    corpo["tipos_servicos_gerais"] = tipos
                rota = "/tutores" if tipo_conta == "Tutor" else "/prestadores"
                if enviar(rota, corpo, "Conta criada!") and entrar_na_conta(usuario, senha):
                    ir_para("inicio")
        st.caption("Já tem conta?")
        if st.button("Entrar"):
            ir_para("login")
        if st.button("← Voltar"):
            ir_para("inicio")

    st.stop()


conta = carregar_conta()
if st.sidebar.button("Sair", use_container_width=True):
    sair_da_conta()
if not conta:
    st.warning("Não foi possível carregar a sua conta. Tente de novo ou saia e entre outra vez.")
    st.stop()

perfil, eu = conta["perfil"], conta["dados"]
st.sidebar.markdown(f"**{eu['nome']}**")
st.sidebar.caption(f"@{eu.get('usuario', '')} · {perfil}")


if perfil == "Tutor":
    st.caption(f"Conectado como tutor: **{eu['nome']}**")
    meus_pets = eu.get("pets", [])
    aba_pets, aba_para_pet, aba_agenda = st.tabs(
        ["🐾 Meus pets", "✨ Para o meu pet", "📅 Meus agendamentos"]
    )

    with aba_pets:
        if meus_pets:
            st.table([
                {
                    "Nome": p.get("nome", ""),
                    "Espécie": p.get("especie", ""),
                    "Raça": p.get("raca", ""),
                    "Porte": p.get("porte", ""),
                    "Peso (kg)": p.get("peso_kg", ""),
                    "Nascimento": f"{br((p.get('data_nascimento') or {}).get('data'))}"
                                  f" ({(p.get('data_nascimento') or {}).get('tipo', '')})",
                    "Alergia": "Sim" if p.get("possui_alergia") else "Não",
                    "Passeios/dia": p.get("qtde_passeios_dia", ""),
                }
                for p in meus_pets
            ])
        else:
            st.info("Você ainda não cadastrou nenhum pet.")

        with st.expander("➕ Cadastrar um pet", expanded=not meus_pets):
            with st.form("form_pet"):
                nome = st.text_input("Nome do pet", placeholder="Ex: Rex")
                especie = st.selectbox("Espécie", ESPECIES)
                raca = st.text_input("Raça", value="SRD")
                peso = st.number_input("Peso (kg)", min_value=0.1, value=10.0, step=0.5)
                porte = st.selectbox("Porte", PORTES)
                nasc = st.date_input(
                    "Data de nascimento do pet", value=date(2021, 1, 1),
                    min_value=MIN_PET, max_value=HOJE, format=FORMATO,
                )
                nasc_tipo = st.selectbox("Essa data é", ["Exata", "Aproximada"])
                tem_alergia = st.checkbox("Possui alergia ou doença")
                detalhes = st.text_input("Detalhes da alergia/doença (se houver)")
                qtde = st.selectbox("Passeios por dia", [1, 2, 3])
                obs = st.text_area("Observações (opcional)")
                if st.form_submit_button("Cadastrar pet"):
                    if enviar(f"/tutores/{eu['_id']}/pets", {
                        "nome": nome, "especie": especie, "raca": raca,
                        "peso_kg": peso, "porte": porte,
                        "data_nascimento": {"data": nasc.isoformat(), "tipo": nasc_tipo},
                        "possui_alergia": tem_alergia,
                        "detalhes_alergia": detalhes if tem_alergia else None,
                        "qtde_passeios_dia": qtde,
                        "observacoes": obs or None,
                    }, "Pet cadastrado!"):
                        st.rerun()

    with aba_para_pet:
        if not meus_pets:
            st.info("Cadastre um pet para ver os serviços compatíveis com ele.")
        else:
            pet = st.selectbox(
                "Para qual pet?", meus_pets,
                format_func=lambda p: (
                    f"{p['nome']} · {p.get('especie', '')} · porte {p.get('porte', '')}"
                    + (" · com alergia/doença" if p.get("possui_alergia") else "")
                ),
                key="a2_pet",
            )
            compativeis = buscar(
                f"/tutores/{eu['_id']}/pets/{pet['pet_id']}/servicos-compativeis"
            )
            if not compativeis:
                st.warning(f"Nenhum serviço cadastrado aceita {pet['nome']} no momento.")
            else:
                st.success(
                    f"{len(compativeis)} serviço(s) compatível(is) com {pet['nome']}."
                )
                st.dataframe(
                    [
                        {
                            "Prestador": s.get("prestador_nome", ""),
                            "Tipo": s.get("tipo", ""),
                            "Duração / diárias": (
                                f"até {s.get('max_diarias')} diárias"
                                if s.get("tipo") == "Hospedagem"
                                else s.get("tempo_duracao", "")
                            ),
                            "Valor (R$)": s.get("valor", ""),
                            "Vezes contratado": s.get("vezes_contratado", 0),
                        }
                        for s in compativeis
                    ],
                    use_container_width=True, hide_index=True,
                )

                recomendados = buscar(
                    f"/tutores/{eu['_id']}/pets/{pet['pet_id']}/recomendacoes"
                )
                if recomendados:
                    st.markdown(f"#### 💡 Recomendados para {pet['nome']}")
                    st.caption(
                        f"Pets que usaram os mesmos serviços que {pet['nome']} "
                        "também contrataram:"
                    )
                    for r in recomendados:
                        preco = f"R$ {r['valor']:.2f}" + (
                            " a diária" if r["tipo"] == "Hospedagem" else ""
                        )
                        st.markdown(
                            f"- **{r['prestador_nome']} · "
                            f"{nome_do_servico(r['tipo'], r['descricao'])}** · {preco} · "
                            f"contratado também por {juntar_nomes(r['pets'])}"
                        )

                st.divider()
                st.markdown(f"### Solicitar um serviço para {pet['nome']}")
                servico = st.selectbox(
                    "Escolha o serviço", compativeis, format_func=rotulo_servico
                )
                outros_pets = []
                if len(meus_pets) > 1:
                    outros_pets = st.multiselect(
                        "Levar outros pets juntos? (opcional)",
                        [p for p in meus_pets if p["pet_id"] != pet["pet_id"]],
                        format_func=lambda p: p["nome"],
                    )
                coluna_data, coluna_hora = st.columns(2)
                with coluna_data:
                    dia = st.date_input(
                        "Data desejada", value=HOJE,
                        min_value=HOJE, max_value=MAX_AGENDA, format=FORMATO,
                    )
                with coluna_hora:
                    hora = st.time_input("Horário", value=time(8, 0))

                if servico.get("tipo") == "Hospedagem":
                    diarias = st.number_input(
                        "Quantas diárias?", min_value=1,
                        max_value=int(servico.get("max_diarias") or 10), value=1, step=1,
                    )
                    total = float(servico.get("valor", 0)) * diarias
                else:
                    diarias = None
                    total = float(servico.get("valor", 0))

                st.metric("Valor total", f"R$ {total:.2f}")

                if st.button("Solicitar serviço", type="primary"):
                    corpo = {
                        "tutor_id": eu["_id"],
                        "prestador_id": servico["prestador_id"],
                        "servico_id": servico["servico_id"],
                        "pets_envolvidos": [pet["pet_id"]] + [p["pet_id"] for p in outros_pets],
                        "data_inicio": datetime.combine(dia, hora).isoformat(),
                    }
                    if diarias:
                        corpo["qtde_diarias"] = int(diarias)
                    enviar("/eventos", corpo,
                           "Solicitação enviada! Aguarde o prestador aceitar.")

    with aba_agenda:
        meus_eventos = buscar(f"/eventos?tutor_id={eu['_id']}")
        if not meus_eventos:
            st.info("Você ainda não solicitou nenhum serviço.")
        else:
            st.dataframe(
                [
                    {
                        "Situação": e.get("status", ""),
                        "Tipo": e.get("tipo_evento", ""),
                        "Prestador": (e.get("snapshot") or {}).get("prestador_nome", ""),
                        "Pets": ", ".join((e.get("snapshot") or {}).get("pets_nomes", [])),
                        "Início": br(e.get("data_inicio"), com_hora=True),
                        "Fim": br(e.get("data_fim"), com_hora=True),
                        "Diárias": e.get("qtde_diarias") or "—",
                        "Total (R$)": e.get("valor_total", ""),
                    }
                    for e in meus_eventos
                ],
                use_container_width=True, hide_index=True,
            )


elif perfil == "Prestador":
    st.caption(f"Conectado como prestador: **{eu['nome']}**")
    meus_servicos = eu.get("servicos_oferecidos", [])
    aba_servicos, aba_pedidos, aba_agenda, aba_faturamento = st.tabs(
        ["🧾 Meus serviços", "📬 Solicitações", "📅 Minha agenda",
         "💰 Faturamento"]
    )

    with aba_servicos:
        if meus_servicos:
            st.table([
                {
                    "Tipo": s.get("tipo", ""),
                    "Duração / diárias": (
                        f"até {s.get('max_diarias')} diárias"
                        if s.get("tipo") == "Hospedagem" else s.get("tempo_duracao", "")
                    ),
                    "Valor (R$)": s.get("valor", ""),
                    "Espécies": ", ".join(s.get("especies_aceitas", [])),
                    "Portes": ", ".join(s.get("portes_aceitos", [])),
                    "Aceita alergia": "Sim" if s.get("aceita_animais_com_alergia_doenca") else "Não",
                }
                for s in meus_servicos
            ])
        else:
            st.info("Você ainda não cadastrou nenhum serviço.")

        with st.expander("➕ Cadastrar um serviço", expanded=not meus_servicos):
            tipo = st.selectbox("Tipo de serviço", ["Passeio", "Hospedagem"])
            if tipo == "Hospedagem":
                duracao = None
                max_diarias = st.number_input(
                    "Diárias disponíveis (de 1 a 10)",
                    min_value=1, max_value=10, value=5, step=1,
                )
                valor = st.number_input(
                    "Valor da DIÁRIA (R$)", min_value=0.0, value=60.0, step=5.0
                )
            else:
                max_diarias = None
                duracao = st.text_input("Tempo de duração", value="30 min")
                valor = st.number_input(
                    "Valor do passeio (R$)", min_value=0.0, value=25.0, step=5.0
                )
            especies = st.multiselect("Espécies aceitas", ESPECIES, default=["Cachorro"])
            portes = st.multiselect("Portes aceitos", PORTES, default=PORTES)
            aceita = st.checkbox("Aceito animais com alergia/doença")

            if st.button("Cadastrar serviço", type="primary"):
                corpo = {
                    "tipo": tipo,
                    "tempo_duracao": duracao,
                    "max_diarias": int(max_diarias) if max_diarias else None,
                    "especies_aceitas": especies,
                    "portes_aceitos": portes,
                    "valor": valor,
                    "aceita_animais_com_alergia_doenca": aceita,
                }
                if enviar(f"/prestadores/{eu['_id']}/servicos", corpo, "Serviço cadastrado!"):
                    st.rerun()

    with aba_pedidos:
        pedidos = buscar(f"/eventos?prestador_id={eu['_id']}&status=Solicitado")
        if not pedidos:
            st.info("Nenhuma solicitação pendente.")
        for pedido in pedidos:
            snap = pedido.get("snapshot") or {}
            with st.container(border=True):
                st.markdown(
                    f"**{pedido.get('tipo_evento')}** para "
                    f"**{', '.join(snap.get('pets_nomes', []))}** "
                    f"— tutor {snap.get('tutor_nome', '')}"
                )
                detalhe = f"🗓️ {br(pedido.get('data_inicio'), com_hora=True)}"
                if pedido.get("qtde_diarias"):
                    detalhe += f"  ·  {pedido['qtde_diarias']} diária(s)"
                detalhe += f"  ·  💰 R$ {pedido.get('valor_total', 0):.2f}"
                st.write(detalhe)

                botao_sim, botao_nao = st.columns(2)
                with botao_sim:
                    if st.button("✅ Aceitar", key=f"ok_{pedido['evento_id']}",
                                 type="primary", use_container_width=True):
                        if mudar_status(pedido["evento_id"], "Confirmado"):
                            st.rerun()
                with botao_nao:
                    if st.button("❌ Recusar", key=f"no_{pedido['evento_id']}",
                                 use_container_width=True):
                        if mudar_status(pedido["evento_id"], "Cancelado"):
                            st.rerun()

    with aba_agenda:
        agenda = [
            e for e in buscar(f"/eventos?prestador_id={eu['_id']}")
            if e.get("status") != "Solicitado"
        ]
        if not agenda:
            st.info("Nada agendado ainda.")
        else:
            st.dataframe(
                [
                    {
                        "Situação": e.get("status", ""),
                        "Tipo": e.get("tipo_evento", ""),
                        "Tutor": (e.get("snapshot") or {}).get("tutor_nome", ""),
                        "Pets": ", ".join((e.get("snapshot") or {}).get("pets_nomes", [])),
                        "Início": br(e.get("data_inicio"), com_hora=True),
                        "Fim": br(e.get("data_fim"), com_hora=True),
                        "Diárias": e.get("qtde_diarias") or "—",
                        "Total (R$)": e.get("valor_total", ""),
                    }
                    for e in agenda
                ],
                use_container_width=True, hide_index=True,
            )

    with aba_faturamento:
        st.caption("Considera apenas os serviços concluídos.")
        resumo = buscar(f"/prestadores/{eu['_id']}/faturamento")
        if not resumo:
            st.info("Você ainda não tem serviços concluídos.")
        else:
            total = sum(linha.get("faturamento", 0) for linha in resumo)
            quantidade = sum(linha.get("quantidade", 0) for linha in resumo)
            coluna_total, coluna_qtde, coluna_media = st.columns(3)
            coluna_total.metric("Total faturado", f"R$ {total:.2f}")
            coluna_qtde.metric("Serviços concluídos", quantidade)
            coluna_media.metric("Ticket médio", f"R$ {total / quantidade:.2f}")

            st.dataframe(
                [
                    {
                        "Mês": f"{linha['mes'][5:]}/{linha['mes'][:4]}",
                        "Tipo": linha.get("tipo", ""),
                        "Serviços": linha.get("quantidade", 0),
                        "Faturamento (R$)": linha.get("faturamento", 0),
                        "Ticket médio (R$)": linha.get("ticket_medio", 0),
                    }
                    for linha in resumo
                ],
                use_container_width=True, hide_index=True,
            )

            st.bar_chart(
                [
                    {
                        "Mês": linha["mes"],
                        "Faturamento (R$)": linha.get("faturamento", 0),
                        "Tipo": linha.get("tipo", ""),
                    }
                    for linha in resumo
                ],
                x="Mês", y="Faturamento (R$)", color="Tipo",
            )


else:
    st.caption(
        "Conectado como administrador: uso do sistema (Redis) e grafo de atendimentos (Neo4j)"
    )
    try:
        resposta = requests.get(f"{API_URL}/estatisticas", headers=cabecalho(), timeout=20)
    except requests.exceptions.ConnectionError:
        st.error("API offline. Rode 'python -m uvicorn main:app' em outro terminal.")
        st.stop()
    if resposta.status_code != 200:
        st.error(resposta.json().get("detail"))
        st.stop()
    painel = resposta.json()
    unicos, contadores = painel["usuarios_unicos"], painel["contadores"]

    aba_uso, aba_cache, aba_estruturas, aba_bloom, aba_grafo = st.tabs(
        ["📈 Uso do sistema", "⚡ Cache de login", "🧠 Estruturas no Redis",
         "🧪 Testar Bloom filter", "🕸️ Grafo no Neo4j"]
    )

    with aba_uso:
        st.markdown("#### Usuários únicos (HyperLogLog)")
        coluna_hoje, coluna_semana, coluna_mes, coluna_logins = st.columns(4)
        coluna_hoje.metric("Hoje", unicos["hoje"])
        coluna_semana.metric("Últimos 7 dias", unicos["ultimos_7_dias"])
        coluna_mes.metric("Últimos 30 dias", unicos["ultimos_30_dias"])
        coluna_logins.metric("Logins no total", contadores["logins"])
        st.bar_chart(
            [
                {
                    "Dia": date.fromisoformat(linha["dia"]).strftime("%d/%m"),
                    "Usuários únicos": linha["usuarios_unicos"],
                }
                for linha in unicos["por_dia"]
            ],
            x="Dia", y="Usuários únicos", sort=False,
        )

        st.markdown("#### Funcionalidades mais usadas (Count-min sketch)")
        if not painel["rotas"]:
            st.info("Nenhuma requisição registrada ainda.")
        else:
            st.bar_chart(
                [
                    {
                        "Funcionalidade": FUNCIONALIDADES.get(linha["rota"], linha["rota"]),
                        "Requisições": linha["requisicoes"],
                    }
                    for linha in painel["rotas"]
                ],
                x="Funcionalidade", y="Requisições", horizontal=True, sort="-Requisições",
            )

        st.markdown("#### Logins por usuário (Count-min sketch)")
        if not painel["logins_por_usuario"]:
            st.info("Ninguém entrou no sistema ainda.")
        else:
            st.dataframe(
                [
                    {"Usuário": f"@{linha['usuario']}", "Logins": linha["logins"]}
                    for linha in painel["logins_por_usuario"]
                ],
                use_container_width=True, hide_index=True,
            )
        st.caption(
            "Os números do HyperLogLog e do Count-min sketch são aproximados: "
            "é assim que essas estruturas gastam tão pouca memória."
        )

    with aba_cache:
        acertos, falhas = contadores["cache_acertos"], contadores["cache_falhas"]
        consultas_conta = acertos + falhas
        coluna_taxa, coluna_acertos, coluna_falhas, coluna_bloom = st.columns(4)
        coluna_taxa.metric(
            "Taxa de acerto", f"{acertos / consultas_conta:.0%}" if consultas_conta else "—"
        )
        coluna_acertos.metric("Vindas do cache", acertos)
        coluna_falhas.metric("Idas ao MongoDB", falhas)
        coluna_bloom.metric("Evitadas pelo Bloom filter", contadores["bf_evitou_banco"])
        st.markdown(
            "A cada clique, a tela pede de novo os dados da conta. O caminho é:\n"
            "1. **Bloom filter:** se ele responde *com certeza não existe*, "
            "a resposta sai na hora, sem consultar o MongoDB.\n"
            "2. **Cache:** se a conta está guardada no Redis, ela volta de lá.\n"
            "3. **MongoDB:** se não está, a conta é buscada no banco e guardada "
            "no cache por 10 minutos (ou até a conta mudar)."
        )

    with aba_estruturas:
        st.dataframe(
            [
                {
                    "Estrutura": linha["estrutura"],
                    "Para que serve": linha["uso"],
                    "Chave no Redis": linha["chave"],
                    "Memória": f"{linha['memoria_bytes'] / 1024:.1f} KB",
                    "Detalhes": linha["detalhe"],
                }
                for linha in painel["estruturas"]
            ],
            use_container_width=True, hide_index=True,
        )

    with aba_bloom:
        st.write("Digite um nome de usuário para ver o que o Bloom filter responde.")
        with st.form("form_bloom"):
            nome = st.text_input("Usuário", placeholder="Ex: ana.souza")
            consultar = st.form_submit_button("Consultar", type="primary")
        if consultar and nome.strip():
            resultado = buscar(f"/estatisticas/bloom/{quote(nome.strip().lower(), safe='')}")
            if not resultado:
                st.error("Não foi possível consultar o Bloom filter agora.")
            elif not resultado["pode_existir"]:
                st.success(
                    f"**'{resultado['usuario']}' com certeza não existe.** "
                    "O MongoDB nem precisou ser consultado."
                )
            elif resultado["existe_no_banco"]:
                st.info(
                    f"**'{resultado['usuario']}' talvez exista.** "
                    "Conferido no MongoDB: o usuário existe."
                )
            else:
                st.warning(
                    f"**'{resultado['usuario']}' talvez exista**, mas o MongoDB diz que não: "
                    "é um falso positivo, o erro de cerca de 1% que o Bloom filter admite."
                )

    with aba_grafo:
        painel_grafo = buscar("/estatisticas/grafo")
        if not painel_grafo:
            st.error("Não foi possível consultar o grafo no Neo4j agora.")
        else:
            st.markdown("#### Nós e relacionamentos")
            for contagem in (painel_grafo["nos"], painel_grafo["relacionamentos"]):
                for coluna, (nome, total) in zip(st.columns(4), contagem.items()):
                    coluna.metric(nome, total)
            st.graphviz_chart(desenho_do_grafo(painel_grafo["desenho"]))
            st.caption(
                "🟧 Tutor · 🟩 Pet · 🟨 Serviço · 🟦 Prestador. "
                "Cada CONTRATOU é um atendimento concluído (×2 = duas vezes)."
            )

            centralidade = painel_grafo["centralidade"]
            st.markdown("#### Centralidade de grau")
            st.caption(
                "Grau = quantos pets diferentes chegam a cada prestador ou serviço pelo "
                "relacionamento CONTRATOU. Grau alto: atende muitos pets diferentes. "
                "Muitos atendimentos com grau baixo: clientes que sempre voltam."
            )
            st.dataframe(
                [
                    {
                        "Prestador": linha["prestador"],
                        "Pets diferentes (grau)": linha["pets"],
                        "Tutores diferentes": linha["tutores"],
                        "Atendimentos concluídos": linha["atendimentos"],
                    }
                    for linha in centralidade["prestadores"]
                ],
                use_container_width=True, hide_index=True,
            )
            st.dataframe(
                [
                    {
                        "Serviço": f"{linha['prestador']} · "
                                   f"{nome_do_servico(linha['tipo'], linha['descricao'])}",
                        "Pets diferentes (grau)": linha["pets"],
                        "Atendimentos concluídos": linha["atendimentos"],
                    }
                    for linha in centralidade["servicos"]
                ],
                use_container_width=True, hide_index=True,
            )
