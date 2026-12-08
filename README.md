# 🐾 Pet Center

**App de passeadores e hospedagem pet com bancos de dados NoSQL (MongoDB, Redis e Neo4j)**

Projeto da disciplina de Banco de Dados NoSQL · Gestão da Informação · UFU/FAGEN
Autores: Henrique Souza e Yuri Cainã

--------------------------------------------------------------------------------------------------------------------------------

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

💡 **Recomendações para o pet**
O sistema sugere serviços que outros pets contrataram depois de usar os mesmos serviços que o seu, sempre respeitando o que é compatível com ele.

---

## 👥 Como o sistema funciona (perfis)

O app não deixa qualquer pessoa cadastrar qualquer coisa: cada perfil só enxerga o que lhe cabe.

**Entrada no sistema:** a primeira tela oferece apenas **Entrar** ou **Criar conta**. Cada conta tem um nome de `usuario` único (ex.: `ana.souza`) e uma **senha** de pelo menos 6 caracteres. Ao criar a conta a pessoa escolhe se é tutor ou prestador, e depois de entrar só vê a área do seu perfil. Usuários de exemplo, todos com a senha `pet123`: `ana.souza`, `bruno.lima`, `carla.mendes` (tutores) e `joao.passeios`, `casa.petfeliz`, `patas.cia` (prestadores). O administrador entra com o usuário `admin` e a senha definida no `.env` (`ADMIN_SENHA`).

| Perfil | O que pode fazer |
|---|---|
| **Tutor** | Criar sua conta, cadastrar **seus** pets, escolher um pet e ver só os serviços compatíveis com ele (com as **recomendações** para aquele pet), **solicitar** um desses serviços escolhendo a data (e, na hospedagem, quantas diárias) e acompanhar seus agendamentos. Na tela, as abas são *Meus pets*, *Para o meu pet* e *Meus agendamentos* |
| **Prestador** | Criar sua conta, montar seu **catálogo de serviços** e **aceitar ou recusar** as solicitações que recebe |
| **Administrador** | Acompanhar o **uso do sistema** (usuários únicos por dia, funcionalidades mais usadas, logins por usuário e desempenho do cache de login) e o **grafo de atendimentos**, com os prestadores e serviços mais centrais. Não é uma conta do banco: o usuário e a senha vêm da configuração (`ADMIN_USUARIO` e `ADMIN_SENHA`) e ninguém pode se cadastrar com esse nome |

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
                                           │    cache.py · estatisticas.py
                                           ↘  Neo4j AuraDB (grafo de atendimentos)
                                                grafo.py
