# CLAUDE.md

Este arquivo fornece orientações ao Claude Code (claude.ai/code) ao trabalhar com código neste repositório.

## Visão geral do projeto

Vertex ERP é um ERP empresarial brasileiro com backend em FastAPI e frontend desktop em PySide6 (Qt). O domínio cobre vendas (PDV/vendas), estoque (produtos), clientes, caixa e contas a pagar/receber. Todo o código de domínio (models, variáveis, endpoints, textos de UI) é escrito em português — mantenha essa convenção em código novo.

**Compras/Fornecedores continuam ativos**: routers `fornecedores`/`compras` registrados em `main.py`, tela `telas/fornecedores.py` e services no desktop (a remoção anunciada antes nunca foi concluída; confirmado na auditoria de 12/12/2026).

**Opções de segurança (Configurações, desligadas por padrão):** `exigir_2fa_admin` e `mascarar_dados_clientes` (CPF/telefone/e-mail de cliente só aparecem completos pra admin ou perfil com `clientes.dados_completos`; valor mascarado devolvido numa edição é ignorado pelo servidor). Escritas em rotas só com login são registradas na auditoria (`auditar_escrita`); contagem/cancelamento de estoque exigem `estoque.ajustar`, importar CSV `produtos.importar`, cadastros financeiros `financeiro.ver`.
Desligar a máscara em emergência: `UPDATE configuracoes SET mascarar_dados_clientes = false;`

## Comandos

Backend (executar a partir de `backend/`, usando o `.venv` do repositório):
- Rodar a API pra uso com o frontend: **precisa de HTTPS**, mesmo em dev — `frontend/services/api.py` monta a URL sempre como `https://127.0.0.1:8000` (nunca `http://`), então `uvicorn main:app --reload` puro (HTTP) sobe a API mas o frontend não consegue falar com ela. Suba com certificado autoassinado, gerado/reaproveitado por `app/core/tls.py::garantir_certificado`:
  ```python
  import uvicorn
  from app.core.tls import garantir_certificado
  from main import app
  cert, key = garantir_certificado("certs")
  uvicorn.run(app, host="127.0.0.1", port=8000, ssl_certfile=cert, ssl_keyfile=key)
  ```
  (o pacote final usa o mesmo mecanismo, ver `backend/backend_entry.py`, só que na porta `58734` por padrão em vez de `8000` — ver comentário em `frontend/services/api.py` sobre `_PORTA_PADRAO`). `uvicorn main:app --reload` sem TLS ainda serve pra bater direto na API (testes manuais de rota via curl/Postman), só não serve pro frontend desktop. `/docs`, `/redoc` e `/openapi.json` ficam desligados por padrão (mapa da API exposto): suba com `VERTEX_DOCS=1` pra usá-los em desenvolvimento.
- Rodar migrações: `alembic upgrade head`
- Criar uma migração: `alembic revision --autogenerate -m "descricao"` — **novos models precisam ser importados manualmente em `backend/app/models/__init__.py`**, ou o autogenerate não vai enxergá-los (`migrations/env.py` não importa cada model individualmente, só faz `from app import models`, então é o `__init__.py` do pacote que precisa listar o novo arquivo).
- Rodar testes: `pytest` (teste único: `pytest app/tests/test_venda.py::nome_do_teste`) — suíte real cobrindo todos os módulos do backend (~550 testes, ~92% de cobertura, ~17 min). Usa um banco Postgres de teste separado (`vertexerp_test`, mesmas credenciais do `.env`), criado e recriado do zero automaticamente por `app/tests/conftest.py` a cada execução — não precisa de setup manual.

Frontend (executar a partir de `frontend/`):
- Rodar o app desktop: `python app.py` (requer o backend rodando em `https://127.0.0.1:8000` com TLS, ver acima; sem ele, o login falha com um diálogo "Servidor Offline" — e se o backend estiver em HTTP puro, falha com erro de SSL em vez disso)

