import hashlib
import json
import math
import os
import random
from datetime import datetime

# Caminho do arquivo json na mesma pasta do script
PASTA_ATUAL = os.path.dirname(os.path.abspath(__file__))
ARQUIVO_BANCO = os.path.join(PASTA_ATUAL, "banco.json")

LIMITE_EMPRESTIMO_MAX = 5000.00

# Login do gestor (oculto no menu principal)
ADMIN_LOGIN = "admin"
ADMIN_SENHA_HASH = hashlib.sha256("admin123".encode("utf-8")).hexdigest()


# --- Funcoes auxiliares e persistencia (JSON) ---

def gerar_hash(texto):
    # Criptografa senha ou PIN com SHA-256
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def limpar_cpf(cpf):
    return cpf.strip().replace(".", "").replace("-", "").replace(" ", "")


def formatar_dinheiro(valor):
    numero = float(valor)
    if not math.isfinite(numero):
        raise ValueError("Valor invalido")
    return round(numero, 2)


def formatar_percentual(taxa):
    pct = round(float(taxa) * 100, 2)
    return f"{int(pct)}%" if pct.is_integer() else f"{pct}%"


def criar_dicionario_conta(numero, nome, cpf, senha, pin, saldo=0.0, limite_cheque=200.0):
    return {
        "numero_conta": numero,
        "nome": nome,
        "cpf": cpf,
        "senha_hash": gerar_hash(senha),
        "pin_hash": gerar_hash(pin),
        "tentativas_pin": 0,
        "bloqueada": False,
        "saldo": formatar_dinheiro(saldo),
        "limite_cheque": formatar_dinheiro(limite_cheque),
        "cheque_usado": 0.00,
        "juros_cheque": 0.00,
        "emprestimo_devido": 0.00,
    }


def resumo_cheque(conta):
    disponivel = formatar_dinheiro(max(0.0, float(conta["limite_cheque"]) - float(conta["cheque_usado"])))
    divida = formatar_dinheiro(float(conta["cheque_usado"]) + float(conta["juros_cheque"]))
    return disponivel, divida


def salvar_banco(dados):
    with open(ARQUIVO_BANCO, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, indent=2, ensure_ascii=False)


def registrar_transacao(dados, tipo, origem, destino, valor, detalhe):
    dados["transacoes"].append({
        "data": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
        "tipo": tipo,
        "origem": origem,
        "destino": destino,
        "valor": f"{float(valor):.2f}",
        "detalhe": detalhe,
    })
    salvar_banco(dados)


def resetar_banco():
    # Cria o banco.json padrao com 2 contas de exemplo
    dados_iniciais = {
        "config": {
            "taxa_juros_cheque": 0.10,
            "taxa_juros_emprestimo": 0.10,
        },
        "contas": [
            criar_dicionario_conta("1001", "Alice Silva", "11122233344", "123456", "4826", saldo=2500.00, limite_cheque=1000.00),
            criar_dicionario_conta("2002", "Bruno Costa", "99988877766", "123456", "9371", saldo=100.00, limite_cheque=200.00),
        ],
        "transacoes": [],
    }
    salvar_banco(dados_iniciais)
    return dados_iniciais


