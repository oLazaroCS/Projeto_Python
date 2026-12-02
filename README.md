# Banco Digital em Python

Projeto de sistema bancário feito em Python usando apenas bibliotecas nativas (`tkinter`, `json`, `hashlib`, `datetime`, `math`, `os` e `random`), salvando os dados no arquivo `banco.json`.

## Como executar

Versão com interface gráfica (Tkinter):
```powershell
python interface.py
```

Versão no terminal:
```powershell
python banco.py
```

## Contas de teste

| Perfil | CPF / Login | Senha | PIN (Saque/PIX) | Conta | Saldo Inicial | Cheque Especial |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Alice Silva | `11122233344` | `123456` | `4826` | `1001` | R$ 2.500,00 | R$ 1.000,00 |
| Bruno Costa | `99988877766` | `123456` | `9371` | `2002` | R$ 100,00 | R$ 200,00 |
| Gestor (oculto) | `admin` | `admin123` | - | - | Painel Admin | - |

## Requisitos do sistema

### Requisitos funcionais
- Permitir abertura de nova conta com nome, CPF único (11 dígitos), senha (mínimo 4 caracteres) e PIN de 4 números.
- Permitir login do cliente por CPF e senha, e acesso oculto do gestor pelo mesmo formulário (`admin` / `admin123`).
- Permitir ao cliente: depositar, sacar, enviar PIX, consultar extrato e contratar/pagar empréstimo pessoal.
- Permitir ao gestor: listar contas e taxas, desbloquear conta, redefinir senha/PIN, alterar limite de cheque especial, ajustar taxas de juros e resetar o `banco.json`.
- Funcionar tanto pelo terminal (`banco.py`) quanto pela interface desktop (`interface.py`), compartilhando os mesmos dados.

### Requisitos não funcionais
- Python 3 instalado (não precisa instalar pacotes via `pip`).
- Persistência local automática no arquivo `banco.json` (se o arquivo não existir ou estiver corrompido, é recriado automaticamente).
- Senhas e PINs armazenados somente com hash SHA-256.
- Valores monetários tratados com `float`, arredondamento para 2 casas decimais (`round(..., 2)`) e validação contra valores inválidos (`inf`, `nan`).

## Regras de negócio

1. **Abertura de conta**: toda conta nova recebe número único entre `3000` e `9999`, saldo inicial `R$ 0,00` e limite inicial de `R$ 200,00` no Cheque Especial.
2. **Segurança por PIN**: saques e transferências PIX exigem confirmação do PIN de 4 dígitos. Ao errar 3 vezes seguidas, a conta é bloqueada automaticamente e só pode ser liberada pelo Gestor.
3. **Cheque Especial**: se o saque ou PIX ultrapassar o saldo, o sistema usa o limite disponível do Cheque Especial e cobra juros **somente sobre a diferença utilizada** (mediante confirmação do usuário).
4. **Quitação automática**: qualquer entrada de dinheiro (depósito, PIX recebido ou empréstimo liberado) abate primeiro os juros do Cheque Especial, depois o valor usado do Cheque Especial e envia o restante para o saldo.
5. **PIX**: não é permitido transferir para a própria conta e a conta de destino precisa existir no sistema.
6. **Empréstimo pessoal**: teto de `R$ 5.000,00` por contratação, com juros definidos em `config` no `banco.json`. O pagamento do empréstimo usa o saldo da conta e não permite pagar acima do valor devido.
7. **Taxas globais**: as taxas de juros do Cheque Especial e do Empréstimo (padrão `10%`) podem ser alteradas pelo Gestor entre `0%` e `100%`.

## O que precisa ter e o que não pode ter

### O que precisa ter
- 100% Python padrão (sem bibliotecas externas).
- Criptografia SHA-256 para senhas e PINs no `banco.json`.
- Registro de todas as movimentações no extrato com data, hora, tipo, valor e detalhes.
- Confirmação explícita do cliente antes de usar Cheque Especial ou contratar empréstimo.
- Sincronia imediata entre `banco.py` e `interface.py` pelo mesmo `banco.json`.

### O que não pode ter
- Dependências externas, frameworks web ou necessidade de conexão com internet/banco remoto.
- Senhas ou PINs salvos em texto puro no arquivo JSON.
- Operações com valores negativos, zerados, textos inválidos, `inf` ou `nan`.
- Saque, PIX ou contratação de empréstimo em conta bloqueada.
- Juros do Cheque Especial cobrados sobre o valor que já existia no saldo do cliente.