```

- **MongoDB Atlas** — banco NoSQL orientado a documentos, hospedado na nuvem.
- **Redis Cloud** — banco NoSQL chave-valor em memória: guarda as sessões de login, o cache das contas e as estatísticas de uso.
- **Neo4j AuraDB** — banco NoSQL de grafos, hospedado na nuvem: guarda quem tem qual pet, quem oferece qual serviço e quais serviços cada pet contratou, para as recomendações e a análise de centralidade.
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
| GET | `/servicos` | Todos os serviços de todos os prestadores |
| POST | `/eventos` | Tutor solicita um serviço (a API calcula o valor e monta o snapshot) |
| PATCH | `/eventos/{evento_id}/status` | Prestador aceita (Confirmado) ou recusa (Cancelado) |
| GET | `/tutores` · `/prestadores` · `/eventos` | Lista o que está cadastrado (eventos aceita filtros `tutor_id`, `prestador_id` e `status`) |
| GET | `/tutores/{tutor_id}/pets/{pet_id}/servicos-compativeis` | Só os serviços que aceitam o pet, dos mais contratados para os menos |
| GET | `/tutores/{tutor_id}/pets/{pet_id}/recomendacoes` | Até 3 serviços recomendados para o pet, calculados no grafo do Neo4j |
| GET | `/prestadores/{prestador_id}/faturamento` | Faturamento do prestador por mês e por tipo de serviço |
| GET | `/estatisticas` | Painel de uso do sistema, lido das estruturas probabilísticas do Redis (só o administrador) |
| GET | `/estatisticas/bloom/{usuario}` | Mostra o que o Bloom filter responde para um nome de usuário (só o administrador) |
| GET | `/estatisticas/grafo` | Contagens, desenho e centralidade do grafo no Neo4j (só o administrador) |

### Consultas com pipeline de agregação

Um **pipeline de agregação** é uma "linha de montagem" dentro do MongoDB: os documentos passam por etapas em sequência (filtrar, abrir arrays, calcular, agrupar, ordenar) e a saída de uma etapa é a entrada da próxima. O trabalho é feito pelo banco, não pelo Python. Nenhuma consulta usa `$lookup`: tudo sai da coleção `prestadores`, onde catálogo e eventos já estão embutidos.

**Serviços compatíveis com o pet** (tutor, aba *Para o meu pet*): o tutor escolhe o pet e vê só os serviços que o aceitam, dos mais contratados para os menos.

| Etapa | O que faz |
|---|---|
| `$unwind` | "Abre" o array `servicos_oferecidos`: um prestador com 3 serviços vira 3 documentos, um por serviço |
| `$match` | Mantém só os serviços que aceitam a espécie e o porte do pet e, se o pet tem alergia/doença, só os que aceitam essa condição |
| `$addFields` | Cria o campo `vezes_contratado`: o `$filter` separa, nos eventos do próprio prestador, os **concluídos** daquele serviço, e o `$size` conta quantos são |
| `$sort` | Mais contratados primeiro; no empate, o mais barato |
| `$project` | Monta a resposta com os dados do serviço e do prestador |

**Faturamento** (prestador, aba *Faturamento*): quanto o prestador faturou em cada mês, por tipo de serviço, com quantidade e ticket médio (valor médio por serviço).

| Etapa | O que faz |
|---|---|
| `$match` | Seleciona o documento do prestador |
| `$unwind` | "Abre" o array `eventos`: cada evento vira um documento |
| `$match` | Mantém só os eventos com status **Concluído** (pendente, confirmado e cancelado não são receita) |
| `$group` | Agrupa por mês (`$dateToString` transforma a data em `"2026-10"`) e por tipo; calcula `$sum` (faturamento e quantidade) e `$avg` (ticket médio) |
| `$sort` | Ordem cronológica e, dentro do mês, por tipo |
| `$project` | Organiza os campos da resposta e arredonda o ticket médio |

### Redis: login, cache e estatísticas de uso

O **Redis** é um banco NoSQL do tipo **chave-valor** que guarda tudo na memória, por isso responde muito rápido. Ele trabalha **ao lado** do MongoDB, que continua sendo o banco principal: o Redis guarda quem está logado (as sessões), o que precisa ser lido muitas vezes (o cache das contas) e o que só precisa ser contado (as estatísticas de uso).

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
- **Sessão:** cada uso renova a validade de 4 horas (`GETEX`); o botão Sair apaga a chave da sessão.
- **Cache:** guarda a conta **sem os eventos** (os agendamentos são lidos por outra rota), então aceitar ou recusar uma solicitação não deixa o cache desatualizado. Quando a conta muda (novo pet ou novo serviço), a API apaga a chave e a próxima leitura busca a versão nova no MongoDB.
- **Se o Redis cair:** ninguém consegue entrar, porque as sessões ficam nele; o cache e as estatísticas deixam de ser usados.

Uma estrutura **probabilística** responde com uma pequena margem de erro conhecida e, em troca, gasta pouquíssima memória, não importa quantos itens receba.

| Estrutura | Pergunta que responde | Uso no Pet Center | Margem de erro |
|---|---|---|---|
| **Bloom filter** (`petcenter:usuarios`) | "Esse item pode existir?" A resposta é *com certeza não* ou *talvez sim* | Guarda os nomes de usuário já cadastrados. No login de um usuário inexistente e na criação de conta com nome livre, a API responde sem consultar o MongoDB | 1% de *talvez sim* falso; nesse caso a API confere no MongoDB |
| **HyperLogLog** (`petcenter:unicos:AAAA-MM-DD`) | "Quantos itens **diferentes** apareceram?" | Usuários únicos por dia. Juntando as chaves de vários dias (`PFCOUNT` com várias chaves), sai o total de usuários diferentes da semana e do mês | 0,81%, com no máximo 12 KB por dia |
| **Count-min sketch** (`petcenter:cms:rotas` e `petcenter:cms:logins`) | "Quantas **vezes** cada item apareceu?" | Requisições por funcionalidade (cada rota da API) e logins por usuário | Pode contar a mais, nunca a menos (0,1% do total) |

Além delas, contadores simples (`INCR`) registram os logins, os acertos e as falhas do cache e as consultas ao MongoDB evitadas pelo Bloom filter. Tudo isso aparece no painel do administrador.

### Neo4j: grafo de atendimentos

O **Neo4j** é um banco NoSQL de **grafos**: em vez de documentos ou chaves, ele guarda **nós** (as "coisas") ligados por **relacionamentos** (as "setas" entre elas), e os dois podem ter propriedades. Ele é bom para perguntas sobre conexões, como "quem se parece com quem" ou "quem atende mais gente diferente". No MongoDB, essas perguntas exigiriam juntar coleções com `$lookup`. As consultas são escritas em **Cypher**, a linguagem do Neo4j, que descreve o caminho procurado com desenhos como `(pet)-[:CONTRATOU]->(servico)`.

| Nó | Propriedades |
|---|---|
| `Tutor` | `id`, `usuario`, `nome` |
| `Pet` | `id`, `nome`, `especie`, `porte`, `possui_alergia` |
| `Prestador` | `id`, `usuario`, `nome` |
| `Servico` | `id`, `tipo`, `descricao`, `valor`, `especies_aceitas`, `portes_aceitos`, `aceita_alergia` |

| Relacionamento | Significado |
|---|---|
| `(Tutor)-[:TEM]->(Pet)` | o tutor é dono do pet |
| `(Prestador)-[:OFERECE]->(Servico)` | o serviço faz parte do catálogo do prestador |
| `(Pet)-[:CONTRATOU {evento_id, data, valor_total}]->(Servico)` | um relacionamento para cada atendimento **concluído** daquele pet |

```
(Ana Souza) -TEM-> (Mia) -CONTRATOU-> (Hospedagem até 10 diárias) <-OFERECE- (Casa do Pet Feliz)
                                                ↑
