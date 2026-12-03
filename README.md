# 🐾 Pet Center

**App de passeadores e hospedagem pet com banco de dados NoSQL (MongoDB)**

Projeto da disciplina de Banco de Dados NoSQL · Gestão da Informação · UFU/FAGEN
Autores: Henrique Souza e Yuri Cainã

---

## 🚀 Visão Geral

O **Pet Center** conecta **tutores** de animais domésticos a **prestadores de serviço**: passeadores e hospedagens pet.

Hoje, quem precisa deixar o pet com alguém depende de indicações, mensagens soltas e pouca informação sobre o serviço. O sistema centraliza esse processo: o tutor cadastra seus pets, encontra prestadores com serviços compatíveis (espécie, porte, alergias) e contrata um passeio ou uma hospedagem, que fica registrado como um **evento**.

---

## ✨ Principais Funcionalidades

🐶 **Cadastro de pets com necessidades individuais**
Espécie, raça, porte, peso, data de nascimento (exata ou aproximada), alergias e quantidade de passeios por dia.

🧾 **Catálogo de serviços por prestador**
Cada prestador monta suas próprias ofertas, com duração, valor e restrições (espécies e portes aceitos, se aceita animal com alergia/doença).

📅 **Agendamento de passeios e hospedagens**
Cada contratação vira um evento com status (Solicitado → Confirmado → Em Andamento → Concluído / Cancelado).

📜 **Histórico rápido**
Cada evento guarda um *snapshot* com os nomes do tutor, do prestador e dos pets, para listar o histórico sem consultar as outras coleções.

---

## 👥 Como o sistema funciona (perfis)

O app não deixa qualquer pessoa cadastrar qualquer coisa: cada perfil só enxerga o que lhe cabe.

**Entrada no sistema:** a primeira tela oferece apenas **Entrar** ou **Criar conta**. Cada conta tem um nome de `usuario` único (ex.: `ana.souza`) e uma **senha** de pelo menos 6 caracteres. Ao criar a conta a pessoa escolhe se é tutor ou prestador, e depois de entrar só vê a área do seu perfil. Usuários de exemplo, todos com a senha `pet123`: `ana.souza`, `bruno.lima`, `carla.mendes` (tutores) e `joao.passeios`, `casa.petfeliz`, `patas.cia` (prestadores). O administrador entra com o usuário `admin` e a senha definida no `.env` (`ADMIN_SENHA`).

| Perfil | O que pode fazer |
|---|---|
| **Tutor** | Criar sua conta, cadastrar **seus** pets, escolher um pet e ver só os serviços compatíveis com ele, **solicitar** um desses serviços escolhendo a data (e, na hospedagem, quantas diárias) e acompanhar seus agendamentos. Na tela, as abas são *Meus pets*, *Para o meu pet* e *Meus agendamentos* |
| **Prestador** | Criar sua conta, montar seu **catálogo de serviços** e **aceitar ou recusar** as solicitações que recebe |
| **Administrador** | Acompanhar o **uso do sistema**: usuários únicos por dia, funcionalidades mais usadas, logins por usuário e desempenho do cache de login. Não é uma conta do banco: o usuário e a senha vêm da configuração (`ADMIN_USUARIO` e `ADMIN_SENHA`) e ninguém pode se cadastrar com esse nome |

**Fluxo de um agendamento:**

```
Tutor escolhe um serviço e a data  →  evento criado como "Solicitado"
                                        ↓
                    Prestador aceita  →  "Confirmado" (agendado)
                    Prestador recusa  →  "Cancelado"
```

Duas regras que a **API** garante, para o formulário não conseguir burlar:

1. **O tutor nunca define o valor.** O sistema calcula: passeio = valor do serviço; hospedagem = valor da diária × quantidade de diárias.
2. **O pet precisa ser compatível com o serviço.** A API confere espécie, porte e se o serviço aceita animal com alergia/doença antes de aceitar a solicitação.

---

## 🗂️ Modelo de Dados

**Banco:** `patinhas_carinho` · **Coleções:** `tutores`, `prestadores`

A modelagem segue o princípio do banco de documentos: o que é lido junto fica **embutido** no mesmo documento. Cada evento é **duplicado**: uma cópia fica no tutor e outra no prestador, ligadas pelo mesmo `evento_id`. Assim, cada perfil lê seus agendamentos e as agregações rodam sem juntar coleções (`$lookup`).

