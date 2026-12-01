# Banco Digital (Python Puro + JSON Local)

Sistema bancário simples em **Python puro** (sem APIs e sem bibliotecas externas), todo em português e salvando tudo no arquivo `banco.json`.

---

## Como Rodar

```powershell
python banco.py
```

---

## Contas Prontas para Apresentação

| Perfil | CPF / Login | Senha | PIN (Saque/PIX) | Conta | Saldo Inicial | Cheque Especial |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Alice Silva** | `11122233344` | `123456` | `4826` | `1001` | R$ 2.500,00 | R$ 1.000,00 |
| **Bruno Costa** | `99988877766` | `123456` | `9371` | `2002` | R$ 100,00 | R$ 200,00 |
| **Admin / Gestor** *(Oculto)* | `admin` | `admin123` | — | — | Painel Secreto | — |

---

## Funcionalidades Disponíveis

- **Cliente**: Depositar, **Sacar**, Enviar PIX (com Cheque Especial cobrando juros só sobre o valor usado), Ver Extrato e Empréstimo Pessoal.
- **Gestor (Login `admin` / `admin123`)**: Listar contas/taxas, Desbloquear conta, Alterar senha/PIN, Alterar limite de Cheque Especial, **Alterar taxas de juros** e Resetar `banco.json`.
