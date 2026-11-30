# Banco Digital Core API (FastAPI + Supabase)

Backend financeiro construído com **Python 3.11+**, **FastAPI** e **Supabase (PostgreSQL + Auth)** sob práticas rigorosas de **Application Security (AppSec)** e **Engenharia Financeira**.

---

## 1. Pilares de Arquitetura e Segurança (AppSec)

1. **Precisão Monetária Estrita (`Decimal` + `NUMERIC(15,2)`)**:
   - Nenhum valor monetário trafega ou é calculado como `float` (prevenindo erros de representação binária IEEE 754).
   - O Pydantic rejeita entradas `float` brutas nos schemas financeiros e aplica arredondamento bancário (`ROUND_HALF_EVEN` / ABNT NBR 5891).
2. **Transações Atômicas & Prevenção de Race Conditions (Double-Spending)**:
   - Transferências (`execute_atomic_transfer`) e movimentações de saldo (`execute_atomic_balance_change`) ocorrem via **Stored Procedures (RPC) em PL/pgSQL** com `SELECT ... FOR UPDATE`.
   - Em transferências entre duas contas, os locks pessimistas são adquiridos em **ordem determinística de UUID** (`p_sender_account_id < p_receiver_account_id`), eliminando *deadlocks* em transferências simultâneas cruzadas (`A -> B` e `B -> A`).
3. **Idempotência Nativa**:
   - Toda operação que altera saldo exige `idempotency_key` única no Ledger (`transactions`), impedindo cobranças ou transferências duplicadas em retentativas de rede.
4. **PIN Transacional com Argon2id & Proteção Brute-Force**:
   - O PIN de 4 a 6 dígitos é armazenado exclusivamente com hash **Argon2id** (`pwdlib[argon2]`).
   - Após 3 tentativas inválidas consecutivas (`MAX_PIN_ATTEMPTS`), o PIN sofre *lockout* temporário de 15 minutos (`HTTP 423 Locked`) e gera alerta `CRITICAL` na tabela `audit_logs`.
5. **Defesa em Profundidade (RLS + JWT + Service Role Isolada)**:
   - O Row Level Security (RLS) está ativo em todas as tabelas do PostgreSQL.
   - As funções RPC financeiras possuem `REVOKE ALL FROM PUBLIC, anon, authenticated` e `GRANT EXECUTE TO service_role`, garantindo que apenas o backend (após validar JWT, PIN e limites diário/noturno) execute movimentações.

---

## 2. Estrutura do Projeto

```text
banco-digital/
├── app/
│   ├── main.py          # Inicia o FastAPI, rate limit, headers OWASP e tratamento global de erros
│   ├── database.py      # Conexão com o Supabase (usando service_role apenas no backend)
│   ├── security.py      # Validação de JWT do Supabase + hash/verificação Argon2id do PIN
│   ├── schemas.py       # Todos os schemas Pydantic (usando estritamente Decimal para dinheiro)
│   ├── routes/          # Endpoints HTTP (/api/v1/...)
│   │   ├── auth.py
│   │   ├── transactions.py
│   │   ├── products.py
│   │   └── loans.py
│   └── services/        # Regras de negócio (limites, crédito, juros, auditoria)
│       ├── transactions.py
│       ├── products.py
│       └── loans.py
├── sql/
│   └── schema.sql       # Tabelas com NUMERIC(15,2), RLS ativado e funções RPC atômicas
├── tests/
│   └── test_api.py      # Suíte de testes automatizados (Pytest + HTTPX)
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

---

## 3. Passo a Passo: Configurando o Supabase e Subindo o Servidor

### Passo 1: Provisionar o Banco no Supabase
1. Crie um novo projeto em [https://supabase.com](https://supabase.com).
2. No painel do Supabase, abra o **SQL Editor** -> **New Query**.
3. Copie todo o conteúdo de `sql/schema.sql`, cole no editor e clique em **Run**.
   - Isso criará as tabelas (`accounts`, `transactions`, `financial_products`, `account_investments`, `loans`, `audit_logs`), ativará o **RLS**, criará as funções RPC atômicas e fará o *seed* inicial dos produtos financeiros.

### Passo 2: Configurar Variáveis de Ambiente
1. Copie o arquivo `.env.example` para `.env`:
   ```bash
   cp .env.example .env
   ```
2. No painel do Supabase (**Project Settings -> API**), copie e preencha no `.env`:
   - `SUPABASE_URL`: URL do projeto
   - `SUPABASE_ANON_KEY`: Chave `anon` / `public`
   - `SUPABASE_SERVICE_ROLE_KEY`: Chave `service_role` (secreta, usada apenas pelo backend)
   - `SUPABASE_JWT_SECRET`: Segredo JWT (**Project Settings -> API -> JWT Settings -> JWT Secret**)

### Passo 3: Instalar Dependências e Rodar a API
```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Acesse a documentação interativa OpenAPI (Swagger UI) em:
- `http://localhost:8000/docs`

---

## 4. Resumo dos Endpoints (`/api/v1`)

| Método | Rota | Descrição |
| :--- | :--- | :--- |
| `POST` | `/api/v1/auth/register` | Cria usuário no Supabase Auth, conta bancária e hash Argon2id do PIN |
| `POST` | `/api/v1/auth/login` | Autentica usuário e retorna token JWT + dados da conta |
| `GET` | `/api/v1/auth/me` | Consulta dados e saldo atual da conta autenticada |
| `PUT` | `/api/v1/auth/pin` | Rotaciona o PIN transacional (exige PIN atual) |
| `POST` | `/api/v1/transactions/deposit` | Depósito atômico e idempotente via RPC |
| `POST` | `/api/v1/transactions/transfer` | Transferência PIX atômica (`FOR UPDATE`), valida limites e PIN |
| `GET` | `/api/v1/transactions/statement` | Extrato consolidado e saldo em `Decimal` |
| `GET` | `/api/v1/products` | Catálogo de produtos de investimento ativos |
| `POST` | `/api/v1/products/invest` | Aplica saldo em CDB/Caixinha/LCI (exige PIN) |
| `POST` | `/api/v1/products/redeem` | Resgata aplicação com cálculo de rendimento e retenção de IR |
| `POST` | `/api/v1/loans/simulate` | Simula empréstimo pela Tabela Price + CET Anual em `Decimal` |
| `POST` | `/api/v1/loans/contract` | Contrata empréstimo após avaliação de limite de risco e credita valor |
| `POST` | `/api/v1/loans/{loan_id}/pay` | Amortiza parcela de empréstimo debitando da conta corrente |
| `GET` | `/api/v1/loans` | Lista contratos de empréstimo da conta |

---

## 5. Executando os Testes Automatizados

```bash
pytest -v
```
