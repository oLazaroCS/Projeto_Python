# Banco Digital Simples (FastAPI + JSON Local)

Projeto enxuto e didático de um **Banco Digital em Python**, com código todo em **português**, comentado e salvando os dados localmente no arquivo `banco.json`.

---

## 1. Arquivos do Projeto

```text
Projeto_Python/
├── main.py          # API FastAPI com as 5 rotas essenciais e banco de dados local
├── cli.py           # Menu interativo para usar o banco no terminal com input()
├── test_api.py      # 3 testes diretos (depósito, PIX e bloqueio de PIN)
├── banco.json       # Banco de dados local (criado automaticamente)
└── requirements.txt # Dependências do projeto
```

---

## 2. Como Rodar na Apresentação (Terminal com `input`)

```powershell
python cli.py
```

Você pode deixar o arquivo `banco.json` aberto ao lado no editor enquanto usa o menu no terminal para mostrar os saldos e o histórico de PIX atualizando na hora!

---

## 3. Como Rodar os Testes Automatizados

```powershell
python -m pytest -v -p no:cacheprovider
```
