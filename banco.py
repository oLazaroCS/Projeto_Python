import hashlib
import json
import os
import random
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN

# Garante que o banco.json fique sempre na mesma pasta do banco.py
PASTA_ATUAL = os.path.dirname(os.path.abspath(__file__))
ARQUIVO_BANCO = os.path.join(PASTA_ATUAL, "banco.json")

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
            },
            {
                "numero_conta": "2002",
                "nome": "Bruno Costa",
                "cpf": "99988877766",
                "senha_hash": gerar_hash("123456"),
                "pin_hash": gerar_hash("9371"),
                "tentativas_pin": 0,
                "bloqueada": False,
                "saldo": "800.00",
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


# =============================================================================
# 2. FUNÇÕES DO CLIENTE (CRIAR CONTA, DEPOSITAR, PIX E EXTRATO)
# =============================================================================
def criar_conta():
    """Cadastra um novo cliente e salva no banco.json."""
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

    # Gera um número de conta que ainda não exista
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
    }

    dados["contas"].append(nova_conta)
    salvar_banco(dados)
    print(f"\n[OK] Conta criada com sucesso! Seu número de conta é: {numero_conta}")
    print("     Agora você já pode entrar usando seu CPF e senha.")


def depositar(numero_conta):
    """Soma dinheiro ao saldo do cliente e grava no histórico do banco.json."""
    print("\n--- DEPOSITAR DINHEIRO ---")
    valor = ler_valor_positivo("Valor do depósito (ex: 200.00): ")
    if not valor:
        return

    dados = carregar_banco()
    conta = buscar_por_numero(dados, numero_conta)
    if not conta:
        print("\n[ERRO] Conta não encontrada.")
        return

    novo_saldo = formatar_dinheiro(Decimal(conta["saldo"]) + valor)
    conta["saldo"] = str(novo_saldo)

    dados["transacoes"].append(
        {
            "data": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
            "tipo": "DEPOSITO",
            "origem": "-",
            "destino": numero_conta,
            "valor": str(valor),
        }
    )
    salvar_banco(dados)
    print(f"\n[OK] Depósito de R$ {valor} concluído! Novo saldo: R$ {novo_saldo}")


def enviar_pix(numero_origem):
    """Envia PIX para outra conta. Exige PIN de 4 dígitos e bloqueia após 3 erros."""
    print("\n--- ENVIAR PIX ---")
    dados = carregar_banco()
    origem = buscar_por_numero(dados, numero_origem)
    if not origem:
        print("\n[ERRO] Conta de origem não encontrada.")
        return

    if origem["bloqueada"]:
        print("\n[BLOQUEADO] Sua conta está bloqueada por erro de PIN. Procure o Gestor!")
        return

    numero_destino = input("Número da conta de destino (ex: 2002): ").strip()
    if numero_destino == numero_origem:
        print("\n[ERRO] Você não pode fazer PIX para a sua própria conta.")
        return

    destino = buscar_por_numero(dados, numero_destino)
    if not destino:
        print("\n[ERRO] Conta de destino não encontrada.")
        return

    valor = ler_valor_positivo(f"Valor do PIX para {destino['nome']} (ex: 100.00): ")
    if not valor:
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

    saldo_origem = Decimal(origem["saldo"])
    if saldo_origem < valor:
        salvar_banco(dados)
        print(f"\n[ERRO] Saldo insuficiente! Seu saldo atual é R$ {saldo_origem}.")
        return

    # Debita da conta de origem e credita na conta de destino
    origem["saldo"] = str(formatar_dinheiro(saldo_origem - valor))
    destino["saldo"] = str(formatar_dinheiro(Decimal(destino["saldo"]) + valor))

    dados["transacoes"].append(
        {
            "data": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
            "tipo": "PIX",
            "origem": numero_origem,
            "destino": numero_destino,
            "valor": str(valor),
        }
    )
    salvar_banco(dados)
    print(f"\n[OK] PIX de R$ {valor} enviado para {destino['nome']}!")
    print(f"     Novo saldo: R$ {origem['saldo']}")


