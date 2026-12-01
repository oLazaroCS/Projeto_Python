# Banco Digital (Python Puro + JSON Local)

Sistema bancário simples em **Python puro** (sem APIs e sem instalar bibliotecas externas), todo em português e salvando os dados no arquivo `banco.json`.

---

## Como Rodar

```powershell
python banco.py
```

---

## Contas Prontas para Apresentação

| Perfil | CPF / Login | Senha | PIN (PIX) | Conta | Saldo Inicial |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Alice Silva** | `11122233344` | `123456` | `4826` | `1001` | R$ 2.500,00 |
| **Bruno Costa** | `99988877766` | `123456` | `9371` | `2002` | R$ 800,00 |
| **Admin / Gestor (Oculto)** | `admin` | `admin123` | - | - | Painel Secreto |

---

## Roteiro Legal para Mostrar na Apresentação

1. Entre na conta da Alice (`11122233344` / `123456`) e faça um **Depósito** e um **PIX** para a conta `2002` (PIN `4826`).
2. Tente fazer outro PIX errando o PIN **3 vezes seguidas** para mostrar o **bloqueio automático da conta**.
3. Saia da conta, clique em **1 - Entrar** e digite o login secreto do Gestor (`CPF: admin` / `Senha: admin123`).
4. No **Painel Secreto do Gestor**, mostre:
   - Listar contas (Alice aparecendo como `BLOQUEADA`)
   - **Desbloquear a conta** da Alice
   - **Alterar senha ou PIN** de um cliente
   - **Resetar o `banco.json`** para o estado original
