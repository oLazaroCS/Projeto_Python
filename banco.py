import hashlib
import json
import os
import random
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN

# Garante que o banco.json fique sempre na mesma pasta do banco.py
PASTA_ATUAL = os.path.dirname(os.path.abspath(__file__))
ARQUIVO_BANCO = os.path.join(PASTA_ATUAL, "banco.json")

# Taxas de juros (10% = 0.10, fácil de conferir na apresentação)
TAXA_JUROS_CHEQUE = Decimal("0.10")      # 10% cobrado APENAS sobre o valor usado do cheque especial
TAXA_JUROS_EMPRESTIMO = Decimal("0.10")  # 10% de juros no empréstimo pessoal
LIMITE_EMPRESTIMO_MAX = Decimal("5000.00")

# Credenciais escondidas do Gestor / Admin (não aparecem no menu do cliente)
ADMIN_LOGIN = "admin"
ADMIN_SENHA_HASH = hashlib.sha256("admin123".encode("utf-8")).hexdigest()


# =============================================================================
# 1. FUNÇÕES DE SEGURANÇA, DINHEIRO E BANCO DE DADOS (JSON)
# =============================================================================
def gerar_hash(texto):
    """Transforma uma senha ou PIN em código criptografado (SHA-256) para não salvar em texto puro."""
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def limpar_cpf(cpf):
    """Remove pontos, traços e espaços caso o usuário digite 111.222.333-44."""
    return cpf.strip().replace(".", "").replace("-", "").replace(" ", "")


def formatar_dinheiro(valor):
    """Converte um texto ou número para Decimal com exatamente 2 casas decimais (evita erro de centavos)."""
    numero = Decimal(str(valor))
    if not numero.is_finite():
        raise InvalidOperation("Valor infinito ou inválido")
    return numero.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)


def salvar_banco(dados):
    """Salva as contas e transações no arquivo banco.json."""
    with open(ARQUIVO_BANCO, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, indent=2, ensure_ascii=False)


def resetar_banco():
    """Recria o banco.json do zero com 2 contas prontas para demonstração."""
    dados_iniciais = {
        "contas": [
            {
                "numero_conta": "1001",
                "nome": "Alice Silva",
                "cpf": "11122233344",
                "senha_hash": gerar_hash("123456"),
                "pin_hash": gerar_hash("4826"),
                "tentativas_pin": 0,
                "bloqueada": False,
                "saldo": "2500.00",
                "limite_cheque": "1000.00",
                "cheque_usado": "0.00",
                "juros_cheque": "0.00",
                "emprestimo_devido": "0.00",
            },
            {
                "numero_conta": "2002",
                "nome": "Bruno Costa",
                "cpf": "99988877766",
                "senha_hash": gerar_hash("123456"),
                "pin_hash": gerar_hash("9371"),
                "tentativas_pin": 0,
                "bloqueada": False,
                "saldo": "100.00",          # Exemplo pronto: saldo 100 + cheque especial 200 = 300
                "limite_cheque": "200.00",
                "cheque_usado": "0.00",
                "juros_cheque": "0.00",
                "emprestimo_devido": "0.00",
            },
        ],
        "transacoes": [],
    }
    salvar_banco(dados_iniciais)
    return dados_iniciais