| Coleção | O que guarda | Decisão de modelagem |
|---|---|---|
| `tutores` | Dados do tutor + arrays **`pets`** e **`eventos`** embutidos | O pet pertence a um único tutor; o tutor sempre consulta os próprios agendamentos → **embutidos** |
| `prestadores` | Dados do prestador + arrays **`servicos_oferecidos`** e **`eventos`** embutidos | A oferta só existe dentro do prestador; o faturamento e a popularidade dos serviços saem dos eventos dele → **embutidos** |

Como o evento existe em dois lugares, a API grava as duas cópias ao criar um agendamento e atualiza as duas quando o status muda. Cada documento do MongoDB tem limite de 16 MB, o que comporta milhares de eventos por tutor ou prestador.

### 1. `tutores` (com pets e eventos embutidos)

**Tutor:** `usuario` (nome de login, único), `senha_hash`, `nome`, `endereco`, `telefone`, `data_nascimento`, `eventos` (ver item 3)
**Cada pet do array `pets`:** `pet_id`, `nome`, `especie`, `raca`, `peso_kg`, `porte`, `data_nascimento` (objeto com `data` e `tipo`: "Exata" ou "Aproximada"), `possui_alergia`, `detalhes_alergia`, `qtde_passeios_dia` (1, 2 ou 3), `observacoes`

```json
{
  "_id": "<ObjectId do tutor>",
  "usuario": "ana.souza",
  "nome": "Ana Souza",
  "endereco": "Rua Goiás, 100 - Santa Mônica, Uberlândia/MG",
  "telefone": "(34) 99999-0001",
  "data_nascimento": "1990-05-20",
  "pets": [
    {
      "pet_id": "<ObjectId do pet>",
      "nome": "Rex",
      "especie": "Cachorro",
      "raca": "Labrador",
      "peso_kg": 28.0,
      "porte": "Grande",
      "data_nascimento": { "data": "2019-03-10", "tipo": "Exata" },
      "possui_alergia": true,
      "detalhes_alergia": "Alergia a ração com frango.",
      "qtde_passeios_dia": 2,
      "observacoes": "Puxa bastante a guia no começo do passeio."
    }
  ]
}
```

### 2. `prestadores` (com catálogo de serviços e eventos embutidos)

**Prestador:** `usuario` (nome de login, único), `senha_hash`, `nome`, `endereco`, `telefone`, `data_nascimento`, `tipos_servicos_gerais` ("Passeio", "Hospedagem" ou "Ambos"), `eventos` (ver item 3)
**Cada serviço do array `servicos_oferecidos`:** `servico_id`, `tipo`, `especies_aceitas`, `portes_aceitos`, `valor`, `aceita_animais_com_alergia_doenca`, mais `tempo_duracao` (quando é **Passeio**) ou `max_diarias`, de 1 a 10 (quando é **Hospedagem**).

> No **passeio**, `valor` é o preço do passeio. Na **hospedagem**, `valor` é o preço da **diária** e `max_diarias` é quantas diárias o prestador tem disponíveis — o tutor escolhe quantas quer e o total é calculado pelo sistema.

```json
{
  "_id": "<ObjectId do prestador>",
  "usuario": "joao.passeios",
  "nome": "João Passeios",
  "endereco": "Rua das Acácias, 250 - Uberlândia/MG",
  "telefone": "(34) 98888-0001",
  "data_nascimento": "1995-02-14",
  "tipos_servicos_gerais": "Passeio",
  "servicos_oferecidos": [
    {
      "servico_id": "<ObjectId do serviço>",
      "tipo": "Passeio",
      "tempo_duracao": "30 min",
      "especies_aceitas": ["Cachorro"],
      "portes_aceitos": ["Pequeno", "Médio", "Grande"],
      "valor": 25.0,
      "aceita_animais_com_alergia_doenca": true
    },
    {
      "servico_id": "<ObjectId do serviço>",
      "tipo": "Hospedagem",
      "max_diarias": 10,
      "especies_aceitas": ["Cachorro", "Gato"],
      "portes_aceitos": ["Pequeno", "Médio"],
      "valor": 60.0,
      "aceita_animais_com_alergia_doenca": true
    }
  ]
}
```

### 3. `eventos` (array embutido no tutor e no prestador)

Cada item do array `eventos` é um agendamento. O mesmo evento aparece no tutor e no prestador, com o mesmo `evento_id`.