Notas de setup:
- O `requirements.txt` na raiz (ASCII/UTF-8 com CRLF, não UTF-16) lista apenas dependências do backend (FastAPI, SQLAlchemy, Alembic, psycopg, python-jose, passlib, pytest, etc.). Pacotes exclusivos do frontend (`PySide6`, `requests`) não estão listados ali e precisam ser instalados separadamente.
- A configuração do backend vem de `backend/.env` (`DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `SECRET_KEY`, ...), carregada diretamente via `python-dotenv` + `os.getenv` em `app/database/session.py` e `migrations/env.py`. `app/config/settings.py` define uma classe `Settings` (pydantic), mas ela está sem uso atualmente — não assuma que é a fonte de verdade.
- Postgres é o único banco suportado (URL `postgresql+psycopg://` montada manualmente em dois lugares, citados acima).
- `backend/migrations/` (incluindo `versions/`) é normalmente versionado no git, não está no `.gitignore` — toda migração nova precisa ser commitada junto com o código que depende dela.

## Arquitetura do backend (`backend/app/`)

Estrutura em camadas rígida, um arquivo por entidade por camada — siga esse padrão exatamente ao adicionar uma nova entidade de domínio:

```
models/<entidade>.py                     Models SQLAlchemy (estilo 2.0, Mapped/mapped_column)
schemas/<entidade>.py                    Schemas Pydantic Create/Update/Response
repositories/<entidade>_repository.py    Métodos estáticos, db.query/add/commit puro — sem regra de negócio
services/<entidade>_service.py           Métodos estáticos, regras de negócio, levanta Exception simples em erro, chama o repository
api/v1/<entidade>.py                     APIRouter do FastAPI, um router por entidade, chama o service
```

- `backend/main.py` é o único lugar onde os routers são registrados (`app.include_router(...)`) — o router de uma entidade nova precisa ser incluído lá. Também é onde vive o handler global (`@app.exception_handler(Exception)`) que converte `raise Exception("mensagem")` (e `ValueError`) de service em `400 {"detail": "mensagem"}`. Qualquer outro tipo de exceção (KeyError, erro do banco, bug) vira `500` com texto genérico — a mensagem interna só vai pro log, nunca pro cliente. Por isso erro de regra de negócio tem que ser `Exception`/`ValueError` simples, não uma subclasse.
- Todos os routers usam o mesmo `get_db` de `app.auth.dependencies` (antes cada um tinha uma cópia, o que dava uma sessão do banco por dependência na mesma requisição). Os testes ainda aplicam o override em cada módulo (`MODULOS_COM_GET_DB` em `app/tests/conftest.py`), que agora aponta sempre pra mesma função.
- Autenticação: `app/auth/jwt.py` emite JWTs HS256, com `SECRET_KEY`/`JWT_ALGORITHM`/`ACCESS_TOKEN_EXPIRE_MINUTES` lidos do `.env` (não mais hardcoded). `app/auth/dependencies.get_current_user` decodifica o bearer token e carrega o `User` — o objeto retornado é uma instância ORM (`usuario.id`, não `usuario["id"]`). O access token leva o id da sessão (`sid`, o `RefreshToken`); a cada pedido `get_current_user` confere que a sessão não foi revogada (encerrar sessão e trocar senha derrubam o token na hora). Senha nova (cadastro/troca/redefinição) passa por `validar_senha_nova` em `app/auth/hash.py`: 8 a 72 caracteres, sem senhas óbvias. `configuracoes.exigir_2fa_admin` (desligada por padrão, tela Configurações > E-mail) faz todo administrador passar pelo código por e-mail no login, mesmo sem ter ligado o 2FA dele; só liga se o e-mail de teste chegar ao admin que está ligando (`ConfiguracaoService._provar_email_funcionando`) e, se o envio falhar depois, o login do admin falha fechado (503). **Se o SMTP quebrar e trancar os admins:** `UPDATE configuracoes SET exigir_2fa_admin = false;` direto no Postgres. O limite de tentativas de login (`app/auth/rate_limit.py`, em memória) conta por (IP + e-mail) e por IP. Senha do e-mail e token do WhatsApp (`models/configuracao.py`) ficam cifrados no banco (`app/core/cifra.py`, chave derivada do `SECRET_KEY`): se o `SECRET_KEY` mudar, essas duas credenciais leem como vazias e precisam ser digitadas de novo.
- Autorização: `app/auth/dependencies.get_current_admin` (mesmo módulo) bloqueia com `403` quem não tem `admin=True`. Usado em `Depends(get_current_admin)` no lugar de `Depends(get_current_user)` nas rotas destrutivas/de cancelamento (excluir cliente/fornecedor/categoria/produto, cancelar compra/venda/conta a pagar/receber, fechar caixa). Todo usuário novo nasce com `admin=False`; promover alguém exige já ser admin (`PUT /users/{id}/admin`) — o primeiro admin do sistema é definido direto no banco.
- Tipos de erro transversais ficam em `app/core/exceptions.py` (subclasses de `VertexException` com status/detail fixos), mas a maioria dos services ainda faz `raise Exception("mensagem")` diretamente, contando com o handler global do `main.py` — os dois padrões coexistem.
- Paginação: toda rota de listagem aceita `skip`/`limit` (default `0`/`100`, `limit` máximo `500`), propagados por rota → service → repository (`.offset(skip).limit(limit)` + `order_by` explícito, necessário para paginação determinística). Ao adicionar uma nova rota de listagem, siga esse padrão. Exceção: `listar_pendentes()` de contas a pagar/receber não é paginado, pois `FinanceiroService.fluxo_caixa` depende do total real para o cálculo — não adicione paginação ali sem revisar esse consumidor primeiro.
- Campos de status nos models (ex.: status de compra/venda/caixa/conta) são strings simples; as classes `Enum` correspondentes ficam em `app/enums/` como referência — os models não usam colunas `Enum` do SQLAlchemy.
- **Pydantic é v2 (`2.12.5`)** — use a API v2 (`.model_validate()`, `.model_dump()`). Todo schema herda de `app.schemas.base.Schema` (não de `BaseModel` direto), que já traz `from_attributes=True` (não precisa de `class Config`), aceita número em campo `str` e serializa `Decimal` como número no JSON — o frontend e o app mobile esperam número, e a v2 pura mandaria string. Campo `Optional`/`| None` precisa de `= None` explícito, senão vira obrigatório na v2.
- O diretório `database/` na raiz do repo (**não** confundir com `backend/app/database/`) guarda mixins compartilhados do SQLAlchemy (`BaseModelMixin` para `ativo`/`criado_em`/`atualizado_em`, `AuditMixin` para `criado_por`/`atualizado_por`) e `CodeGenerator` para códigos sequenciais com prefixo — ainda não são aplicados de forma consistente nos models existentes, mas models novos devem usá-los quando precisarem de campos de auditoria/soft-delete.
- Veja `docs/06-roadmap.md` na raiz do repo para o histórico de bugs já corrigidos e problemas conhecidos ainda em aberto.

## Arquitetura do frontend (`frontend/`)

- Ponto de entrada `app.py` → `telas/login.py` (`LoginWindow`) → após login bem-sucedido abre `telas/principal.py` (`PrincipalWindow`), um `QMainWindow` com menu lateral e um `QStackedWidget` contendo um widget de página por módulo (dashboard, PDV, produtos, clientes, caixa, contas a pagar/receber, ...).
- `services/api.py` contém um cliente HTTP genérico mínimo (`login`/`get`/`post`/`put`/`delete`) com um `TOKEN` global de módulo, definido no login e enviado como Bearer. Os módulos de service por entidade (`services/cliente_service.py`, `services/produto_service.py`, ...) encapsulam isso para chamar endpoints específicos.
- **`frontend/design/` é o design system atual e a base de praticamente toda tela** (`tokens.py` — cor/raio/tipografia/sombra, com paleta clara e escura e `aplicar(escuro: bool)` pra trocar tema em runtime; `widgets.py` — componentes reutilizáveis `Card`/`CardKPI`/`BotaoPrimario`/`BotaoSucesso`/`BotaoPerigo`/`BotaoSecundario`/`Badge`/`Avatar`/`CampoTexto`; mais `theme.py`, `sidebar.py`, `header.py`, `icons.py`, `fonts.py`, `animations.py`, `responsive.py`, `charts.py`). Todas as telas importam `design/` (só o helper `telas/comprovante_acoes.py` não). **Nunca escrever cor hex direto num stylesheet de tela** — sempre `tokens.PRIMARIA` etc. (exceção legítima: HTML de recibo/comprovante impresso, que deve ficar fixo preto-no-branco independente do tema; e paletas decorativas fixas tipo `_CORES_MONOGRAMA` de avatar, que não são texto/superfície da UI).
- **`BaseCRUDWindow`/`BaseCadastroDialog` (`widgets/base/`) não pegaram** — apesar do nome "padrão novo", só `telas/vendas.py` usa `BaseCRUDWindow`; todo o resto (`produtos.py`, `clientes.py`, `contas_pagar.py`, ...) é `QWidget`/`QDialog` construído à mão + `design/`. `BaseCadastroDialog` tem **zero telas usando**. Não assuma que é o padrão a seguir em tela nova sem confirmar — hoje o padrão de fato é "QWidget/QDialog manual estilizado com `design/`".
- `widgets/fields/*`: `money_field.py` (`MoneyField`), `quantity_field.py` (`QuantityField`), `cpf_field.py` (`CpfCnpjField` — máscara única que detecta CPF/CNPJ pela quantidade de dígitos), `phone_field.py` (`PhoneField`) e `email_field.py` (`EmailField`, validação de formato ao vivo via `utils.validacao.email_valido`) estão implementados e usados em `cadastro_cliente.py`/`configuracoes.py`/`gerenciar_usuarios.py`. Só `search_field.py` continua **vazio**. `widgets/buttons/*` também segue vazio — nunca implementado, não assuma que tem conteúdo.
- Os imports de widgets Qt usam caminhos absolutos com raiz em `frontend/` (ex.: `from telas.cadastro_cliente import ...`, `from design import tokens`), então `frontend/` precisa estar no `sys.path`/diretório de trabalho ao rodar o app.

## Vitrine virtual (`vitrine/`)

Site estatico Next.js/TypeScript da loja (ver `vitrine/README.md`). Le' so' `GET /vitrine/` (rota publica, sem login, `backend/app/api/v1/vitrine.py`) -- produto aparece se `ativo` e `vitrine_publicar`. O schema `app/schemas/vitrine.py` e' lista branca: nunca adicionar custo, estoque exato ou dado interno nele. O PC da loja nao e' exposto: `vitrine/scripts/exportar_vitrine.py` gera o snapshot `dados/` que vai pra hospedagem. CORS so' liga com `VITRINE_ORIGENS` no `.env`.
