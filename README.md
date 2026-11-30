# Banco Digital API (Estrutura Simples e Direta)

Backend de Banco Digital construído com **FastAPI**, **Supabase (PostgreSQL + RLS + RPC Atômica)**, precisão monetária **`Decimal`** e PIN transacional com **Argon2id**.

---

## 1. Estrutura de Arquivos (100% na Raiz, Sem Subpastas)

```text
Projeto_Python/
├── main.py          # Todas as rotas FastAPI (/api/v1/...) e regras de negócio
├── security.py      # Auth JWT, hash Argon2id do PIN, lockout e conexão Supabase
├── schemas.py       # Schemas Pydantic com Decimal estrito (bloqueia float)
├── schema.sql       # SQL do Supabase (NUMERIC(15,2), RLS e RPC atômica)
├── cli.py           # Menu interativo para testar tudo no terminal com input()
├── test_api.py      # Testes automatizados com Pytest
├── requirements.txt
└── .env.example
```

---

## 2. Como Testar Tudo no Terminal (Com `input`)

1. Instale as dependências:
   ```powershell
   pip install -r requirements.txt
   ```
2. Rode o menu interativo no terminal:
   ```powershell
   python cli.py
   ```
   - Você já começa com duas contas prontas para testar (**Alice** com PIN `4826` e **Bruno** com PIN `9371`) ou pode criar uma conta nova na opção `3`.

---

## 3. Como Rodar os Testes Automatizados (`pytest`)

```powershell
pytest -v
```

---

## 4. Como Subir o Servidor HTTP / Swagger UI (`/docs`)

1. Rode o arquivo `schema.sql` no **SQL Editor** do seu projeto Supabase e preencha o `.env` (baseado no `.env.example`).
2. Inicie o servidor FastAPI:
   ```powershell
   uvicorn main:app --reload
   ```
3. Acesse `http://localhost:8000/docs`.