**Campos:** `evento_id`, `tipo_evento`, `status`, `data_inicio`, `data_fim`, `qtde_diarias` (só hospedagem), `valor_total`

> `status`, `valor_total`, `data_fim` e `qtde_diarias` são definidos pela **API**, nunca pelo tutor.
**Referências:** `tutor_id`, `prestador_id`, `servico_id`, `pets_envolvidos` (array de `pet_id`)
**Snapshot:** cópia dos nomes no momento do agendamento

```json
{
  "evento_id": "<ObjectId do evento>",
  "tipo_evento": "Passeio",
  "status": "Concluído",
  "data_inicio": "2026-10-02T08:00:00Z",
  "data_fim": "2026-10-02T08:30:00Z",
  "valor_total": 25.0,
  "tutor_id": "<ObjectId do tutor>",
  "prestador_id": "<ObjectId do prestador>",
  "servico_id": "<ObjectId do serviço>",
  "pets_envolvidos": ["<ObjectId do pet>"],
  "snapshot": {
    "tutor_nome": "Ana Souza",
    "prestador_nome": "João Passeios",
    "pets_nomes": ["Rex"]
  }
}
```

**Por que o snapshot?** Para listar o histórico (“quais passeios o Rex já fez?”) sem precisar buscar o nome do prestador ou do tutor no outro documento. Em troca, se um nome mudar depois, o snapshot guarda o nome antigo — o que é justamente o desejado num registro histórico.

---

## 🛠️ Arquitetura e Tecnologias

```
Streamlit (formulário)  →  FastAPI (API)  →  MongoDB Atlas (banco principal)
        app.py                main.py      ↘  Redis Cloud (cache e estatísticas)
                                              cache.py · estatisticas.py
```

- **MongoDB Atlas** — banco NoSQL orientado a documentos, hospedado na nuvem.
- **Redis Cloud** — banco NoSQL chave-valor em memória: guarda as sessões de login, o cache das contas e as estatísticas de uso.
- **Python + PyMongo** — linguagem e biblioteca que conectam a aplicação ao banco.
- **FastAPI + Pydantic** — a API que recebe os cadastros e valida os dados antes de gravar.
- **Streamlit** — a tela de formulário para cadastrar sem precisar escrever código.

### Rotas da API

| Método | Rota | O que faz |
|---|---|---|
| POST | `/login` | Entrar com usuário e senha: devolve a conta, o perfil (Tutor, Prestador ou Administrador) e o código da sessão (token); registra o login nas estatísticas |
| GET | `/conta` | Recarrega a conta de quem está logado (envia o token), pelo cache do Redis; não conta como login |
| POST | `/logout` | Sair: encerra a sessão |
| POST | `/tutores` | Cadastra um tutor (recusa `usuario` repetido) |
| POST | `/tutores/{tutor_id}/pets` | Adiciona um pet **dentro** do tutor |
| POST | `/prestadores` | Cadastra um prestador |
| POST | `/prestadores/{prestador_id}/servicos` | Adiciona um serviço **dentro** do prestador |
| GET | `/servicos` | Vitrine: todos os serviços de todos os prestadores |
| POST | `/eventos` | Tutor solicita um serviço (a API calcula o valor e monta o snapshot) |
| PATCH | `/eventos/{evento_id}/status` | Prestador aceita (Confirmado) ou recusa (Cancelado) |
| GET | `/tutores` · `/prestadores` · `/eventos` | Lista o que está cadastrado (eventos aceita filtros `tutor_id`, `prestador_id` e `status`) |
| GET | `/tutores/{tutor_id}/pets/{pet_id}/servicos-compativeis` | **[A2]** Só os serviços que aceitam o pet, dos mais contratados para os menos |
| GET | `/prestadores/{prestador_id}/faturamento` | **[A2]** Faturamento do prestador por mês e por tipo de serviço |
| GET | `/estatisticas` | **[A3]** Painel de uso do sistema, lido das estruturas probabilísticas do Redis (só o administrador) |
| GET | `/estatisticas/bloom/{usuario}` | **[A3]** Mostra o que o Bloom filter responde para um nome de usuário (só o administrador) |

---

## 📦 Entregas