def carregar_banco():
    """Lê o arquivo banco.json. Se não existir ou estiver corrompido, recria automaticamente."""
    if not os.path.exists(ARQUIVO_BANCO):
        return resetar_banco()
    try:
        with open(ARQUIVO_BANCO, "r", encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
            if "contas" not in dados or "transacoes" not in dados:
                return resetar_banco()
            # Garante compatibilidade caso exista um banco.json antigo sem os campos de crédito
            for conta in dados["contas"]:
                conta.setdefault("limite_cheque", "200.00")
                conta.setdefault("cheque_usado", "0.00")
                conta.setdefault("juros_cheque", "0.00")
                conta.setdefault("emprestimo_devido", "0.00")
            return dados
    except (json.JSONDecodeError, OSError):
        print("\n[AVISO] banco.json estava vazio ou corrompido e foi restaurado.")
        return resetar_banco()


def buscar_por_numero(dados, numero_conta):
    """Procura uma conta pelo número (ex: 1001). Retorna a conta ou None se não existir."""
    for conta in dados["contas"]:
        if conta["numero_conta"] == numero_conta:
            return conta
    return None


def buscar_por_cpf(dados, cpf):
    """Procura uma conta pelo CPF. Retorna a conta ou None se não existir."""
    for conta in dados["contas"]:
        if conta["cpf"] == cpf:
            return conta
    return None


def ler_valor_positivo(mensagem):
    """Pede um valor em dinheiro ao usuário e garante que seja um número maior que zero."""
    texto = input(mensagem).strip().replace(",", ".")
    try:
        valor = formatar_dinheiro(texto)
        if valor <= Decimal("0.00"):
            print("\n[ERRO] O valor precisa ser maior que zero.")
            return None
        return valor
    except InvalidOperation:
        print("\n[ERRO] Valor inválido! Digite apenas números (ex: 150.00).")
        return None


def aplicar_entrada_dinheiro(conta, valor):
    """
    Quando entra dinheiro (depósito ou PIX recebido), quita automaticamente
    primeiro os juros e o valor usado do Cheque Especial; o que sobrar vai para o saldo.
    """
    restante = valor
    juros = Decimal(conta["juros_cheque"])
    usado = Decimal(conta["cheque_usado"])
    total_abatido = Decimal("0.00")

    # 1. Abate primeiro os juros do cheque especial
    if juros > Decimal("0.00") and restante > Decimal("0.00"):
        pago_juros = min(restante, juros)
        juros = formatar_dinheiro(juros - pago_juros)
        restante = formatar_dinheiro(restante - pago_juros)
        total_abatido = formatar_dinheiro(total_abatido + pago_juros)

    # 2. Abate o valor principal usado do cheque especial
    if usado > Decimal("0.00") and restante > Decimal("0.00"):
        pago_usado = min(restante, usado)
        usado = formatar_dinheiro(usado - pago_usado)
        restante = formatar_dinheiro(restante - pago_usado)
        total_abatido = formatar_dinheiro(total_abatido + pago_usado)

    # 3. O que sobrar entra no saldo normal da conta
    novo_saldo = formatar_dinheiro(Decimal(conta["saldo"]) + restante)

    conta["juros_cheque"] = str(juros)
    conta["cheque_usado"] = str(usado)
    conta["saldo"] = str(novo_saldo)

    return total_abatido, novo_saldo


# =============================================================================
# 2. FUNÇÕES DO CLIENTE (CRIAR CONTA, DEPOSITAR, PIX, EMPRÉSTIMO E EXTRATO)
# =============================================================================
def criar_conta():
    """Cadastra um novo cliente (já com R$ 200,00 de limite de cheque especial) no banco.json."""
    print("\n--- ABRIR NOVA CONTA ---")
    dados = carregar_banco()

    nome = input("Nome completo: ").strip()
    if len(nome) < 3:
        print("\n[ERRO] Digite um nome válido (mínimo 3 letras).")
        return

    cpf = limpar_cpf(input("CPF (11 números): "))
    if len(cpf) != 11 or not cpf.isdigit():
        print("\n[ERRO] O CPF deve ter exatamente 11 números.")
        return

    if buscar_por_cpf(dados, cpf):
        print("\n[ERRO] Já existe uma conta cadastrada com este CPF.")
        return

    senha = input("Crie uma senha de login (mínimo 4 caracteres): ").strip()
    if len(senha) < 4:
        print("\n[ERRO] A senha precisa ter pelo menos 4 caracteres.")
        return

    pin = input("Crie um PIN de 4 números para autorizar PIX (ex: 2580): ").strip()
    if len(pin) != 4 or not pin.isdigit():
        print("\n[ERRO] O PIN deve ter exatamente 4 números.")
        return

    numero_conta = str(random.randint(3000, 9999))
    while buscar_por_numero(dados, numero_conta):
        numero_conta = str(random.randint(3000, 9999))

    nova_conta = {
        "numero_conta": numero_conta,
        "nome": nome,
        "cpf": cpf,
        "senha_hash": gerar_hash(senha),
        "pin_hash": gerar_hash(pin),
        "tentativas_pin": 0,
        "bloqueada": False,
        "saldo": "0.00",
        "limite_cheque": "200.00",
        "cheque_usado": "0.00",
        "juros_cheque": "0.00",
        "emprestimo_devido": "0.00",
    }

    dados["contas"].append(nova_conta)
    salvar_banco(dados)
    print(f"\n[OK] Conta criada com sucesso! Seu número de conta é: {numero_conta}")
    print("     Você ganhou R$ 200.00 de limite no Cheque Especial!")


def depositar(numero_conta):
    """Deposita dinheiro na conta. Se houver dívida no Cheque Especial, quita primeiro."""
    print("\n--- DEPOSITAR DINHEIRO ---")
    valor = ler_valor_positivo("Valor do depósito (ex: 200.00): ")
    if not valor:
        return

    dados = carregar_banco()
    conta = buscar_por_numero(dados, numero_conta)
    if not conta:
        print("\n[ERRO] Conta não encontrada.")
        return

    abatido, novo_saldo = aplicar_entrada_dinheiro(conta, valor)

    dados["transacoes"].append(
        {
            "data": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
            "tipo": "DEPOSITO",
            "origem": "-",
            "destino": numero_conta,
            "valor": str(valor),
            "detalhe": f"Quitou R$ {abatido} do cheque especial" if abatido > 0 else "Depósito em conta",
        }
    )
    salvar_banco(dados)
    print(f"\n[OK] Depósito de R$ {valor} concluído!")
    if abatido > Decimal("0.00"):
        divida_restante = formatar_dinheiro(Decimal(conta["cheque_usado"]) + Decimal(conta["juros_cheque"]))
        print(f"     Abatido automaticamente do Cheque Especial: R$ {abatido}")
        print(f"     Dívida restante no Cheque Especial: R$ {divida_restante}")
    print(f"     Novo saldo em conta: R$ {novo_saldo}")


def enviar_pix(numero_origem):
    """
    Envia PIX para outra conta.
    Se o saldo não for suficiente, usa o Cheque Especial e cobra juros
    APENAS em cima da parte usada do Cheque Especial!
    """
    print("\n--- ENVIAR PIX ---")
    dados = carregar_banco()
    origem = buscar_por_numero(dados, numero_origem)
    if not origem:
        print("\n[ERRO] Conta de origem não encontrada.")
        return

    if origem["bloqueada"]:
        print("\n[BLOQUEADO] Sua conta está bloqueada por erro de PIN. Procure o Gestor!")
        return

    saldo_atual = Decimal(origem["saldo"])
    limite_total = Decimal(origem["limite_cheque"])
    cheque_ja_usado = Decimal(origem["cheque_usado"])
    cheque_disponivel = formatar_dinheiro(max(Decimal("0.00"), limite_total - cheque_ja_usado))
    total_disponivel = formatar_dinheiro(saldo_atual + cheque_disponivel)

    print(f"Saldo: R$ {saldo_atual} | Cheque Especial disponível: R$ {cheque_disponivel} | Total: R$ {total_disponivel}")

    numero_destino = input("\nNúmero da conta de destino (ex: 1001): ").strip()
    if numero_destino == numero_origem:
        print("\n[ERRO] Você não pode fazer PIX para a sua própria conta.")
        return

    destino = buscar_por_numero(dados, numero_destino)
    if not destino:
        print("\n[ERRO] Conta de destino não encontrada.")
        return

    valor = ler_valor_positivo(f"Valor do PIX para {destino['nome']} (ex: 300.00): ")
    if not valor:
        return

    if valor > total_disponivel:
        print(f"\n[ERRO] Limite insuficiente! Seu total disponível (Saldo + Cheque Especial) é R$ {total_disponivel}.")
        return

    # Calcula quanto vai sair do saldo e quanto precisará usar do Cheque Especial
    valor_do_cheque = Decimal("0.00")
    juros_cobrados = Decimal("0.00")

    if valor > saldo_atual:
        valor_do_cheque = formatar_dinheiro(valor - saldo_atual)
        # Juros cobrados APENAS em cima do valor usado do cheque especial
        juros_cobrados = formatar_dinheiro(valor_do_cheque * TAXA_JUROS_CHEQUE)

        print("\n[AVISO DE CHEQUE ESPECIAL]")
        print(f"  • Do seu saldo será usado         : R$ {saldo_atual}")
        print(f"  • Do Cheque Especial será usado   : R$ {valor_do_cheque}")
        print(f"  • Juros (10% apenas nos R$ {valor_do_cheque}): R$ {juros_cobrados}")
        print(f"  • Nova dívida gerada nesta operação: R$ {formatar_dinheiro(valor_do_cheque + juros_cobrados)}")

        confirmar = input("\nDeseja continuar usando o Cheque Especial? (s/n): ").strip().lower()
        if confirmar != "s":
            print("\nPIX cancelado.")
            return

    # Validação de segurança do PIN (bloqueia na 3ª tentativa errada)
    pin = input("Digite seu PIN de 4 números para confirmar: ").strip()
    if origem["pin_hash"] != gerar_hash(pin):
        origem["tentativas_pin"] += 1
        if origem["tentativas_pin"] >= 3:
            origem["bloqueada"] = True
            salvar_banco(dados)
            print("\n[BLOQUEADO] Você errou o PIN 3 vezes! Conta bloqueada por segurança.")
        else:
            restantes = 3 - origem["tentativas_pin"]
            salvar_banco(dados)
            print(f"\n[ERRO] PIN incorreto! Você ainda tem {restantes} tentativa(s).")
        return

    # Acertou o PIN -> zera contador de erros
    origem["tentativas_pin"] = 0

    # Atualiza saldo e cheque especial da conta de origem
    if valor_do_cheque > Decimal("0.00"):
        origem["saldo"] = "0.00"
        origem["cheque_usado"] = str(formatar_dinheiro(cheque_ja_usado + valor_do_cheque))
        origem["juros_cheque"] = str(formatar_dinheiro(Decimal(origem["juros_cheque"]) + juros_cobrados))
        detalhe_tx = f"Usou R$ {valor_do_cheque} do cheque especial (+ R$ {juros_cobrados} juros)"
    else:
        origem["saldo"] = str(formatar_dinheiro(saldo_atual - valor))
        detalhe_tx = "PIX usando apenas saldo"

    # Credita na conta de destino (também abatendo cheque especial se destino estiver devendo)
    aplicar_entrada_dinheiro(destino, valor)

    dados["transacoes"].append(
        {
            "data": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
            "tipo": "PIX",
            "origem": numero_origem,
            "destino": numero_destino,
            "valor": str(valor),
            "detalhe": detalhe_tx,
        }
    )
    salvar_banco(dados)

    print(f"\n[OK] PIX de R$ {valor} enviado para {destino['nome']}!")
    print(f"     Saldo atual: R$ {origem['saldo']}")
    if valor_do_cheque > Decimal("0.00"):
        divida_total = formatar_dinheiro(Decimal(origem["cheque_usado"]) + Decimal(origem["juros_cheque"]))
        print(f"     Dívida total do Cheque Especial: R$ {divida_total} (Usado: R$ {origem['cheque_usado']} + Juros: R$ {origem['juros_cheque']})")


def menu_emprestimo(numero_conta):
    """Permite ao cliente pegar um empréstimo pessoal ou pagar a dívida do empréstimo."""
    dados = carregar_banco()
    conta = buscar_por_numero(dados, numero_conta)
    if not conta:
        return

    divida_cheque = formatar_dinheiro(Decimal(conta["cheque_usado"]) + Decimal(conta["juros_cheque"]))
    emprestimo_devido = Decimal(conta["emprestimo_devido"])

    print("\n--- CRÉDITO E EMPRÉSTIMO ---")
    print(f"  Cheque Especial: Limite R$ {conta['limite_cheque']} | Usado: R$ {conta['cheque_usado']} | Juros: R$ {conta['juros_cheque']} (Total: R$ {divida_cheque})")
    print(f"  Empréstimo Pessoal em aberto: R$ {emprestimo_devido}")
    print("\n  1 - Solicitar Empréstimo Pessoal (10% de juros)")
    print("  2 - Pagar Empréstimo Pessoal usando o saldo")
    print("  0 - Voltar")

    op = input("\nEscolha uma opção: ").strip()

    if op == "1":
        if conta["bloqueada"]:
            print("\n[BLOQUEADO] Conta bloqueada não pode contratar empréstimo.")
            return

        valor = ler_valor_positivo(f"Quanto deseja pegar emprestado? (máx R$ {LIMITE_EMPRESTIMO_MAX}): ")
        if not valor:
            return
        if valor > LIMITE_EMPRESTIMO_MAX:
            print(f"\n[ERRO] O valor máximo por empréstimo é R$ {LIMITE_EMPRESTIMO_MAX}.")
            return

        juros = formatar_dinheiro(valor * TAXA_JUROS_EMPRESTIMO)
        total_a_pagar = formatar_dinheiro(valor + juros)

        print(f"\nResumo: Você recebe R$ {valor} agora e paga R$ {total_a_pagar} (juros de R$ {juros}).")
        if input("Confirmar contratação? (s/n): ").strip().lower() != "s":
            print("\nEmpréstimo cancelado.")
            return

        # Credita o empréstimo na conta e registra a dívida
        aplicar_entrada_dinheiro(conta, valor)
        conta["emprestimo_devido"] = str(formatar_dinheiro(emprestimo_devido + total_a_pagar))
        dados["transacoes"].append(
            {
                "data": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
                "tipo": "EMPRESTIMO",
                "origem": "BANCO",
                "destino": numero_conta,
                "valor": str(valor),
                "detalhe": f"Total a pagar com juros: R$ {total_a_pagar}",
            }
        )
        salvar_banco(dados)
        print(f"\n[OK] Empréstimo de R$ {valor} liberado na sua conta!")
        print(f"     Novo saldo: R$ {conta['saldo']} | Total de empréstimo devido: R$ {conta['emprestimo_devido']}")

    elif op == "2":
        if emprestimo_devido <= Decimal("0.00"):
            print("\nVocê não possui empréstimo em aberto!")
            return

        valor = ler_valor_positivo(f"Quanto deseja pagar da dívida (R$ {emprestimo_devido})? ")
        if not valor:
            return

        saldo_atual = Decimal(conta["saldo"])
        valor_pagamento = min(valor, emprestimo_devido)

        if saldo_atual < valor_pagamento:
            print(f"\n[ERRO] Saldo insuficiente! Seu saldo atual é R$ {saldo_atual}.")
            return

        conta["saldo"] = str(formatar_dinheiro(saldo_atual - valor_pagamento))
        conta["emprestimo_devido"] = str(formatar_dinheiro(emprestimo_devido - valor_pagamento))

        dados["transacoes"].append(
            {
                "data": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
                "tipo": "PAG_EMPR",
                "origem": numero_conta,
                "destino": "BANCO",
                "valor": str(valor_pagamento),
                "detalhe": f"Restante do empréstimo: R$ {conta['emprestimo_devido']}",
            }
        )
        salvar_banco(dados)
        print(f"\n[OK] Pagamento de R$ {valor_pagamento} realizado!")
        print(f"     Novo saldo: R$ {conta['saldo']} | Empréstimo restante: R$ {conta['emprestimo_devido']}")


def ver_extrato(numero_conta):
    """Mostra o saldo, a situação do cheque especial/empréstimo e o histórico de transações."""
    dados = carregar_banco()
    conta = buscar_por_numero(dados, numero_conta)
    if not conta:
        print("\n[ERRO] Conta não encontrada.")
        return

    divida_cheque = formatar_dinheiro(Decimal(conta["cheque_usado"]) + Decimal(conta["juros_cheque"]))

    print(f"\n--- EXTRATO DE {conta['nome'].upper()} (CONTA {numero_conta}) ---")
    print(f"Saldo atual        : R$ {conta['saldo']}")
    print(f"Cheque Especial    : Limite R$ {conta['limite_cheque']} | Dívida: R$ {divida_cheque} (Usado R$ {conta['cheque_usado']} + Juros R$ {conta['juros_cheque']})")
    print(f"Empréstimo em aberto: R$ {conta['emprestimo_devido']}")
    print("-" * 74)

    encontrou = False
    for t in dados["transacoes"]:
        if t["origem"] == numero_conta or t["destino"] == numero_conta:
            sinal = "-" if t["origem"] == numero_conta else "+"
            detalhe = f" | {t['detalhe']}" if t.get("detalhe") else ""
            print(f"[{t['data']}] {t['tipo']:10} | {sinal} R$ {t['valor']:>8}{detalhe}")
            encontrou = True

    if not encontrou:
        print("Nenhuma movimentação registrada ainda.")
    print("-" * 74)


def menu_cliente(numero_conta):
    """Menu exibido depois que o cliente faz login com sucesso."""
    while True:
        dados = carregar_banco()
        conta = buscar_por_numero(dados, numero_conta)
        if not conta:
            print("\n[AVISO] Sessão encerrada (conta não encontrada).")
            break

        status = "BLOQUEADA" if conta["bloqueada"] else "ATIVA"
        cheque_disp = formatar_dinheiro(max(Decimal("0.00"), Decimal(conta["limite_cheque"]) - Decimal(conta["cheque_usado"])))
        divida_cheque = formatar_dinheiro(Decimal(conta["cheque_usado"]) + Decimal(conta["juros_cheque"]))

        print("\n" + "=" * 64)
        print(f"  Olá, {conta['nome']} | Conta: {conta['numero_conta']} | Status: {status}")
        print(f"  Saldo: R$ {conta['saldo']} | Cheque Especial Disp.: R$ {cheque_disp}")
        if divida_cheque > Decimal("0.00") or Decimal(conta["emprestimo_devido"]) > Decimal("0.00"):
            print(f"  Dívidas -> Cheque Especial: R$ {divida_cheque} | Empréstimo: R$ {conta['emprestimo_devido']}")
        print("=" * 64)
        print("  1 - Depositar Dinheiro")
        print("  2 - Enviar PIX (usa saldo + cheque especial se precisar)")
        print("  3 - Ver Extrato")
        print("  4 - Crédito e Empréstimo Pessoal")
        print("  0 - Sair da Conta (Logout)")

        opcao = input("\nEscolha uma opção: ").strip()

        if opcao == "1":
            depositar(numero_conta)
        elif opcao == "2":
            enviar_pix(numero_conta)
        elif opcao == "3":
            ver_extrato(numero_conta)
        elif opcao == "4":
            menu_emprestimo(numero_conta)
        elif opcao == "0":
            print("\nVocê saiu da sua conta.")
            break
        else:
            print("\n[!] Opção inválida.")


# =============================================================================
# 3. FUNÇÕES ESCONDIDAS DO ADMIN / GESTOR
# =============================================================================
def admin_listar_contas():
    """Mostra todas as contas cadastradas, saldos, dívidas e status."""
    dados = carregar_banco()
    print("\n--- TODAS AS CONTAS DO SISTEMA ---")
    for c in dados["contas"]:
        status = "BLOQUEADA" if c["bloqueada"] else "ATIVA"
        div_cheque = formatar_dinheiro(Decimal(c["cheque_usado"]) + Decimal(c["juros_cheque"]))
        print(
            f"  Conta: {c['numero_conta']} | Nome: {c['nome']:12} | Saldo: R$ {c['saldo']:>8} | "
            f"Cheque Lim: R$ {c['limite_cheque']:>7} (Dív: R$ {div_cheque}) | "
            f"Empr: R$ {c['emprestimo_devido']} | {status}"
        )


def admin_desbloquear_conta():
    """Remove o bloqueio de uma conta e zera as tentativas erradas de PIN."""
    admin_listar_contas()
    numero = input("\nDigite o número da conta para desbloquear: ").strip()

    dados = carregar_banco()
    conta = buscar_por_numero(dados, numero)
    if not conta:
        print("\n[ERRO] Conta não encontrada.")
        return

    conta["bloqueada"] = False
    conta["tentativas_pin"] = 0
    salvar_banco(dados)
    print(f"\n[OK] Conta {numero} ({conta['nome']}) foi DESBLOQUEADA com sucesso!")


def admin_alterar_senha():
    """Permite ao gestor redefinir a senha de login e/ou o PIN de qualquer conta."""
    admin_listar_contas()
    numero = input("\nDigite o número da conta para alterar credenciais: ").strip()

    dados = carregar_banco()
    conta = buscar_por_numero(dados, numero)
    if not conta:
        print("\n[ERRO] Conta não encontrada.")
        return

    print(f"\nAlterando dados de: {conta['nome']} (Conta {numero})")
    nova_senha = input("Nova senha de login (ou aperte Enter para manter a atual): ").strip()
    novo_pin = input("Novo PIN de 4 números (ou aperte Enter para manter o atual): ").strip()

    if nova_senha and len(nova_senha) < 4:
        print("\n[ERRO] A senha precisa ter no mínimo 4 caracteres. Nenhuma alteração foi salva.")
        return

    if novo_pin and (len(novo_pin) != 4 or not novo_pin.isdigit()):
        print("\n[ERRO] O PIN precisa ter exatamente 4 números. Nenhuma alteração foi salva.")
        return

    if not nova_senha and not novo_pin:
        print("\nNenhuma alteração foi feita.")
        return

    if nova_senha:
        conta["senha_hash"] = gerar_hash(nova_senha)
    if novo_pin:
        conta["pin_hash"] = gerar_hash(novo_pin)
        conta["tentativas_pin"] = 0

    salvar_banco(dados)
    print(f"\n[OK] Credenciais de {conta['nome']} atualizadas no banco.json!")


def admin_alterar_limite():
    """Permite ao gestor aumentar ou diminuir o limite de Cheque Especial de um cliente."""
    admin_listar_contas()
    numero = input("\nDigite o número da conta para alterar o limite de Cheque Especial: ").strip()

    dados = carregar_banco()
    conta = buscar_por_numero(dados, numero)
    if not conta:
        print("\n[ERRO] Conta não encontrada.")
        return

    novo_limite = ler_valor_positivo(f"Novo limite para {conta['nome']} (atual R$ {conta['limite_cheque']}): ")
    if not novo_limite:
        return

    conta["limite_cheque"] = str(novo_limite)
    salvar_banco(dados)
    print(f"\n[OK] Limite de Cheque Especial de {conta['nome']} atualizado para R$ {novo_limite}!")


def admin_resetar_json():
    """Apaga todas as movimentações e volta o banco.json para o estado original."""
    confirmar = input("\nTem certeza que deseja resetar o banco.json? (s/n): ").strip().lower()
    if confirmar == "s":
        resetar_banco()
        print("\n[OK] O arquivo banco.json foi resetado para os dados originais!")
    else:
        print("\nOperação cancelada.")


def menu_admin():
    """Painel oculto exclusivo do Admin/Gestor."""
    while True:
        print("\n" + "*" * 64)
        print("   PAINEL SECRETO DO GESTOR / ADMIN")
        print("*" * 64)
        print("  1 - Listar todas as contas, saldos e dívidas")
        print("  2 - Desbloquear uma conta")
        print("  3 - Alterar senha / PIN de um cliente")
        print("  4 - Alterar limite de Cheque Especial de um cliente")
        print("  5 - Resetar banco.json (voltar ao padrão inicial)")
        print("  0 - Sair do modo Gestor")

        opcao = input("\nOpção do Gestor: ").strip()

        if opcao == "1":
            admin_listar_contas()
        elif opcao == "2":
            admin_desbloquear_conta()
        elif opcao == "3":
            admin_alterar_senha()
        elif opcao == "4":
            admin_alterar_limite()
        elif opcao == "5":
            admin_resetar_json()
        elif opcao == "0":
            print("\nSaindo do modo Gestor...")
            break
        else:
            print("\n[!] Opção inválida.")


# =============================================================================
# 4. TELA INICIAL DO APP (LOGIN COM CPF E SENHA)
# =============================================================================
def fazer_login():
    """Tela de login. Se digitar CPF 'admin' + senha do gestor, abre o painel escondido."""
    print("\n--- LOGIN ---")
    cpf_digitado = input("CPF: ").strip()
    senha = input("Senha: ").strip()

    # Acesso escondido para Admin/Gestor pelo mesmo campo de login
    if cpf_digitado.lower() == ADMIN_LOGIN and gerar_hash(senha) == ADMIN_SENHA_HASH:
        print("\n[ACESSO AUTORIZADO] Modo Gestor ativado!")
        menu_admin()
        return

    # Login normal de cliente (aceita CPF com ou sem pontos e traço)
    cpf = limpar_cpf(cpf_digitado)
    dados = carregar_banco()
    conta = buscar_por_cpf(dados, cpf)

    if conta and conta["senha_hash"] == gerar_hash(senha):
        print(f"\n[OK] Bem-vindo(a), {conta['nome']}!")
        menu_cliente(conta["numero_conta"])
    else:
        print("\n[ERRO] CPF ou senha incorretos.")


def iniciar_app():
    """Ponto de entrada do programa: abre o aplicativo na tela de login."""
    carregar_banco()

    while True:
        print("\n" + "=" * 64)
        print("                BEM-VINDO AO BANCO DIGITAL")
        print("=" * 64)
        print("  1 - Entrar (CPF e Senha)")
        print("  2 - Abrir Nova Conta")
        print("  0 - Fechar Aplicativo")

        opcao = input("\nEscolha uma opção: ").strip()

        if opcao == "1":
            fazer_login()
        elif opcao == "2":
            criar_conta()
        elif opcao == "0":
            print("\nObrigado por usar o Banco Digital. Até logo!")
            break
        else:
            print("\n[!] Opção inválida.")


if __name__ == "__main__":
    try:
        iniciar_app()
    except (KeyboardInterrupt, EOFError):
        print("\n\nPrograma encerrado.")
