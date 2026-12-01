import sys

# Evita que o Python crie a pasta __pycache__ ao rodar o projeto
sys.dont_write_bytecode = True

from fastapi.testclient import TestClient
from main import app, carregar_banco, criar_banco_inicial

cliente = TestClient(app)


def menu_terminal():
    """Interface de terminal com input() para testar o Banco Digital facilmente."""
    # Garante que o arquivo banco.json exista antes de começar
    carregar_banco()
    conta_logada = None

    while True:
        print("\n" + "=" * 55)
        print("   BANCO DIGITAL SIMPLES (Salvo em banco.json)")
        if conta_logada:
            # Atualiza o saldo da conta logada a cada volta do menu
            res = cliente.get(f"/contas/{conta_logada}")
            if res.status_code == 200:
                dados_conta = res.json()
                print(
                    f"   Cliente: {dados_conta['nome']} | "
                    f"Conta: {dados_conta['numero_conta']} | "
                    f"Saldo: R$ {dados_conta['saldo']}"
                )
        print("=" * 55)

        # MENU DESLOGADO
        if not conta_logada:
            print("  1 - Entrar na Conta da Alice (Conta: 1001 | PIN: 4826)")
            print("  2 - Entrar na Conta do Bruno (Conta: 2002 | PIN: 9371)")
            print("  3 - Login com CPF e Senha")
            print("  4 - Criar Nova Conta")
            print("  5 - Resetar banco.json para os valores originais")
            print("  0 - Sair")
            opcao = input("\nEscolha uma opção: ").strip()

            if opcao == "1":
                conta_logada = "1001"
                print("\n[OK] Logado como Alice Silva! (Use o PIN 4826 para enviar PIX)")

            elif opcao == "2":
                conta_logada = "2002"
                print("\n[OK] Logado como Bruno Costa! (Use o PIN 9371 para enviar PIX)")

            elif opcao == "3":
                cpf = input("Digite seu CPF (11 números): ").strip()
                senha = input("Digite sua senha: ").strip()
                res = cliente.post("/login", json={"cpf": cpf, "senha": senha})
                if res.status_code == 200:
                    dados = res.json()
                    conta_logada = dados["numero_conta"]
                    print(f"\n[OK] {dados['mensagem']}")
                else:
                    print(f"\n[ERRO] {res.json()['detail']}")

            elif opcao == "4":
                nome = input("Nome completo: ").strip()
                cpf = input("CPF (11 números): ").strip()
                senha = input("Crie uma senha (mínimo 4 caracteres): ").strip()
                pin = input("Crie um PIN de 4 números (ex: 1234): ").strip()

                res = cliente.post(
                    "/contas",
                    json={"nome": nome, "cpf": cpf, "senha": senha, "pin": pin},
                )
                if res.status_code == 201:
                    dados = res.json()
                    conta_logada = dados["numero_conta"]
                    print(f"\n[OK] {dados['mensagem']} Número da sua conta: {conta_logada}")
                else:
                    print(f"\n[ERRO] {res.json().get('detail')}")

            elif opcao == "5":
                criar_banco_inicial()
                print("\n[OK] Arquivo banco.json resetado para o estado inicial!")

            elif opcao == "0":
                print("\nSaindo do Banco Digital. Até mais!")
                break

        # MENU LOGADO
        else:
            print("  1 - Depositar Dinheiro")
            print("  2 - Enviar PIX para outra conta")
            print("  3 - Ver Extrato Completo")
            print("  4 - Trocar de Conta (Sair)")
            print("  0 - Fechar Programa")
            opcao = input("\nEscolha uma opção: ").strip()

            if opcao == "1":
                valor = input("Valor do depósito (ex: 200.00): ").strip()
                res = cliente.post(
                    "/depositar",
                    json={"numero_conta": conta_logada, "valor": valor},
                )
                if res.status_code == 200:
                    dados = res.json()
                    print(f"\n[OK] {dados['mensagem']} Novo saldo: R$ {dados['novo_saldo']}")
                else:
                    print(f"\n[ERRO] {res.json().get('detail')}")

            elif opcao == "2":
                banco = carregar_banco()
                print("\nContas cadastradas no banco.json:")
                for c in banco["contas"]:
                    print(f"  • Conta: {c['numero_conta']} - {c['nome']}")

                destino = input("\nDigite o número da conta de destino (ex: 2002): ").strip()
                valor = input("Valor do PIX (ex: 150.00): ").strip()
                pin = input("Digite seu PIN de 4 números: ").strip()

                res = cliente.post(
                    "/pix",
                    json={
                        "conta_origem": conta_logada,
                        "conta_destino": destino,
                        "valor": valor,
                        "pin": pin,
                    },
                )
                if res.status_code == 200:
                    dados = res.json()
                    print(f"\n[OK] {dados['mensagem']} Novo saldo: R$ {dados['novo_saldo']}")
                else:
                    print(f"\n[ERRO] {res.json().get('detail')}")

            elif opcao == "3":
                res = cliente.get(f"/contas/{conta_logada}")
                dados = res.json()
                print(f"\n--- EXTRATO DA CONTA {dados['numero_conta']} ({dados['nome']}) ---")
                print(f"Saldo Atual: R$ {dados['saldo']}")
                if not dados["extrato"]:
                    print("Nenhuma movimentação registrada ainda.")
                else:
                    for item in dados["extrato"]:
                        print(
                            f"  [{item['data']}] {item['tipo']:8} | "
                            f"De: {item['conta_origem']:4} -> Para: {item['conta_destino']:4} | "
                            f"R$ {item['valor']}"
                        )

            elif opcao == "4":
                conta_logada = None

            elif opcao == "0":
                print("\nSaindo do Banco Digital. Até mais!")
                break


if __name__ == "__main__":
    menu_terminal()