| Atividade | Descrição | Onde está |
|---|---|---|
| A0 | Descrição do sistema | Este README |
| A1 | Criação do banco, das coleções e de documentos de exemplo no MongoDB Atlas, mais a API e o formulário de cadastro | Pasta [`A1`](A1) |
| A2 | Duas funcionalidades novas com **pipelines de agregação** bem diferentes: serviços compatíveis com o pet e painel de faturamento | Pasta [`A2`](A2) · [detalhes](#-a2--pipelines-de-agregação) |
| A3 | **Redis**: cache de login e estatísticas de uso com estruturas probabilísticas (Bloom filter, HyperLogLog e Count-min sketch) | Pasta [`A3`](A3) · [detalhes](#-a3--redis-cache-de-login-e-estatísticas-de-uso) |

### Como executar a A1

1. Instale as dependências:
   ```bash
   pip install -r A1/requirements.txt
   ```
2. Copie `A1/.env.exemplo` para `A1/.env` e preencha `MONGO_URI` com a connection string do cluster no MongoDB Atlas.
3. Entre na pasta da entrega:
   ```bash
   cd A1
   ```
4. **Crie o banco, as coleções e os documentos de exemplo:**
   ```bash
   python criar_banco.py
   ```
   Cria `tutores`, `prestadores` e `eventos` com dados fictícios. A cada execução, as coleções são apagadas e recriadas.
5. **Suba a API** (deixe este terminal aberto):
   ```bash
   uvicorn main:app --reload
   ```
   Teste pelo navegador em `http://localhost:8000/docs`.
6. **Abra o formulário** (em outro terminal, com a API no ar):
   ```bash
   streamlit run app.py
   ```

> Para o professor avaliar: basta ler o código e o modelo de dados acima. Para rodar, use uma conta própria do MongoDB Atlas (preenchendo o `.env` conforme o `.env.exemplo`) e siga os passos acima.

| Arquivo | Conteúdo |
|---|---|
| `A1/database.py` | Conexão com o MongoDB Atlas (lê a `MONGO_URI` do `.env`) |
| `A1/modelos.py` | Modelos Pydantic das 3 coleções |
| `A1/criar_banco.py` | Criação das coleções e inserção dos documentos de exemplo |
| `A1/main.py` | API FastAPI com as rotas e a montagem do snapshot |
| `A1/app.py` | Formulário web (Streamlit) de cadastro |
| `A1/requirements.txt` | Bibliotecas Python necessárias |
| `A1/.env.exemplo` | Modelo do arquivo de configuração da conexão |

---

## 🧮 A2 — Pipelines de agregação

**Enunciado:** implementar 2 funcionalidades úteis para o sistema, com pipelines bem diferentes.

Um **pipeline de agregação** é uma "linha de montagem" dentro do MongoDB: os documentos de uma coleção passam por etapas em sequência (filtrar, abrir arrays, calcular, agrupar, ordenar) e a saída de uma etapa é a entrada da próxima. O trabalho é feito pelo banco, não pelo Python.

Os dois pipelines estão no arquivo [`A2/consultas.py`](A2/consultas.py).

| | Funcionalidade 1 | Funcionalidade 2 |
|---|---|---|
| **O que é** | Serviços compatíveis com o meu pet | Painel de faturamento |
| **Para quem** | Tutor | Prestador |
| **Coleção de partida** | `prestadores` | `prestadores` |
| **Ideia central** | Abrir o catálogo, filtrar e **contar** os eventos de cada serviço | Abrir os eventos e **agrupar** totais por período |
| **Etapas** | `$unwind` → `$match` → `$addFields` (`$filter` + `$size`) → `$sort` → `$project` | `$match` → `$unwind` → `$match` → `$group` → `$sort` → `$project` |

### Funcionalidade 1 — Serviços compatíveis com o meu pet

**Problema que resolve:** na A1 o tutor via a vitrine inteira e só descobria que o pet não era aceito quando a API recusava o pedido. Agora ele escolhe o pet e vê **apenas** os serviços que o aceitam, começando pelos mais contratados.

| Etapa | O que faz |
|---|---|
| `$unwind` | "Abre" o array `servicos_oferecidos`: um prestador com 3 serviços vira 3 documentos, um por serviço |
| `$match` | Mantém só os serviços que aceitam a espécie e o porte do pet e, se o pet tem alergia/doença, só os que aceitam essa condição |
| `$addFields` | Cria o campo `vezes_contratado`: o `$filter` separa, nos eventos do próprio prestador, os **concluídos** daquele serviço, e o `$size` conta quantos são |
| `$sort` | Mais contratados primeiro; no empate, o mais barato |
| `$project` | Monta a resposta no mesmo formato da vitrine `/servicos` |

### Funcionalidade 2 — Painel de faturamento

**Problema que resolve:** o prestador só enxergava a lista de eventos, sem nenhum resumo. Agora vê quanto faturou em cada mês, separado por tipo de serviço, com quantidade e ticket médio (valor médio por serviço).

| Etapa | O que faz |
|---|---|
| `$match` | Seleciona o documento do prestador |
| `$unwind` | "Abre" o array `eventos`: cada evento vira um documento |
| `$match` | Mantém só os eventos com status **Concluído** (pendente, confirmado e cancelado não são receita) |
| `$group` | Agrupa por mês (`$dateToString` transforma a data em `"2026-10"`) e por tipo; calcula `$sum` (faturamento e quantidade) e `$avg` (ticket médio) |
| `$sort` | Ordem cronológica e, dentro do mês, por tipo |
| `$project` | Organiza os campos da resposta e arredonda o ticket médio |

### O que é novo na A2

A pasta `A2` é uma cópia da `A1` com as novidades listadas abaixo.

| Arquivo | O que mudou |
|---|---|
| `A2/consultas.py` | **Arquivo novo.** Os dois pipelines de agregação, comentados etapa por etapa |
| `A2/main.py` | As duas rotas novas, no fim do arquivo |
| `A2/app.py` | Abas novas **"Para o meu pet"** (tutor) e **"Faturamento"** (prestador) |
| `A2/criar_banco.py` | Dados extras: mais 1 prestador, 1 tutor e 17 eventos em vários meses, para as agregações terem o que mostrar |
| `A2/database.py`, `A2/modelos.py`, `A2/requirements.txt`, `A2/.env.exemplo` | Iguais aos da A1 |

### Como executar a A2

Os passos são os mesmos da A1, trocando a pasta:

1. Copie `A2/.env.exemplo` para `A2/.env` e preencha `MONGO_URI` (pode ser a mesma da A1).
2. Entre na pasta:
   ```bash
   cd A2
   ```
3. Recrie o banco com os dados extras:
   ```bash
   python criar_banco.py
   ```
4. Suba a API (deixe este terminal aberto):
   ```bash
   python -m uvicorn main:app --reload
   ```
5. Em outro terminal, abra a tela:
   ```bash
   python -m streamlit run app.py
   ```

**Onde ver na tela:** entre com um usuário de tutor (ex.: `ana.souza`) → aba *Para o meu pet*; entre com um usuário de prestador (ex.: `patas.cia`) → aba *Faturamento*. As rotas também podem ser testadas em `http://localhost:8000/docs`.

---

## 🧠 A3 — Redis: cache de login e estatísticas de uso

**Enunciado:** usar Redis para implementar um sistema de cache de login de usuário e estatísticas de uso do sistema com estruturas de dados probabilísticas (por exemplo, Bloom filter, HyperLogLog e Count-min sketch).

O **Redis** é um banco NoSQL do tipo **chave-valor** que guarda tudo na memória, por isso responde muito rápido. No Pet Center ele trabalha **ao lado** do MongoDB, que continua sendo o banco principal: o Redis guarda quem está logado (as sessões), o que precisa ser lido muitas vezes (o cache das contas) e o que só precisa ser contado (as estatísticas de uso).

### Cache de login

O login tem duas partes: **entrar** (uma vez, com usuário e senha) e **continuar logado** (a cada clique, porque a tela do Streamlit pede os dados da conta de novo sempre que é atualizada).

```
Entrar ("ana.souza" + senha)
 1. Bloom filter: "ana.souza" pode existir?  → "com certeza não" → recusa sem ir ao MongoDB
 2. Confere a senha no MongoDB (o banco guarda só o hash da senha, nunca a senha)
 3. Cria a sessão no Redis: petcenter:sessao:<token> = "ana.souza", válida por 4 horas
 4. Devolve o token para a tela

A cada clique (a tela envia o token)
 1. A sessão existe no Redis?  → não → "sua sessão expirou, entre de novo"
 2. A conta está no cache (petcenter:login:ana.souza)?  → sim → devolve do cache
 3. Não está → busca no MongoDB → guarda no cache por 10 minutos → devolve
```

- **Senha:** o MongoDB guarda só o `senha_hash`, um resumo embaralhado da senha (PBKDF2 com SHA-256 e um "sal" aleatório por conta), do qual não dá para voltar à senha original. O hash nunca sai da API nem vai para o cache.
- **Sessão:** cada uso renova a validade de 4 horas (`GETEX`); o botão Sair apaga a chave da sessão. Sem o Redis, ninguém consegue entrar.

- O cache guarda a conta **sem os eventos** (os agendamentos são lidos por outra rota). Assim, aceitar ou recusar uma solicitação não deixa o cache desatualizado.
- Quando a conta muda (novo pet ou novo serviço), a API **apaga** a chave do cache, e a próxima leitura busca a versão nova no MongoDB.
- Se o Redis cair, quem já tem a conta aberta perde a sessão, porque as sessões ficam no Redis; o cache e as estatísticas simplesmente deixam de ser usados.

### Estruturas probabilísticas

Uma estrutura **probabilística** responde com uma pequena margem de erro conhecida e, em troca, gasta pouquíssima memória, não importa quantos itens receba.

| Estrutura | Pergunta que responde | Uso no Pet Center | Margem de erro |
|---|---|---|---|
| **Bloom filter** (`petcenter:usuarios`) | "Esse item pode existir?" A resposta é *com certeza não* ou *talvez sim* | Guarda os nomes de usuário já cadastrados. No login de um usuário inexistente e na criação de conta com nome livre, a API responde sem consultar o MongoDB | 1% de *talvez sim* falso; nesse caso a API confere no MongoDB |
| **HyperLogLog** (`petcenter:unicos:AAAA-MM-DD`) | "Quantos itens **diferentes** apareceram?" | Usuários únicos por dia. Juntando as chaves de vários dias (`PFCOUNT` com várias chaves), sai o total de usuários diferentes da semana e do mês | 0,81%, com no máximo 12 KB por dia |
| **Count-min sketch** (`petcenter:cms:rotas` e `petcenter:cms:logins`) | "Quantas **vezes** cada item apareceu?" | Requisições por funcionalidade (cada rota da API) e logins por usuário | Pode contar a mais, nunca a menos (0,1% do total) |

Além delas, contadores simples (`INCR`) registram os logins, os acertos e as falhas do cache e as consultas ao MongoDB evitadas pelo Bloom filter.

**Onde ver na tela:** entre com o usuário `admin` e a senha do `.env`. O painel tem as abas *Uso do sistema* (usuários únicos, funcionalidades mais usadas e logins por usuário), *Cache de login* (taxa de acerto), *Estruturas no Redis* (memória ocupada por cada estrutura) e *Testar Bloom filter*. Na barra lateral de qualquer conta aparece de onde ela foi carregada (cache ou MongoDB).

| Arquivo | Conteúdo |
|---|---|
| `A3/database.py` | Conexão com o MongoDB Atlas e com o Redis Cloud |
| `A3/senhas.py` | Geração e conferência do hash das senhas |
| `A3/cache.py` | Sessões de login, cache das contas e Bloom filter de usuários |
| `A3/estatisticas.py` | HyperLogLog, Count-min sketch, contadores e montagem do painel |
| `A3/main.py` | Rotas de login com senha e sessão, contagem de cada requisição e rotas do painel |
| `A3/app.py` | Tela, com a área do administrador |
| `A3/criar_banco.py` | Recria as coleções no MongoDB (usuários de exemplo com a senha `pet123`) e prepara o Redis (Bloom filter com os usuários de exemplo, sessões e estatísticas zeradas) |

### Como executar a A3

1. Crie um banco gratuito no [Redis Cloud](https://redis.io/try-free/) e copie o endereço público e a senha do usuário `default`.
2. Copie `A3/.env.exemplo` para `A3/.env` e preencha `MONGO_URI`, `REDIS_URL`, `ADMIN_SENHA` (a senha do administrador) e, se quiser outro nome para ele, `ADMIN_USUARIO`.
3. Instale as dependências e entre na pasta:
   ```bash
   pip install -r A3/requirements.txt
   ```
   ```bash
   cd A3
   ```
4. Recrie o banco e prepare o Redis:
   ```bash
   python criar_banco.py
   ```
5. Suba a API (deixe este terminal aberto):
   ```bash
   python -m uvicorn main:app --reload
   ```
6. Em outro terminal, abra a tela:
   ```bash
   python -m streamlit run app.py
   ```