(Carla Mendes) -TEM-> (Luna) -CONTRATOU---------┘
                         └-CONTRATOU-> (Hospedagem até 5 diárias) <-OFERECE- (Patas & Cia)
```

- O `id` de cada nó é o mesmo `_id`, `pet_id` ou `servico_id` do MongoDB, e uma restrição de unicidade impede nós repetidos.
- O **MongoDB continua sendo o banco principal**. O grafo é montado a partir dele quando o banco é criado e cada vez que a API sobe, e a API o atualiza a cada novo tutor, pet, prestador ou serviço e a cada mudança de status: um atendimento que vira "Concluído" ganha seu `CONTRATOU`, e um que deixa de ser perde.
- **Se o Neo4j cair:** o resto do sistema funciona normalmente; só as recomendações e a aba do grafo ficam indisponíveis, e o grafo se acerta na próxima vez que a API subir.

**Recomendação para o pet** (tutor, aba *Para o meu pet*). É uma **filtragem colaborativa**, a mesma ideia do "quem comprou isto também comprou" das lojas:

```
(Mia)-[:CONTRATOU]->(serviço em comum)<-[:CONTRATOU]-(outro pet)-[:CONTRATOU]->(sugestão)<-[:OFERECE]-(prestador)
```

| Passo | O que faz |
|---|---|
| 1. Caminho | Parte do pet, vai até cada serviço que ele contratou, volta para os outros pets que contrataram o mesmo serviço e segue para os outros serviços desses pets |
| 2. Filtro | Descarta o que o pet já contratou e o que não é compatível com ele (espécie, porte e alergia/doença), conferido no próprio Cypher |
| 3. Contagem | Agrupa por serviço e conta quantos pets diferentes levam até ele |
| 4. Ordem | Mais pets em comum primeiro; no empate, o mais barato. Mostra até 3 |

Com os dados de exemplo, a Mia recebe a **hospedagem da Patas & Cia**, porque a Luna também usou a Casa do Pet Feliz e depois contratou essa hospedagem. O Rex não recebe nenhuma: ele já usou os dois serviços compatíveis com ele.

**Centralidade de grau** (administrador, aba *Grafo no Neo4j*). O **grau** de um nó é quantas ligações ele tem. Aqui, ele conta quantos **pets diferentes** chegam a cada prestador e a cada serviço pelo `CONTRATOU`, ao lado do total de atendimentos:

| Prestador | Pets diferentes (grau) | Tutores diferentes | Atendimentos concluídos |
|---|---|---|---|
| Casa do Pet Feliz | 4 | 3 | 4 |
| Patas & Cia | 4 | 3 | 4 |
| João Passeios | 3 | 3 | 6 |

O João Passeios é quem mais atende, mas sempre os mesmos pets (clientes que voltam). A Casa do Pet Feliz e a Patas & Cia alcançam mais pets diferentes, por isso são os nós mais centrais do grafo.

---

## 📸 Telas do sistema

Telas da versão atual, com os dados de exemplo.

### Entrada no sistema

**Tela inicial:** só as opções de entrar ou criar conta.

![Tela inicial](prints/01-inicio.png)

**Entrar:** usuário e senha.

![Entrar](prints/02-entrar.png)

**Criar conta:** a pessoa escolhe se é tutor ou prestador e define usuário e senha.

![Criar conta](prints/03-criar-conta.png)

### Tutor

**Meus pets:** os pets do tutor e o formulário para cadastrar outro.

![Meus pets](prints/04-tutor-meus-pets.png)

**Para o meu pet:** o tutor escolhe o pet, vê só os serviços compatíveis com ele (dos mais contratados para os menos) e solicita um deles escolhendo a data.

![Para o meu pet](prints/05-tutor-para-o-meu-pet.png)

**Recomendados para o pet:** na mesma aba, os serviços que outros pets contrataram depois de usar os mesmos serviços que o Thor.

![Recomendados para o pet](prints/15-tutor-recomendados.png)

**Meus agendamentos:** todos os serviços solicitados e a situação de cada um.

![Meus agendamentos](prints/06-tutor-meus-agendamentos.png)

### Prestador

**Meus serviços:** o catálogo do prestador e o formulário para cadastrar outro serviço.

![Meus serviços](prints/07-prestador-meus-servicos.png)

**Solicitações:** os pedidos pendentes, para aceitar ou recusar.

![Solicitações](prints/08-prestador-solicitacoes.png)

**Minha agenda:** os serviços confirmados, em andamento, concluídos e cancelados.

![Minha agenda](prints/09-prestador-minha-agenda.png)

**Faturamento:** quanto o prestador faturou por mês e por tipo de serviço.

![Faturamento](prints/10-prestador-faturamento.png)

### Administrador

**Uso do sistema:** usuários únicos por dia (HyperLogLog), funcionalidades mais usadas e logins por usuário (Count-min sketch).

![Uso do sistema](prints/11-admin-uso-do-sistema.png)

**Cache de login:** taxa de acerto do cache e consultas ao MongoDB evitadas pelo Bloom filter.

![Cache de login](prints/12-admin-cache-de-login.png)

**Estruturas no Redis:** memória ocupada e margem de erro de cada estrutura.

![Estruturas no Redis](prints/13-admin-estruturas-no-redis.png)

**Testar Bloom filter:** mostra o que o Bloom filter responde para um nome de usuário.

![Testar Bloom filter](prints/14-admin-testar-bloom-filter.png)

**Grafo no Neo4j:** quantidade de nós e relacionamentos, o desenho do grafo e a centralidade de grau dos prestadores e dos serviços.

![Grafo no Neo4j](prints/16-admin-grafo-no-neo4j.png)

---

## ▶️ Como executar cada atividade

Cada atividade tem sua pasta, e todas usam o **mesmo banco** no MongoDB Atlas. Rode sempre o `criar_banco.py` da atividade que for testar.

### A1

1. Instale as dependências:
   ```bash
   pip install -r A1/requirements.txt
   ```
2. Copie `A1/.env.exemplo` para `A1/.env` e preencha `MONGO_URI` com a connection string do cluster no MongoDB Atlas.
3. Entre na pasta:
   ```bash
   cd A1
   ```
4. Crie o banco, as coleções e os documentos de exemplo (as coleções são apagadas e recriadas):
   ```bash
   python criar_banco.py
   ```
5. Suba a API (deixe este terminal aberto; as rotas ficam em `http://localhost:8000/docs`):
   ```bash
   python -m uvicorn main:app --reload
   ```