def ver_extrato(numero_conta):
    """Mostra o saldo atual e todas as transações feitas ou recebidas pela conta."""
    dados = carregar_banco()
    conta = buscar_por_numero(dados, numero_conta)
    if not conta:
        print("\n[ERRO] Conta não encontrada.")
        return

    print(f"\n--- EXTRATO DE {conta['nome'].upper()} (CONTA {numero_conta}) ---")
    print(f"Saldo atual: R$ {conta['saldo']}")
    print("-" * 58)

    encontrou = False
    for t in dados["transacoes"]:
        if t["origem"] == numero_conta or t["destino"] == numero_conta:
            sinal = "-" if t["origem"] == numero_conta else "+"
            print(f"[{t['data']}] {t['tipo']:8} | {sinal} R$ {t['valor']:>8} | De: {t['origem']} -> Para: {t['destino']}")
            encontrou = True

    if not encontrou:
        print("Nenhuma movimentação registrada ainda.")
    print("-" * 58)


def menu_cliente(numero_conta):
    """Menu exibido depois que o cliente faz login com sucesso."""
    while True:
        dados = carregar_banco()
        conta = buscar_por_numero(dados, numero_conta)
        if not conta:
            print("\n[AVISO] Sessão encerrada (conta não encontrada).")
            break

        status = "BLOQUEADA" if conta["bloqueada"] else "ATIVA"

        print("\n" + "=" * 58)
        print(f"  Olá, {conta['nome']} | Conta: {conta['numero_conta']} | Status: {status}")
        print(f"  Saldo Disponível: R$ {conta['saldo']}")
        print("=" * 58)
        print("  1 - Depositar Dinheiro")
        print("  2 - Enviar PIX")
        print("  3 - Ver Extrato")
        print("  0 - Sair da Conta (Logout)")

        opcao = input("\nEscolha uma opção: ").strip()

        if opcao == "1":
            depositar(numero_conta)
        elif opcao == "2":
            enviar_pix(numero_conta)
        elif opcao == "3":
            ver_extrato(numero_conta)
        elif opcao == "0":
            print("\nVocê saiu da sua conta.")
            break
        else:
            print("\n[!] Opção inválida.")


# =============================================================================
# 3. FUNÇÕES ESCONDIDAS DO ADMIN / GESTOR
# =============================================================================
def admin_listar_contas():
    """Mostra todas as contas cadastradas, seus saldos e se estão bloqueadas."""
    dados = carregar_banco()
    print("\n--- TODAS AS CONTAS DO SISTEMA ---")
    for c in dados["contas"]:
        status = "BLOQUEADA" if c["bloqueada"] else "ATIVA"
        print(
            f"  Conta: {c['numero_conta']} | Nome: {c['nome']:15} | "
            f"CPF: {c['cpf']} | Saldo: R$ {c['saldo']:>8} | Status: {status}"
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

    # Valida tudo primeiro antes de salvar qualquer alteração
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
        print("\n" + "*" * 58)
        print("   PAINEL SECRETO DO GESTOR / ADMIN")
        print("*" * 58)
        print("  1 - Listar todas as contas e status")
        print("  2 - Desbloquear uma conta")
        print("  3 - Alterar senha / PIN de um cliente")
        print("  4 - Resetar banco.json (voltar ao padrão inicial)")
        print("  0 - Sair do modo Gestor")

        opcao = input("\nOpção do Gestor: ").strip()

        if opcao == "1":
            admin_listar_contas()
        elif opcao == "2":
            admin_desbloquear_conta()
        elif opcao == "3":
            admin_alterar_senha()
        elif opcao == "4":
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
    carregar_banco()  # Garante que banco.json existe

    while True:
        print("\n" + "=" * 58)
        print("              BEM-VINDO AO BANCO DIGITAL")
        print("=" * 58)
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