def carregar_banco():
    if not os.path.exists(ARQUIVO_BANCO):
        return resetar_banco()
    try:
        with open(ARQUIVO_BANCO, "r", encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
            if "contas" not in dados or "transacoes" not in dados:
                return resetar_banco()

            dados.setdefault("config", {})
            for chave in ("taxa_juros_cheque", "taxa_juros_emprestimo"):
                dados["config"][chave] = float(dados["config"].get(chave, 0.10))

            campos_num = (("saldo", 0.0), ("limite_cheque", 200.0), ("cheque_usado", 0.0), ("juros_cheque", 0.0), ("emprestimo_devido", 0.0))
            for conta in dados["contas"]:
                for campo, padrao in campos_num:
                    conta[campo] = formatar_dinheiro(conta.get(campo, padrao))
            return dados
    except (json.JSONDecodeError, OSError, ValueError):
        print("\n[AVISO] banco.json estava vazio ou corrompido e foi restaurado.")
        return resetar_banco()


def buscar_por_numero(dados, numero_conta):
    for conta in dados["contas"]:
        if conta["numero_conta"] == numero_conta:
            return conta
    return None


def buscar_por_cpf(dados, cpf):
    for conta in dados["contas"]:
        if conta["cpf"] == cpf:
            return conta
    return None


def obter_conta(numero_conta, exigir_ativa=False):
    dados = carregar_banco()
    conta = buscar_por_numero(dados, numero_conta)
    if not conta:
        print("\n[ERRO] Conta não encontrada.")
        return None, None
    if exigir_ativa and conta["bloqueada"]:
        print("\n[BLOQUEADO] Sua conta está bloqueada por erro de PIN. Procure o Gestor!")
        return None, None
    return dados, conta


def ler_valor_positivo(mensagem):
    texto = input(mensagem).strip().replace(",", ".")
    try:
        valor = formatar_dinheiro(texto)
        if valor <= 0.0:
            print("\n[ERRO] O valor precisa ser maior que zero.")
            return None
        return valor
    except ValueError:
        print("\n[ERRO] Valor inválido! Digite apenas números (ex: 150.00).")
        return None


def verificar_pin(dados, conta):
    # Bloqueia a conta se errar o PIN 3 vezes seguidas
    pin = input("Digite seu PIN de 4 números para confirmar: ").strip()
    if conta["pin_hash"] != gerar_hash(pin):
        conta["tentativas_pin"] += 1
        if conta["tentativas_pin"] >= 3:
            conta["bloqueada"] = True
            salvar_banco(dados)
            print("\n[BLOQUEADO] Você errou o PIN 3 vezes! Conta bloqueada por segurança.")
        else:
            salvar_banco(dados)
            print(f"\n[ERRO] PIN incorreto! Você ainda tem {3 - conta['tentativas_pin']} tentativa(s).")
        return False

    conta["tentativas_pin"] = 0
    return True


def aplicar_entrada_dinheiro(conta, valor):
    # Quita primeiro juros e valor usado do cheque especial; o resto vai pro saldo
    restante = float(valor)
    total_abatido = 0.0

    for campo in ("juros_cheque", "cheque_usado"):
        devido = float(conta[campo])
        if devido > 0.0 and restante > 0.0:
            pago = min(restante, devido)
            conta[campo] = formatar_dinheiro(devido - pago)
            restante = formatar_dinheiro(restante - pago)
            total_abatido = formatar_dinheiro(total_abatido + pago)

    novo_saldo = formatar_dinheiro(float(conta["saldo"]) + restante)
    conta["saldo"] = novo_saldo
    return total_abatido, novo_saldo


def autorizar_saida_dinheiro(dados, conta, valor):
    # Usado no saque e no PIX: valida limite, cheque especial e PIN
    saldo_atual = float(conta["saldo"])
    cheque_disp, _ = resumo_cheque(conta)
    total_disponivel = formatar_dinheiro(saldo_atual + cheque_disp)

    if valor > total_disponivel:
        print(f"\n[ERRO] Limite insuficiente! Seu total disponível (Saldo + Cheque Especial) é R$ {total_disponivel:.2f}.")
        return False, 0.0, 0.0

    taxa_cheque = float(dados["config"]["taxa_juros_cheque"])
    valor_do_cheque = formatar_dinheiro(valor - saldo_atual) if valor > saldo_atual else 0.0
    juros_cobrados = formatar_dinheiro(valor_do_cheque * taxa_cheque) if valor_do_cheque > 0.0 else 0.0

    if valor_do_cheque > 0.0:
        print("\n[AVISO DE CHEQUE ESPECIAL]")
        print(f"  - Do seu saldo será usado                    : R$ {saldo_atual:.2f}")
        print(f"  - Do Cheque Especial será usado              : R$ {valor_do_cheque:.2f}")
        print(f"  - Juros ({formatar_percentual(taxa_cheque)} apenas nos R$ {valor_do_cheque:.2f}) : R$ {juros_cobrados:.2f}")
        print(f"  - Nova dívida gerada nesta operação          : R$ {valor_do_cheque + juros_cobrados:.2f}")
        if input("\nDeseja continuar usando o Cheque Especial? (s/n): ").strip().lower() != "s":
            print("\nOperação cancelada.")
            return False, 0.0, 0.0

    if not verificar_pin(dados, conta):
        return False, 0.0, 0.0

    if valor_do_cheque > 0.0:
        conta["saldo"] = 0.0
        conta["cheque_usado"] = formatar_dinheiro(float(conta["cheque_usado"]) + valor_do_cheque)
        conta["juros_cheque"] = formatar_dinheiro(float(conta["juros_cheque"]) + juros_cobrados)
    else:
        conta["saldo"] = formatar_dinheiro(saldo_atual - valor)

    return True, valor_do_cheque, juros_cobrados


# --- Operacoes do cliente ---

def criar_conta():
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

    pin = input("Crie um PIN de 4 números para autorizar saques e PIX (ex: 2580): ").strip()
    if len(pin) != 4 or not pin.isdigit():
        print("\n[ERRO] O PIN deve ter exatamente 4 números.")
        return

    numero_conta = str(random.randint(3000, 9999))
    while buscar_por_numero(dados, numero_conta):
        numero_conta = str(random.randint(3000, 9999))

    dados["contas"].append(criar_dicionario_conta(numero_conta, nome, cpf, senha, pin))
    salvar_banco(dados)
    print(f"\n[OK] Conta criada com sucesso! Seu número de conta é: {numero_conta}")
    print("     Você ganhou R$ 200.00 de limite no Cheque Especial!")


def depositar(numero_conta):
    print("\n--- DEPOSITAR DINHEIRO ---")
    valor = ler_valor_positivo("Valor do depósito (ex: 200.00): ")
    if not valor:
        return

    dados, conta = obter_conta(numero_conta)
    if not conta:
        return

    abatido, novo_saldo = aplicar_entrada_dinheiro(conta, valor)
    detalhe = f"Quitou R$ {abatido:.2f} do cheque especial" if abatido > 0 else "Depósito em conta"
    registrar_transacao(dados, "DEPOSITO", "-", numero_conta, valor, detalhe)

    print(f"\n[OK] Depósito de R$ {valor:.2f} concluído!")
    if abatido > 0.0:
        _, divida_restante = resumo_cheque(conta)
        print(f"     Abatido automaticamente do Cheque Especial: R$ {abatido:.2f}")
        print(f"     Dívida restante no Cheque Especial: R$ {divida_restante:.2f}")
    print(f"     Novo saldo em conta: R$ {novo_saldo:.2f}")


def sacar(numero_conta):
    print("\n--- SACAR DINHEIRO ---")
    dados, conta = obter_conta(numero_conta, exigir_ativa=True)
    if not conta:
        return

    cheque_disp, _ = resumo_cheque(conta)
    print(f"Saldo: R$ {conta['saldo']:.2f} | Cheque Especial disponível: R$ {cheque_disp:.2f} | Total: R$ {conta['saldo'] + cheque_disp:.2f}")

    valor = ler_valor_positivo("\nValor do saque (ex: 100.00): ")
    if not valor:
        return

    ok, valor_cheque, juros = autorizar_saida_dinheiro(dados, conta, valor)
    if not ok:
        return

    detalhe = f"Saque usando R$ {valor_cheque:.2f} do cheque especial (+ R$ {juros:.2f} juros)" if valor_cheque > 0.0 else "Saque em dinheiro"
    registrar_transacao(dados, "SAQUE", numero_conta, "CAIXA", valor, detalhe)

    print(f"\n[OK] Saque de R$ {valor:.2f} realizado! Retire seu dinheiro no caixa.")
    print(f"     Saldo atual: R$ {conta['saldo']:.2f}")
    if valor_cheque > 0.0:
        _, divida_total = resumo_cheque(conta)
        print(f"     Dívida total do Cheque Especial: R$ {divida_total:.2f}")


def enviar_pix(numero_origem):
    print("\n--- ENVIAR PIX ---")
    dados, origem = obter_conta(numero_origem, exigir_ativa=True)
    if not origem:
        return

    cheque_disp, _ = resumo_cheque(origem)
    print(f"Saldo: R$ {origem['saldo']:.2f} | Cheque Especial disponível: R$ {cheque_disp:.2f} | Total: R$ {origem['saldo'] + cheque_disp:.2f}")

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

    ok, valor_cheque, juros = autorizar_saida_dinheiro(dados, origem, valor)
    if not ok:
        return

    # Credita na conta de destino
    aplicar_entrada_dinheiro(destino, valor)
    detalhe = f"Usou R$ {valor_cheque:.2f} do cheque especial (+ R$ {juros:.2f} juros)" if valor_cheque > 0.0 else "PIX usando apenas saldo"
    registrar_transacao(dados, "PIX", numero_origem, numero_destino, valor, detalhe)

    print(f"\n[OK] PIX de R$ {valor:.2f} enviado para {destino['nome']}!")
    print(f"     Saldo atual: R$ {origem['saldo']:.2f}")
    if valor_cheque > 0.0:
        _, divida_total = resumo_cheque(origem)
        print(f"     Dívida total do Cheque Especial: R$ {divida_total:.2f} (Usado: R$ {origem['cheque_usado']:.2f} + Juros: R$ {origem['juros_cheque']:.2f})")


def menu_emprestimo(numero_conta):
    dados, conta = obter_conta(numero_conta)
    if not conta or not dados:
        return

    taxa_empr = float(dados["config"]["taxa_juros_emprestimo"])
    taxa_cheque = float(dados["config"]["taxa_juros_cheque"])
    _, divida_cheque = resumo_cheque(conta)
    emprestimo_devido = float(conta["emprestimo_devido"])

    print("\n--- CRÉDITO E EMPRÉSTIMO ---")
    print(f"  Cheque Especial ({formatar_percentual(taxa_cheque)} juros): Limite R$ {conta['limite_cheque']:.2f} | Dívida: R$ {divida_cheque:.2f}")
    print(f"  Empréstimo Pessoal ({formatar_percentual(taxa_empr)} juros): Em aberto R$ {emprestimo_devido:.2f}")
    print(f"\n  1 - Solicitar Empréstimo Pessoal ({formatar_percentual(taxa_empr)} de juros)")
    print("  2 - Pagar Empréstimo Pessoal usando o saldo")
    print("  0 - Voltar")

    op = input("\nEscolha uma opção: ").strip()

    if op == "1":
        if conta["bloqueada"]:
            print("\n[BLOQUEADO] Conta bloqueada não pode contratar empréstimo.")
            return
        valor = ler_valor_positivo(f"Quanto deseja pegar emprestado? (máx R$ {LIMITE_EMPRESTIMO_MAX:.2f}): ")
        if not valor:
            return
        if valor > LIMITE_EMPRESTIMO_MAX:
            print(f"\n[ERRO] O valor máximo por empréstimo é R$ {LIMITE_EMPRESTIMO_MAX:.2f}.")
            return

        juros = formatar_dinheiro(valor * taxa_empr)
        total_a_pagar = formatar_dinheiro(valor + juros)
        print(f"\nResumo: Você recebe R$ {valor:.2f} agora e paga R$ {total_a_pagar:.2f} (juros de {formatar_percentual(taxa_empr)} = R$ {juros:.2f}).")
        if input("Confirmar contratação? (s/n): ").strip().lower() != "s":
            print("\nEmpréstimo cancelado.")
            return

        aplicar_entrada_dinheiro(conta, valor)
        conta["emprestimo_devido"] = formatar_dinheiro(emprestimo_devido + total_a_pagar)
        registrar_transacao(dados, "EMPRESTIMO", "BANCO", numero_conta, valor, f"Total a pagar ({formatar_percentual(taxa_empr)} juros): R$ {total_a_pagar:.2f}")
        print(f"\n[OK] Empréstimo de R$ {valor:.2f} liberado na sua conta!")
        print(f"     Novo saldo: R$ {conta['saldo']:.2f} | Total de empréstimo devido: R$ {conta['emprestimo_devido']:.2f}")

    elif op == "2":
        if emprestimo_devido <= 0.0:
            print("\nVocê não possui empréstimo em aberto!")
            return
        valor = ler_valor_positivo(f"Quanto deseja pagar da dívida (R$ {emprestimo_devido:.2f})? ")
        if not valor:
            return

        saldo_atual = float(conta["saldo"])
        valor_pagamento = min(valor, emprestimo_devido)
        if saldo_atual < valor_pagamento:
            print(f"\n[ERRO] Saldo insuficiente! Seu saldo atual é R$ {saldo_atual:.2f}.")
            return

        conta["saldo"] = formatar_dinheiro(saldo_atual - valor_pagamento)
        conta["emprestimo_devido"] = formatar_dinheiro(emprestimo_devido - valor_pagamento)
        registrar_transacao(dados, "PAG_EMPR", numero_conta, "BANCO", valor_pagamento, f"Restante do empréstimo: R$ {conta['emprestimo_devido']:.2f}")
        print(f"\n[OK] Pagamento de R$ {valor_pagamento:.2f} realizado!")
        print(f"     Novo saldo: R$ {conta['saldo']:.2f} | Empréstimo restante: R$ {conta['emprestimo_devido']:.2f}")


def ver_extrato(numero_conta):
    dados, conta = obter_conta(numero_conta)
    if not conta or not dados:
        return

    _, divida_cheque = resumo_cheque(conta)
    print(f"\n--- EXTRATO DE {conta['nome'].upper()} (CONTA {numero_conta}) ---")
    print(f"Saldo atual         : R$ {conta['saldo']:.2f}")
    print(f"Cheque Especial     : Limite R$ {conta['limite_cheque']:.2f} | Dívida: R$ {divida_cheque:.2f} (Usado R$ {conta['cheque_usado']:.2f} + Juros R$ {conta['juros_cheque']:.2f})")
    print(f"Empréstimo em aberto: R$ {conta['emprestimo_devido']:.2f}")
    print("-" * 76)

    txs = [t for t in dados["transacoes"] if t["origem"] == numero_conta or t["destino"] == numero_conta]
    if not txs:
        print("Nenhuma movimentação registrada ainda.")
    for t in txs:
        sinal = "-" if t["origem"] == numero_conta else "+"
        detalhe = f" | {t['detalhe']}" if t.get("detalhe") else ""
        print(f"[{t['data']}] {t['tipo']:10} | {sinal} R$ {float(t['valor']):>8.2f}{detalhe}")
    print("-" * 76)


def menu_cliente(numero_conta):
    acoes = {"1": depositar, "2": sacar, "3": enviar_pix, "4": ver_extrato, "5": menu_emprestimo}
    while True:
        dados, conta = obter_conta(numero_conta)
        if not conta:
            print("\n[AVISO] Sessão encerrada (conta não encontrada).")
            break

        status = "BLOQUEADA" if conta["bloqueada"] else "ATIVA"
        cheque_disp, divida_cheque = resumo_cheque(conta)

        print("\n" + "=" * 66)
        print(f"  Olá, {conta['nome']} | Conta: {conta['numero_conta']} | Status: {status}")
        print(f"  Saldo: R$ {conta['saldo']:.2f} | Cheque Especial Disp.: R$ {cheque_disp:.2f}")
        if divida_cheque > 0.0 or conta["emprestimo_devido"] > 0.0:
            print(f"  Dívidas -> Cheque Especial: R$ {divida_cheque:.2f} | Empréstimo: R$ {conta['emprestimo_devido']:.2f}")
        print("=" * 66)
        print("  1 - Depositar Dinheiro")
        print("  2 - Sacar Dinheiro")
        print("  3 - Enviar PIX (usa saldo + cheque especial se precisar)")
        print("  4 - Ver Extrato")
        print("  5 - Crédito e Empréstimo Pessoal")
        print("  0 - Sair da Conta (Logout)")

        opcao = input("\nEscolha uma opção: ").strip()
        if opcao == "0":
            print("\nVocê saiu da sua conta.")
            break
        elif opcao in acoes:
            acoes[opcao](numero_conta)
        else:
            print("\n[!] Opção inválida.")


# --- Painel do gestor (admin) ---

def admin_listar_contas():
    dados = carregar_banco()
    cfg = dados["config"]
    print("\n--- CONFIGURAÇÕES DE JUROS DO BANCO ---")
    print(f"  Taxa Cheque Especial : {formatar_percentual(cfg['taxa_juros_cheque'])}")
    print(f"  Taxa Empréstimo      : {formatar_percentual(cfg['taxa_juros_emprestimo'])}")
    print("\n--- TODAS AS CONTAS DO SISTEMA ---")
    for c in dados["contas"]:
        status = "BLOQUEADA" if c["bloqueada"] else "ATIVA"
        _, div_cheque = resumo_cheque(c)
        print(
            f"  Conta: {c['numero_conta']} | Nome: {c['nome']:12} | Saldo: R$ {c['saldo']:>8.2f} | "
            f"Cheque Lim: R$ {c['limite_cheque']:>7.2f} (Dív: R$ {div_cheque:.2f}) | "
            f"Empr: R$ {c['emprestimo_devido']:.2f} | {status}"
        )


def admin_selecionar_conta(mensagem):
    admin_listar_contas()
    return obter_conta(input(mensagem).strip())


def admin_desbloquear_conta():
    dados, conta = admin_selecionar_conta("\nDigite o número da conta para desbloquear: ")
    if not conta:
        return
    conta["bloqueada"] = False
    conta["tentativas_pin"] = 0
    salvar_banco(dados)
    print(f"\n[OK] Conta {conta['numero_conta']} ({conta['nome']}) foi DESBLOQUEADA com sucesso!")


def admin_alterar_senha():
    dados, conta = admin_selecionar_conta("\nDigite o número da conta para alterar credenciais: ")
    if not conta:
        return

    print(f"\nAlterando dados de: {conta['nome']} (Conta {conta['numero_conta']})")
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
    dados, conta = admin_selecionar_conta("\nDigite o número da conta para alterar o limite de Cheque Especial: ")
    if not conta:
        return

    novo_limite = ler_valor_positivo(f"Novo limite para {conta['nome']} (atual R$ {conta['limite_cheque']:.2f}): ")
    if not novo_limite:
        return

    conta["limite_cheque"] = novo_limite
    salvar_banco(dados)
    print(f"\n[OK] Limite de Cheque Especial de {conta['nome']} atualizado para R$ {novo_limite:.2f}!")


def admin_alterar_juros():
    dados = carregar_banco()
    cfg = dados["config"]

    print("\n--- ALTERAR TAXAS DE JUROS ---")
    print(f"  Taxa atual do Cheque Especial: {formatar_percentual(cfg['taxa_juros_cheque'])}")
    print(f"  Taxa atual do Empréstimo     : {formatar_percentual(cfg['taxa_juros_emprestimo'])}")

    novos = {}
    try:
        for rotulo, chave, ex in [("Cheque Especial", "taxa_juros_cheque", "15"), ("Empréstimo", "taxa_juros_emprestimo", "8")]:
            txt = input(f"Nova taxa do {rotulo} em % (ex: {ex} para {ex}%, ou Enter para manter): ").strip().replace(",", ".")
            if txt:
                pct = float(txt)
                if not math.isfinite(pct) or pct < 0 or pct > 100:
                    print("\n[ERRO] Digite uma porcentagem entre 0 e 100. Nenhuma alteração foi salva.")
                    return
                novos[chave] = round(pct / 100, 4)
    except ValueError:
        print("\n[ERRO] Valor inválido! Digite apenas números (ex: 12 ou 5.5).")
        return

    if not novos:
        print("\nNenhuma alteração foi feita.")
        return

    cfg.update(novos)
    salvar_banco(dados)
    print("\n[OK] Taxas de juros atualizadas no banco.json!")
    print(f"     Cheque Especial: {formatar_percentual(cfg['taxa_juros_cheque'])} | Empréstimo: {formatar_percentual(cfg['taxa_juros_emprestimo'])}")


def admin_resetar_json():
    if input("\nTem certeza que deseja resetar o banco.json? (s/n): ").strip().lower() == "s":
        resetar_banco()
        print("\n[OK] O arquivo banco.json foi resetado para os dados originais!")
    else:
        print("\nOperação cancelada.")


def menu_admin():
    acoes = {
        "1": admin_listar_contas, "2": admin_desbloquear_conta, "3": admin_alterar_senha,
        "4": admin_alterar_limite, "5": admin_alterar_juros, "6": admin_resetar_json,
    }
    while True:
        print("\n" + "*" * 66)
        print("   PAINEL SECRETO DO GESTOR / ADMIN")
        print("*" * 66)
        print("  1 - Listar contas, saldos, dívidas e taxas de juros")
        print("  2 - Desbloquear uma conta")
        print("  3 - Alterar senha / PIN de um cliente")
        print("  4 - Alterar limite de Cheque Especial de um cliente")
        print("  5 - Alterar taxas de juros (Cheque Especial / Empréstimo)")
        print("  6 - Resetar banco.json (voltar ao padrão inicial)")
        print("  0 - Sair do modo Gestor")

        opcao = input("\nOpção do Gestor: ").strip()
        if opcao == "0":
            print("\nSaindo do modo Gestor...")
            break
        elif opcao in acoes:
            acoes[opcao]()
        else:
            print("\n[!] Opção inválida.")


# --- Login e inicio do programa ---

def fazer_login():
    print("\n--- LOGIN ---")
    cpf_digitado = input("CPF: ").strip()
    senha = input("Senha: ").strip()

    # Acesso do gestor pelo mesmo campo de login
    if cpf_digitado.lower() == ADMIN_LOGIN and gerar_hash(senha) == ADMIN_SENHA_HASH:
        print("\n[ACESSO AUTORIZADO] Modo Gestor ativado!")
        menu_admin()
        return

    dados = carregar_banco()
    conta = buscar_por_cpf(dados, limpar_cpf(cpf_digitado))
    if conta and conta["senha_hash"] == gerar_hash(senha):
        print(f"\n[OK] Bem-vindo(a), {conta['nome']}!")
        menu_cliente(conta["numero_conta"])
    else:
        print("\n[ERRO] CPF ou senha incorretos.")


def iniciar_app():
    carregar_banco()
    acoes = {"1": fazer_login, "2": criar_conta}
    while True:
        print("\n" + "=" * 66)
        print("                 BEM-VINDO AO BANCO DIGITAL")
        print("=" * 66)
        print("  1 - Entrar (CPF e Senha)")
        print("  2 - Abrir Nova Conta")
        print("  0 - Fechar Aplicativo")

        opcao = input("\nEscolha uma opção: ").strip()
        if opcao == "0":
            print("\nObrigado por usar o Banco Digital. Até logo!")
            break
        elif opcao in acoes:
            acoes[opcao]()
        else:
            print("\n[!] Opção inválida.")


if __name__ == "__main__":
    try:
        iniciar_app()
    except (KeyboardInterrupt, EOFError):
        print("\n\nPrograma encerrado.")