6. Em outro terminal, dentro da pasta `A1`, abra a tela:
   ```bash
   python -m streamlit run app.py
   ```

### A2

1. Instale as dependências:
   ```bash
   pip install -r A2/requirements.txt
   ```
2. Copie `A2/.env.exemplo` para `A2/.env` e preencha `MONGO_URI`.
3. Entre na pasta:
   ```bash
   cd A2
   ```
4. Recrie o banco com os dados de exemplo:
   ```bash
   python criar_banco.py
   ```
5. Suba a API (deixe este terminal aberto):
   ```bash
   python -m uvicorn main:app --reload
   ```
6. Em outro terminal, dentro da pasta `A2`, abra a tela:
   ```bash
   python -m streamlit run app.py
   ```
7. Entre com um usuário de exemplo, como `ana.souza` (tutor) ou `patas.cia` (prestador).

### A3

1. Crie um banco gratuito no [Redis Cloud](https://redis.io/try-free/) e copie o endereço público e a senha do usuário `default`.
2. Instale as dependências:
   ```bash
   pip install -r A3/requirements.txt
   ```
3. Copie `A3/.env.exemplo` para `A3/.env` e preencha `MONGO_URI`, `REDIS_URL`, `ADMIN_SENHA` (a senha do administrador) e, se quiser outro nome para ele, `ADMIN_USUARIO`.
4. Entre na pasta:
   ```bash
   cd A3
   ```
5. Recrie o banco e prepare o Redis:
   ```bash
   python criar_banco.py
   ```
6. Suba a API (deixe este terminal aberto):
   ```bash
   python -m uvicorn main:app --reload
   ```
7. Em outro terminal, dentro da pasta `A3`, abra a tela:
   ```bash
   python -m streamlit run app.py
   ```
8. Entre com um usuário de exemplo (`ana.souza`, `patas.cia`...), todos com a senha `pet123`, ou com `admin` e a senha definida no `.env`.

### A4

1. Crie uma instância gratuita **AuraDB Free** no [console do Neo4j](https://console.neo4j.io) e baixe o arquivo de credenciais que aparece ao criá-la (a senha só é mostrada nessa hora).
2. Instale as dependências:
   ```bash
   pip install -r A4/requirements.txt
   ```
3. Copie `A4/.env.exemplo` para `A4/.env` e preencha `MONGO_URI`, `REDIS_URL`, `ADMIN_SENHA` e as linhas `NEO4J_URI`, `NEO4J_USERNAME` e `NEO4J_PASSWORD`, copiadas do arquivo de credenciais do Aura.
4. Entre na pasta:
   ```bash
   cd A4
   ```
5. Recrie o banco, prepare o Redis e monte o grafo no Neo4j (o resumo deve mostrar 16 nós e 24 relacionamentos):
   ```bash
   python criar_banco.py
   ```
6. Suba a API (deixe este terminal aberto):
   ```bash
   python -m uvicorn main:app --reload
   ```
7. Em outro terminal, dentro da pasta `A4`, abra a tela:
   ```bash
   python -m streamlit run app.py
   ```
8. Entre como `ana.souza` (senha `pet123`) e, na aba *Para o meu pet*, escolha a Mia para ver a recomendação. Entre como `admin` para ver a aba *Grafo no Neo4j*.

> O AuraDB Free pausa depois de 3 dias sem uso. Se a API avisar que o Neo4j está indisponível, retome a instância no console do Neo4j.
