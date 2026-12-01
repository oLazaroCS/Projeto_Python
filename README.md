# Banco Digital (Python Puro + JSON Local)

Sistema bancário simples em **Python puro** (sem APIs e sem bibliotecas externas), todo em português e salvando tudo no arquivo `banco.json`.

---

## Como Rodar

```powershell
python banco.py
```

---

## Contas Prontas para Apresentação

| Perfil | CPF / Login | Senha | PIN (PIX) | Conta | Saldo Inicial | Cheque Especial |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Alice Silva** | `11122233344` | `123456` | `4826` | `1001` | R$ 2.500,00 | R$ 1.000,00 |
| **Bruno Costa** | `99988877766` | `123456` | `9371` | `2002` | R$ 100,00 | R$ 200,00 |
| **Admin / Gestor** *(Oculto)* | `admin` | `admin123` | — | — | Painel Secreto | — |

---

## Como Demonstrar o Cheque Especial (Exemplo Exato)

1. Entre na conta do **Bruno** (`99988877766` / `123456`): ele tem **R$ 100,00 de saldo** e **R$ 200,00 de Cheque Especial** (total R$ 300,00).
2. Envie um **PIX de R$ 300,00** para a conta **`1001`** (Alice) usando o PIN **`9371`**.
3. O sistema avisa que vai usar R$ 100,00 do saldo + **R$ 200,00 do Cheque Especial**, cobrando **10% de juros apenas nos R$ 200,00 (= R$ 20,00)** -> dívida de **R$ 220,00**.
4. Depois faça um **Depósito de R$ 300,00** na conta do Bruno: o banco quita automaticamente os **R$ 220,00** do Cheque Especial e deixa **R$ 80,00** livres no saldo!
