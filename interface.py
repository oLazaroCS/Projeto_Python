import os
import random
import sys
import tkinter as tk
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN
from tkinter import ttk

# Evita criar a pasta __pycache__ e garante que o "import banco" funcione de qualquer pasta
sys.dont_write_bytecode = True
PASTA_PROJETO = os.path.dirname(os.path.abspath(__file__))
if PASTA_PROJETO not in sys.path:
    sys.path.insert(0, PASTA_PROJETO)

# Importa as regras, criptografia e leitura/escrita do banco.json direto do banco.py
import banco  # noqa: E402


class BancoInterface:
    """
    Interface gráfica do Banco Digital em Python puro (Tkinter).
    Todas as telas e todos os avisos/confirmações usam visual moderno próprio,
    sem nenhuma caixinha cinza padrão do Windows.
    """

    def __init__(self, janela: tk.Tk):
        self.janela = janela
        self.janela.title("Banco Digital")
        self.janela.geometry("580x640")
        self.janela.configure(bg="#f3f4f6")
        self.janela.resizable(False, False)

        # Configura estilo limpo para as tabelas (Extrato e Lista do Gestor)
        estilo = ttk.Style()
        estilo.theme_use("clam")
        estilo.configure("Treeview", font=("Segoe UI", 9), rowheight=28, background="white", fieldbackground="white")
        estilo.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"), background="#e5e7eb", foreground="#111827")

        banco.carregar_banco()      # Garante que banco.json existe
        self.conta_atual: str = ""  # Guarda o número da conta logada no momento
        self.mostrar_login()

    # =========================================================================
    # 0. BLOCOS REUTILIZÁVEIS (AVISOS BONITOS, CABEÇALHO E FORMULÁRIO PADRÃO)
    # =========================================================================
    def limpar_tela(self):
        """Apaga os elementos da tela atual para desenhar a próxima tela."""
        for item in self.janela.winfo_children():
            item.destroy()

    def criar_cabecalho(self, titulo: str, subtitulo: str, cor: str = "#4c1d95"):
        """Desenha a barra colorida no topo da janela."""
        topo = tk.Frame(self.janela, bg=cor, pady=18)
        topo.pack(fill="x")
        tk.Label(topo, text=titulo, bg=cor, fg="white", font=("Segoe UI", 16, "bold")).pack()
        tk.Label(topo, text=subtitulo, bg=cor, fg="#e5e7eb", font=("Segoe UI", 10)).pack(pady=(3, 0))

    def mostrar_aviso(self, titulo: str, texto: str, tipo: str = "info", confirmar: bool = False) -> bool:
        """
        Exibe um cartão de aviso moderno DENTRO da própria janela do banco.
        Por ficar dentro da janela (sem abrir outra janela separada), nunca abre atrás
        de outros programas nem trava os botões no Windows.
        """
        cores = {
            "sucesso": ("#16a34a", "✓"),
            "erro": ("#dc2626", "✕"),
            "aviso": ("#d97706", "!"),
            "info": ("#6d28d9", "i"),
        }
        cor, icone = cores.get(tipo, cores["info"])
        resposta = tk.BooleanVar(master=self.janela, value=False)
        encerrado = tk.BooleanVar(master=self.janela, value=False)

        # Camada que cobre a janela inteira enquanto o aviso está aberto
        fundo = tk.Frame(self.janela, bg="#cbd5e1")
        fundo.place(relx=0, rely=0, relwidth=1, relheight=1)
        fundo.lift()

        # Cartão centralizado com borda colorida
        borda = tk.Frame(fundo, bg=cor, padx=2, pady=2)
        borda.place(relx=0.5, rely=0.5, anchor="center", width=450)

        caixa = tk.Frame(borda, bg="white")
        caixa.pack(fill="both", expand=True)

        # Topo colorido do cartão com ícone e título
        barra = tk.Frame(caixa, bg=cor, padx=18, pady=12)
        barra.pack(fill="x")
        tk.Label(barra, text=f"{icone}  {titulo}", bg=cor, fg="white", font=("Segoe UI", 12, "bold")).pack(anchor="w")

        # Corpo da mensagem bem espaçado
        corpo = tk.Frame(caixa, bg="white", padx=22, pady=18)
        corpo.pack(fill="both", expand=True)
        tk.Label(
            corpo, text=texto, bg="white", fg="#1f2937",
            font=("Segoe UI", 10), justify="left", wraplength=395,
        ).pack(anchor="w")

        # Rodapé com botões modernos
        rodape = tk.Frame(caixa, bg="#f9fafb", padx=18, pady=12)
        rodape.pack(fill="x")

        def fechar(valor: bool):
            resposta.set(valor)
            encerrado.set(True)

        if confirmar:
            btn_ok = tk.Button(
                rodape, text="Confirmar", command=lambda: fechar(True),
                bg=cor, fg="white", font=("Segoe UI", 10, "bold"), relief="flat", padx=18, pady=7, cursor="hand2"
            )
            btn_ok.pack(side="right")
            tk.Button(
                rodape, text="Cancelar", command=lambda: fechar(False),
                bg="#e5e7eb", fg="#111827", font=("Segoe UI", 10), relief="flat", padx=16, pady=7, cursor="hand2"
            ).pack(side="right", padx=(0, 8))
        else:
            btn_ok = tk.Button(
                rodape, text="Entendi", command=lambda: fechar(True),
                bg=cor, fg="white", font=("Segoe UI", 10, "bold"), relief="flat", padx=22, pady=7, cursor="hand2"
            )
            btn_ok.pack(side="right")

        btn_ok.focus_set()

        # Aguarda o usuário clicar em um botão sem travar a janela
        try:
            self.janela.wait_variable(encerrado)
            if fundo.winfo_exists():
                fundo.destroy()
            return bool(resposta.get())
        except tk.TclError:
            return False

    def mostrar_formulario(self, titulo, subtitulo, cor, campos, texto_btn, ao_salvar, ao_voltar, dica=""):
        """
        Desenha uma tela de formulário padronizada dentro da janela principal.
        Cada item de 'campos' é: (texto_do_rotulo, nome_chave, esconder_com_asterisco).
        """
        self.limpar_tela()
        self.criar_cabecalho(titulo, subtitulo, cor=cor)

        cartao = tk.Frame(self.janela, bg="white", padx=28, pady=24, bd=1, relief="solid")
        cartao.pack(padx=36, pady=26, fill="x")

        if dica:
            tk.Label(cartao, text=dica, bg="#f9fafb", fg="#374151", font=("Segoe UI", 9), padx=10, pady=8, justify="left", wraplength=440).pack(fill="x", pady=(0, 14))

        entradas = {}
        primeiro_campo = None
        for rotulo, chave, oculto in campos:
            tk.Label(cartao, text=rotulo, bg="white", fg="#111827", font=("Segoe UI", 10, "bold")).pack(anchor="w")
            ent = tk.Entry(cartao, font=("Segoe UI", 11), show="*" if oculto else "", bd=1, relief="solid")
            ent.pack(fill="x", pady=(3, 12), ipady=5)
            entradas[chave] = ent
            if primeiro_campo is None:
                primeiro_campo = ent

        if primeiro_campo:
            primeiro_campo.focus()

        def confirmar(_evento=None):
            valores = {chave: ent.get().strip() for chave, ent in entradas.items()}
            ao_salvar(valores)
            return "break"

        if entradas:
            list(entradas.values())[-1].bind("<Return>", confirmar)

        tk.Button(
            cartao, text=texto_btn, command=confirmar,
            bg=cor, fg="white", font=("Segoe UI", 11, "bold"), relief="flat", pady=9, cursor="hand2"
        ).pack(fill="x", pady=(6, 0))

        tk.Button(
            cartao, text="Voltar", command=ao_voltar,
            bg="#e5e7eb", fg="#111827", font=("Segoe UI", 10), relief="flat", pady=7, cursor="hand2"
        ).pack(fill="x", pady=(8, 0))

    def converter_valor(self, texto: str):
        """Converte texto em Decimal positivo (2 casas decimais) ou exibe aviso de erro."""
        try:
            valor = banco.formatar_dinheiro(texto.replace(",", "."))
            if valor <= Decimal("0.00"):
                self.mostrar_aviso("Valor Inválido", "Digite um valor maior que zero.", "erro")
                return None
            return valor
        except InvalidOperation:
            self.mostrar_aviso("Valor Inválido", "Digite apenas números válidos (ex: 150.00).", "erro")
            return None

    def autorizar_saida(self, dados: dict, conta: dict, valor: Decimal, pin: str):
        """
        Regra compartilhada entre SAQUE e PIX:
        1. Valida Saldo + Cheque Especial disponível.
        2. Valida o PIN (bloqueia a conta após 3 erros seguidos).
        3. Se passar do saldo, calcula juros APENAS sobre o que faltou do Cheque Especial e pede confirmação.
        """
        saldo = Decimal(conta["saldo"])
        cheque_usado = Decimal(conta["cheque_usado"])
        cheque_disp = banco.formatar_dinheiro(max(Decimal("0.00"), Decimal(conta["limite_cheque"]) - cheque_usado))
        total_disp = banco.formatar_dinheiro(saldo + cheque_disp)

        if valor > total_disp:
            self.mostrar_aviso("Limite Insuficiente", f"Seu total disponível (Saldo + Cheque Especial) é R$ {total_disp}.", "erro")
            return False, Decimal("0.00"), Decimal("0.00")

        if conta["pin_hash"] != banco.gerar_hash(pin):
            conta["tentativas_pin"] += 1
            if conta["tentativas_pin"] >= 3:
                conta["bloqueada"] = True
                banco.salvar_banco(dados)
                self.mostrar_aviso("Conta Bloqueada", "Você errou o PIN 3 vezes seguidas.\nSua conta foi bloqueada por segurança.", "erro")
            else:
                restantes = 3 - conta["tentativas_pin"]
                banco.salvar_banco(dados)
                self.mostrar_aviso("PIN Incorreto", f"O PIN digitado está errado.\nTentativas restantes: {restantes}", "aviso")
            return False, Decimal("0.00"), Decimal("0.00")

        conta["tentativas_pin"] = 0

        taxa_cheque = Decimal(dados["config"]["taxa_juros_cheque"])
        valor_cheque = Decimal("0.00")
        juros = Decimal("0.00")

        if valor > saldo:
            valor_cheque = banco.formatar_dinheiro(valor - saldo)
            juros = banco.formatar_dinheiro(valor_cheque * taxa_cheque)
            taxa_txt = banco.formatar_percentual(taxa_cheque)

            resumo_cheque = (
                f"Seu saldo (R$ {saldo}) não cobre o valor de R$ {valor}.\n\n"
                f"• Do Saldo será usado:  R$ {saldo}\n"
                f"• Do Cheque Especial:  R$ {valor_cheque}\n"
                f"• Juros ({taxa_txt} apenas nos R$ {valor_cheque}):  R$ {juros}\n"
                f"• Nova dívida gerada:  R$ {banco.formatar_dinheiro(valor_cheque + juros)}\n\n"
                "Deseja continuar usando o Cheque Especial?"
            )
            if not self.mostrar_aviso("Confirmar Cheque Especial", resumo_cheque, "aviso", confirmar=True):
                return False, Decimal("0.00"), Decimal("0.00")

            conta["saldo"] = "0.00"
            conta["cheque_usado"] = str(banco.formatar_dinheiro(cheque_usado + valor_cheque))
            conta["juros_cheque"] = str(banco.formatar_dinheiro(Decimal(conta["juros_cheque"]) + juros))
        else:
            conta["saldo"] = str(banco.formatar_dinheiro(saldo - valor))

        return True, valor_cheque, juros

    # =========================================================================
    # 1. TELA DE LOGIN E ABERTURA DE CONTA
    # =========================================================================
    def mostrar_login(self):
        """Tela inicial com CPF e Senha (acesso oculto do Gestor: admin / admin123)."""
        self.limpar_tela()
        self.conta_atual = ""
        self.criar_cabecalho("BANCO DIGITAL", "Acesse sua conta com CPF e senha")

        cartao = tk.Frame(self.janela, bg="white", padx=30, pady=30, bd=1, relief="solid")
        cartao.pack(padx=45, pady=45, fill="x")

        tk.Label(cartao, text="CPF:", bg="white", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        entrada_cpf = tk.Entry(cartao, font=("Segoe UI", 12), bd=1, relief="solid")
        entrada_cpf.pack(fill="x", pady=(4, 14), ipady=5)
        entrada_cpf.focus()

        tk.Label(cartao, text="Senha:", bg="white", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        entrada_senha = tk.Entry(cartao, font=("Segoe UI", 12), show="*", bd=1, relief="solid")
        entrada_senha.pack(fill="x", pady=(4, 20), ipady=5)

        def tentar_login(_evento=None):
            cpf_txt = entrada_cpf.get().strip()
            senha_txt = entrada_senha.get().strip()

            if cpf_txt.lower() == banco.ADMIN_LOGIN and banco.gerar_hash(senha_txt) == banco.ADMIN_SENHA_HASH:
                self.mostrar_painel_admin()
                return "break"

            dados = banco.carregar_banco()
            conta = banco.buscar_por_cpf(dados, banco.limpar_cpf(cpf_txt))
            if conta and conta["senha_hash"] == banco.gerar_hash(senha_txt):
                self.conta_atual = conta["numero_conta"]
                self.mostrar_painel_cliente()
                return "break"

            self.mostrar_aviso("Acesso Negado", "CPF ou senha incorretos.\nVerifique os dados e tente novamente.", "erro")
            return "break"

        entrada_senha.bind("<Return>", tentar_login)

        tk.Button(
            cartao, text="Entrar", command=tentar_login,
            bg="#6d28d9", fg="white", font=("Segoe UI", 11, "bold"), relief="flat", pady=9, cursor="hand2"
        ).pack(fill="x")

        tk.Button(
            cartao, text="Abrir Nova Conta", command=self.mostrar_cadastro,
            bg="#e5e7eb", fg="#111827", font=("Segoe UI", 10), relief="flat", pady=7, cursor="hand2"
        ).pack(fill="x", pady=(10, 0))

    def mostrar_cadastro(self):
        """Tela de abertura de nova conta usando o formulário padronizado."""
        def salvar(v):
            cpf = banco.limpar_cpf(v["cpf"])
            if len(v["nome"]) < 3:
                return self.mostrar_aviso("Erro no Cadastro", "Digite um nome válido (mínimo 3 letras).", "erro")
            if len(cpf) != 11 or not cpf.isdigit():
                return self.mostrar_aviso("Erro no Cadastro", "O CPF deve ter exatamente 11 números.", "erro")
            if len(v["senha"]) < 4:
                return self.mostrar_aviso("Erro no Cadastro", "A senha precisa ter no mínimo 4 caracteres.", "erro")
            if len(v["pin"]) != 4 or not v["pin"].isdigit():
                return self.mostrar_aviso("Erro no Cadastro", "O PIN precisa ter exatamente 4 números.", "erro")

            dados = banco.carregar_banco()
            if banco.buscar_por_cpf(dados, cpf):
                return self.mostrar_aviso("CPF Já Cadastrado", "Já existe uma conta cadastrada com este CPF.", "erro")

            numero = str(random.randint(3000, 9999))
            while banco.buscar_por_numero(dados, numero):
                numero = str(random.randint(3000, 9999))

            dados["contas"].append({
                "numero_conta": numero, "nome": v["nome"], "cpf": cpf,
                "senha_hash": banco.gerar_hash(v["senha"]), "pin_hash": banco.gerar_hash(v["pin"]),
                "tentativas_pin": 0, "bloqueada": False, "saldo": "0.00",
                "limite_cheque": "200.00", "cheque_usado": "0.00",
                "juros_cheque": "0.00", "emprestimo_devido": "0.00",
            })
            banco.salvar_banco(dados)
            self.mostrar_aviso("Conta Criada", f"Bem-vindo(a), {v['nome']}!\n\nSeu número de conta é: {numero}\nLimite Cheque Especial liberado: R$ 200.00", "sucesso")
            self.mostrar_login()

        self.mostrar_formulario(
            titulo="ABRIR NOVA CONTA",
            subtitulo="Ganhe R$ 200,00 de Cheque Especial na hora",
            cor="#15803d",
            campos=[
                ("Nome completo:", "nome", False),
                ("CPF (11 números):", "cpf", False),
                ("Senha de login (mín. 4 caracteres):", "senha", True),
                ("PIN de 4 números (Saque e PIX):", "pin", True),
            ],
            texto_btn="Criar Conta",
            ao_salvar=salvar,
            ao_voltar=self.mostrar_login,
        )

    # =========================================================================
    # 2. PAINEL DO CLIENTE E TELAS DE OPERAÇÕES
    # =========================================================================
    def mostrar_painel_cliente(self):
        """Tela principal do cliente mostrando saldo, cheque especial, dívidas e botões."""
        self.limpar_tela()
        dados = banco.carregar_banco()
        conta = banco.buscar_por_numero(dados, self.conta_atual)
        if not conta:
            return self.mostrar_login()

        status = "BLOQUEADA" if conta["bloqueada"] else "ATIVA"
        cheque_disp = banco.formatar_dinheiro(max(Decimal("0.00"), Decimal(conta["limite_cheque"]) - Decimal(conta["cheque_usado"])))
        divida_cheque = banco.formatar_dinheiro(Decimal(conta["cheque_usado"]) + Decimal(conta["juros_cheque"]))

        self.criar_cabecalho(
            f"Olá, {conta['nome']}",
            f"Conta: {conta['numero_conta']}  |  CPF: {conta['cpf']}  |  Status: {status}",
            cor="#991b1b" if conta["bloqueada"] else "#4c1d95",
        )

        resumo = tk.Frame(self.janela, bg="white", padx=20, pady=16, bd=1, relief="solid")
        resumo.pack(padx=28, pady=18, fill="x")

        tk.Label(resumo, text="Saldo Disponível", bg="white", fg="#6b7280", font=("Segoe UI", 10)).pack(anchor="w")
        tk.Label(resumo, text=f"R$ {conta['saldo']}", bg="white", fg="#111827", font=("Segoe UI", 24, "bold")).pack(anchor="w")
        tk.Label(
            resumo,
            text=f"Cheque Especial disponível: R$ {cheque_disp}  (Limite: R$ {conta['limite_cheque']})",
            bg="white", fg="#4b5563", font=("Segoe UI", 10),
        ).pack(anchor="w", pady=(6, 0))

        if divida_cheque > Decimal("0.00") or Decimal(conta["emprestimo_devido"]) > Decimal("0.00"):
            tk.Label(
                resumo,
                text=f"Dívidas -> Cheque Especial: R$ {divida_cheque}  |  Empréstimo: R$ {conta['emprestimo_devido']}",
                bg="#fef2f2", fg="#dc2626", font=("Segoe UI", 10, "bold"), padx=8, pady=4,
            ).pack(anchor="w", fill="x", pady=(8, 0))

        grade = tk.Frame(self.janela, bg="#f3f4f6")
        grade.pack(padx=28, pady=4, fill="x")
        grade.columnconfigure(0, weight=1)
        grade.columnconfigure(1, weight=1)

        botoes = [
            ("Depositar", "#16a34a", self.tela_depositar, 0, 0),
            ("Sacar", "#ea580c", self.tela_sacar, 0, 1),
            ("Enviar PIX", "#2563eb", self.tela_pix, 1, 0),
            ("Empréstimo", "#7c3aed", self.tela_emprestimo, 1, 1),
        ]
        for texto, cor, comando, linha, coluna in botoes:
            tk.Button(
                grade, text=texto, command=comando, bg=cor, fg="white",
                font=("Segoe UI", 11, "bold"), relief="flat", pady=14, cursor="hand2"
            ).grid(row=linha, column=coluna, padx=6, pady=6, sticky="ew")

        tk.Button(
            self.janela, text="Ver Extrato Completo", command=self.tela_extrato,
            bg="#374151", fg="white", font=("Segoe UI", 11, "bold"), relief="flat", pady=10, cursor="hand2"
        ).pack(padx=34, pady=(10, 6), fill="x")

        tk.Button(
            self.janela, text="Sair da Conta (Logout)", command=self.mostrar_login,
            bg="#d1d5db", fg="#111827", font=("Segoe UI", 10), relief="flat", pady=8, cursor="hand2"
        ).pack(padx=34, pady=4, fill="x")

    def tela_depositar(self):
        """Tela limpa de depósito (quita dívida do Cheque Especial automaticamente)."""
        dados = banco.carregar_banco()
        conta = banco.buscar_por_numero(dados, self.conta_atual)
        if not conta:
            return self.mostrar_login()

        def confirmar(v):
            valor = self.converter_valor(v["valor"])
            if not valor:
                return
            d = banco.carregar_banco()
            c = banco.buscar_por_numero(d, self.conta_atual)
            if not c:
                return self.mostrar_login()

            abatido, novo_saldo = banco.aplicar_entrada_dinheiro(c, valor)
            d["transacoes"].append({
                "data": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
                "tipo": "DEPOSITO", "origem": "-", "destino": self.conta_atual, "valor": str(valor),
                "detalhe": f"Quitou R$ {abatido} do cheque especial" if abatido > Decimal("0.00") else "Depósito em conta",
            })
            banco.salvar_banco(d)

            msg = f"Depósito de R$ {valor} concluído!\nNovo saldo em conta: R$ {novo_saldo}"
            if abatido > Decimal("0.00"):
                msg += f"\n\nQuitado automaticamente do Cheque Especial: R$ {abatido}"
            self.mostrar_aviso("Depósito Realizado", msg, "sucesso")
            self.mostrar_painel_cliente()

        self.mostrar_formulario(
            titulo="DEPOSITAR DINHEIRO",
            subtitulo=f"Saldo atual: R$ {conta['saldo']}",
            cor="#16a34a",
            campos=[("Valor do depósito (ex: 200.00):", "valor", False)],
            texto_btn="Confirmar Depósito",
            ao_salvar=confirmar,
            ao_voltar=self.mostrar_painel_cliente,
            dica="Se você tiver dívida no Cheque Especial, o valor depositado quita ela primeiro.",
        )

    def tela_sacar(self):
        """Tela própria de Saque com Valor e PIN juntos."""
        dados = banco.carregar_banco()
        conta = banco.buscar_por_numero(dados, self.conta_atual)
        if not conta:
            return self.mostrar_login()
        if conta["bloqueada"]:
            self.mostrar_aviso("Conta Bloqueada", "Sua conta está bloqueada por erro de PIN.\nProcure o Gestor para desbloquear.", "erro")
            return

        cheque_disp = banco.formatar_dinheiro(max(Decimal("0.00"), Decimal(conta["limite_cheque"]) - Decimal(conta["cheque_usado"])))
        taxa_txt = banco.formatar_percentual(dados["config"]["taxa_juros_cheque"])

        def confirmar(v):
            valor = self.converter_valor(v["valor"])
            if not valor:
                return
            d = banco.carregar_banco()
            c = banco.buscar_por_numero(d, self.conta_atual)
            if not c:
                return self.mostrar_login()

            ok, v_cheque, juros = self.autorizar_saida(d, c, valor, v["pin"])
            if not ok:
                if c["bloqueada"]:
                    self.mostrar_painel_cliente()
                return

            detalhe = f"Saque usando R$ {v_cheque} do cheque especial (+ R$ {juros} juros)" if v_cheque > Decimal("0.00") else "Saque em dinheiro"
            d["transacoes"].append({
                "data": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
                "tipo": "SAQUE", "origem": self.conta_atual, "destino": "CAIXA", "valor": str(valor), "detalhe": detalhe,
            })
            banco.salvar_banco(d)

            msg = f"Saque de R$ {valor} realizado!\nSaldo atual: R$ {c['saldo']}"
            if v_cheque > Decimal("0.00"):
                div = banco.formatar_dinheiro(Decimal(c["cheque_usado"]) + Decimal(c["juros_cheque"]))
                msg += f"\nDívida no Cheque Especial: R$ {div}"
            self.mostrar_aviso("Saque Concluído", msg, "sucesso")
            self.mostrar_painel_cliente()

        self.mostrar_formulario(
            titulo="SACAR DINHEIRO",
            subtitulo=f"Saldo: R$ {conta['saldo']}  |  Cheque Especial: R$ {cheque_disp}",
            cor="#ea580c",
            campos=[
                ("Valor do saque (ex: 150.00):", "valor", False),
                ("Seu PIN de 4 números:", "pin", True),
            ],
            texto_btn="Confirmar Saque",
            ao_salvar=confirmar,
            ao_voltar=self.mostrar_painel_cliente,
            dica=f"Se o saque passar do saldo, o Cheque Especial cobra {taxa_txt} de juros apenas sobre o valor usado.",
        )

    def tela_pix(self):
        """Tela própria de PIX com Conta Destino, Valor e PIN tudo junto."""
        dados = banco.carregar_banco()
        origem = banco.buscar_por_numero(dados, self.conta_atual)
        if not origem:
            return self.mostrar_login()
        if origem["bloqueada"]:
            self.mostrar_aviso("Conta Bloqueada", "Sua conta está bloqueada por erro de PIN.\nProcure o Gestor para desbloquear.", "erro")
            return

        cheque_disp = banco.formatar_dinheiro(max(Decimal("0.00"), Decimal(origem["limite_cheque"]) - Decimal(origem["cheque_usado"])))
        taxa_txt = banco.formatar_percentual(dados["config"]["taxa_juros_cheque"])

        def confirmar(v):
            dest_num = v["destino"]
            if dest_num == self.conta_atual:
                self.mostrar_aviso("Operação Inválida", "Você não pode enviar PIX para a própria conta.", "erro")
                return
            valor = self.converter_valor(v["valor"])
            if not valor:
                return

            d = banco.carregar_banco()
            orig = banco.buscar_por_numero(d, self.conta_atual)
            dest = banco.buscar_por_numero(d, dest_num)
            if not orig:
                return self.mostrar_login()
            if not dest:
                self.mostrar_aviso("Conta Não Encontrada", f"Não existe nenhuma conta com o número '{dest_num}'.", "erro")
                return

            ok, v_cheque, juros = self.autorizar_saida(d, orig, valor, v["pin"])
            if not ok:
                if orig["bloqueada"]:
                    self.mostrar_painel_cliente()
                return

            banco.aplicar_entrada_dinheiro(dest, valor)
            detalhe = f"Usou R$ {v_cheque} do cheque especial (+ R$ {juros} juros)" if v_cheque > Decimal("0.00") else "PIX usando apenas saldo"
            d["transacoes"].append({
                "data": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
                "tipo": "PIX", "origem": self.conta_atual, "destino": dest_num, "valor": str(valor), "detalhe": detalhe,
            })
            banco.salvar_banco(d)

            msg = f"PIX de R$ {valor} enviado para {dest['nome']}!\nNovo saldo: R$ {orig['saldo']}"
            if v_cheque > Decimal("0.00"):
                div = banco.formatar_dinheiro(Decimal(orig["cheque_usado"]) + Decimal(orig["juros_cheque"]))
                msg += f"\nDívida no Cheque Especial: R$ {div}"
            self.mostrar_aviso("PIX Enviado", msg, "sucesso")
            self.mostrar_painel_cliente()

        self.mostrar_formulario(
            titulo="ENVIAR PIX",
            subtitulo=f"Saldo: R$ {origem['saldo']}  |  Cheque Especial: R$ {cheque_disp}",
            cor="#2563eb",
            campos=[
                ("Número da conta de destino (ex: 1001 ou 2002):", "destino", False),
                ("Valor do PIX (ex: 300.00):", "valor", False),
                ("Seu PIN de 4 números:", "pin", True),
            ],
            texto_btn="Enviar PIX",
            ao_salvar=confirmar,
            ao_voltar=self.mostrar_painel_cliente,
            dica=f"Cheque Especial ({taxa_txt}): se o PIX passar do saldo, cobra juros apenas no valor usado do limite.",
        )

    def tela_emprestimo(self):
        """Tela própria de Crédito e Empréstimo com botões Pedir Empréstimo e Pagar Dívida."""
        self.limpar_tela()
        dados = banco.carregar_banco()
        conta = banco.buscar_por_numero(dados, self.conta_atual)
        if not conta:
            return self.mostrar_login()

        taxa = Decimal(dados["config"]["taxa_juros_emprestimo"])
        taxa_txt = banco.formatar_percentual(taxa)
        devido = Decimal(conta["emprestimo_devido"])

        self.criar_cabecalho("CRÉDITO E EMPRÉSTIMO", f"Taxa atual: {taxa_txt}  |  Máximo por pedido: R$ {banco.LIMITE_EMPRESTIMO_MAX}", cor="#7c3aed")

        cartao = tk.Frame(self.janela, bg="white", padx=28, pady=24, bd=1, relief="solid")
        cartao.pack(padx=36, pady=26, fill="x")

        tk.Label(cartao, text=f"Saldo em conta: R$ {conta['saldo']}", bg="white", fg="#374151", font=("Segoe UI", 10)).pack(anchor="w")
        tk.Label(
            cartao, text=f"Empréstimo em aberto: R$ {devido}",
            bg="white", fg="#dc2626" if devido > Decimal("0.00") else "#16a34a", font=("Segoe UI", 14, "bold"),
        ).pack(anchor="w", pady=(4, 16))

        tk.Label(cartao, text="Valor desejado para pedir ou pagar (ex: 500.00):", bg="white", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ent_valor = tk.Entry(cartao, font=("Segoe UI", 12), bd=1, relief="solid")
        ent_valor.pack(fill="x", pady=(4, 18), ipady=5)
        ent_valor.focus()

        def pedir():
            if conta["bloqueada"]:
                return self.mostrar_aviso("Conta Bloqueada", "Conta bloqueada não pode contratar empréstimo.", "erro")
            valor = self.converter_valor(ent_valor.get().strip())
            if not valor:
                return
            if valor > banco.LIMITE_EMPRESTIMO_MAX:
                return self.mostrar_aviso("Limite Excedido", f"O valor máximo por empréstimo é R$ {banco.LIMITE_EMPRESTIMO_MAX}.", "erro")

            juros = banco.formatar_dinheiro(valor * taxa)
            total = banco.formatar_dinheiro(valor + juros)
            resumo = (
                f"• Valor creditado agora: R$ {valor}\n"
                f"• Juros ({taxa_txt}): R$ {juros}\n"
                f"• Total a pagar: R$ {total}\n\n"
                "Deseja confirmar o empréstimo?"
            )
            if not self.mostrar_aviso("Confirmar Empréstimo", resumo, "info", confirmar=True):
                return

            d = banco.carregar_banco()
            c = banco.buscar_por_numero(d, self.conta_atual)
            if not c:
                return self.mostrar_login()

            banco.aplicar_entrada_dinheiro(c, valor)
            c["emprestimo_devido"] = str(banco.formatar_dinheiro(Decimal(c["emprestimo_devido"]) + total))
            d["transacoes"].append({
                "data": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
                "tipo": "EMPRESTIMO", "origem": "BANCO", "destino": self.conta_atual, "valor": str(valor),
                "detalhe": f"Total a pagar ({taxa_txt} juros): R$ {total}",
            })
            banco.salvar_banco(d)
            self.mostrar_aviso("Empréstimo Liberado", f"R$ {valor} foi creditado na sua conta!\nNovo saldo: R$ {c['saldo']}", "sucesso")
            self.tela_emprestimo()

        def pagar():
            if devido <= Decimal("0.00"):
                return self.mostrar_aviso("Tudo Quitado", "Você não possui nenhuma dívida de empréstimo em aberto!", "info")
            valor = self.converter_valor(ent_valor.get().strip())
            if not valor:
                return
            d = banco.carregar_banco()
            c = banco.buscar_por_numero(d, self.conta_atual)
            if not c:
                return self.mostrar_login()

            pagar_val = min(valor, Decimal(c["emprestimo_devido"]))
            saldo = Decimal(c["saldo"])
            if saldo < pagar_val:
                return self.mostrar_aviso("Saldo Insuficiente", f"Seu saldo atual é R$ {saldo}.", "erro")

            c["saldo"] = str(banco.formatar_dinheiro(saldo - pagar_val))
            c["emprestimo_devido"] = str(banco.formatar_dinheiro(Decimal(c["emprestimo_devido"]) - pagar_val))
            d["transacoes"].append({
                "data": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
                "tipo": "PAG_EMPR", "origem": self.conta_atual, "destino": "BANCO", "valor": str(pagar_val),
                "detalhe": f"Restante do empréstimo: R$ {c['emprestimo_devido']}",
            })
            banco.salvar_banco(d)
            self.mostrar_aviso("Pagamento Realizado", f"Você pagou R$ {pagar_val}!\nDívida restante: R$ {c['emprestimo_devido']}", "sucesso")
            self.tela_emprestimo()

        linha_btns = tk.Frame(cartao, bg="white")
        linha_btns.pack(fill="x")
        linha_btns.columnconfigure(0, weight=1)
        linha_btns.columnconfigure(1, weight=1)

        tk.Button(
            linha_btns, text="Pedir Empréstimo", command=pedir,
            bg="#7c3aed", fg="white", font=("Segoe UI", 10, "bold"), relief="flat", pady=10, cursor="hand2"
        ).grid(row=0, column=0, padx=(0, 6), sticky="ew")

        tk.Button(
            linha_btns, text="Pagar Dívida", command=pagar,
            bg="#16a34a", fg="white", font=("Segoe UI", 10, "bold"), relief="flat", pady=10, cursor="hand2"
        ).grid(row=0, column=1, padx=(6, 0), sticky="ew")

        tk.Button(
            cartao, text="Voltar ao Painel", command=self.mostrar_painel_cliente,
            bg="#e5e7eb", fg="#111827", font=("Segoe UI", 10), relief="flat", pady=8, cursor="hand2"
        ).pack(fill="x", pady=(12, 0))

    def tela_extrato(self):
        """Exibe o extrato organizado em uma tabela bonita com cores dentro da própria janela."""
        self.limpar_tela()
        dados = banco.carregar_banco()
        conta = banco.buscar_por_numero(dados, self.conta_atual)
        if not conta:
            return self.mostrar_login()

        div_cheque = banco.formatar_dinheiro(Decimal(conta["cheque_usado"]) + Decimal(conta["juros_cheque"]))
        self.criar_cabecalho(
            f"EXTRATO - CONTA {conta['numero_conta']}",
            f"Saldo: R$ {conta['saldo']}  |  Cheque Especial: R$ {div_cheque}  |  Empréstimo: R$ {conta['emprestimo_devido']}",
            cor="#1f2937",
        )

        box = tk.Frame(self.janela, bg="white", bd=1, relief="solid")
        box.pack(padx=20, pady=16, fill="both", expand=True)

        colunas = ("data", "tipo", "valor", "detalhe")
        tabela = ttk.Treeview(box, columns=colunas, show="headings", height=13)
        tabela.heading("data", text="Data")
        tabela.heading("tipo", text="Tipo")
        tabela.heading("valor", text="Valor")
        tabela.heading("detalhe", text="Detalhes")

        tabela.column("data", width=118, anchor="center")
        tabela.column("tipo", width=85, anchor="center")
        tabela.column("valor", width=95, anchor="e")
        tabela.column("detalhe", width=220, anchor="w")

        tabela.tag_configure("entrada", foreground="#15803d")
        tabela.tag_configure("saida", foreground="#b91c1c")

        rolagem = ttk.Scrollbar(box, orient="vertical", command=tabela.yview)
        tabela.configure(yscrollcommand=rolagem.set)
        tabela.pack(side="left", fill="both", expand=True)
        rolagem.pack(side="right", fill="y")

        minhas_txs = [t for t in dados["transacoes"] if t["origem"] == self.conta_atual or t["destino"] == self.conta_atual]
        if not minhas_txs:
            tabela.insert("", "end", values=("-", "-", "-", "Nenhuma movimentação registrada ainda."))
        else:
            for t in reversed(minhas_txs):
                eh_saida = t["origem"] == self.conta_atual
                valor_fmt = f"{'-' if eh_saida else '+'} R$ {t['valor']}"
                tabela.insert("", "end", values=(t["data"], t["tipo"], valor_fmt, t.get("detalhe", "")), tags=("saida" if eh_saida else "entrada",))

        tk.Button(
            self.janela, text="Voltar ao Painel", command=self.mostrar_painel_cliente,
            bg="#4c1d95", fg="white", font=("Segoe UI", 10, "bold"), relief="flat", pady=9, cursor="hand2"
        ).pack(padx=20, pady=(0, 16), fill="x")

    # =========================================================================
    # 3. PAINEL SECRETO DO GESTOR / ADMIN (LOGIN: admin / admin123)
    # =========================================================================
    def mostrar_painel_admin(self):
        """Painel do Gestor com tabela limpa de contas e botões estilizados."""
        self.limpar_tela()
        dados = banco.carregar_banco()
        cfg = dados["config"]

        self.criar_cabecalho(
            "PAINEL SECRETO DO GESTOR",
            f"Juros Cheque Especial: {banco.formatar_percentual(cfg['taxa_juros_cheque'])}  |  "
            f"Juros Empréstimo: {banco.formatar_percentual(cfg['taxa_juros_emprestimo'])}",
            cor="#111827",
        )

        box = tk.Frame(self.janela, bg="white", bd=1, relief="solid")
        box.pack(padx=20, pady=14, fill="x")

        cols = ("conta", "nome", "saldo", "cheque", "status")
        tabela = ttk.Treeview(box, columns=cols, show="headings", height=6)
        for col, texto, larg in [("conta", "Conta", 60), ("nome", "Nome", 125), ("saldo", "Saldo", 95), ("cheque", "Cheque (Lim/Dív)", 155), ("status", "Status", 85)]:
            tabela.heading(col, text=texto)
            tabela.column(col, width=larg, anchor="center" if col in ("conta", "status") else "w")

        tabela.tag_configure("bloqueada", foreground="#dc2626")
        for c in dados["contas"]:
            div = banco.formatar_dinheiro(Decimal(c["cheque_usado"]) + Decimal(c["juros_cheque"]))
            st = "BLOQUEADA" if c["bloqueada"] else "ATIVA"
            tabela.insert(
                "", "end",
                values=(c["numero_conta"], c["nome"], f"R$ {c['saldo']}", f"R$ {c['limite_cheque']} / R$ {div}", st),
                tags=("bloqueada",) if c["bloqueada"] else (),
            )
        tabela.pack(fill="x")

        grade = tk.Frame(self.janela, bg="#f3f4f6")
        grade.pack(padx=20, pady=6, fill="x")
        grade.columnconfigure(0, weight=1)
        grade.columnconfigure(1, weight=1)

        acoes = [
            ("Desbloquear Conta", "#16a34a", self.admin_tela_desbloquear, 0, 0),
            ("Alterar Senha / PIN", "#2563eb", self.admin_tela_credenciais, 0, 1),
            ("Alterar Limite Cheque", "#7c3aed", self.admin_tela_limite, 1, 0),
            ("Alterar Taxas de Juros", "#d97706", self.admin_tela_juros, 1, 1),
        ]
        for texto, cor, cmd, lin, col in acoes:
            tk.Button(
                grade, text=texto, command=cmd, bg=cor, fg="white",
                font=("Segoe UI", 10, "bold"), relief="flat", pady=12, cursor="hand2"
            ).grid(row=lin, column=col, padx=5, pady=5, sticky="ew")

        tk.Button(
            self.janela, text="Resetar banco.json (Voltar ao Padrão)", command=self.admin_resetar,
            bg="#dc2626", fg="white", font=("Segoe UI", 10, "bold"), relief="flat", pady=10, cursor="hand2"
        ).pack(padx=25, pady=(10, 5), fill="x")

        tk.Button(
            self.janela, text="Sair do Modo Gestor", command=self.mostrar_login,
            bg="#d1d5db", fg="#111827", font=("Segoe UI", 10), relief="flat", pady=8, cursor="hand2"
        ).pack(padx=25, pady=4, fill="x")

    def admin_tela_desbloquear(self):
        """Tela do Gestor para desbloquear uma conta."""
        def salvar(v):
            dados = banco.carregar_banco()
            conta = banco.buscar_por_numero(dados, v["conta"])
            if not conta:
                return self.mostrar_aviso("Erro", "Conta não encontrada.", "erro")
            conta["bloqueada"] = False
            conta["tentativas_pin"] = 0
            banco.salvar_banco(dados)
            self.mostrar_aviso("Conta Desbloqueada", f"A conta {v['conta']} ({conta['nome']}) foi desbloqueada com sucesso!", "sucesso")
            self.mostrar_painel_admin()

        self.mostrar_formulario(
            "DESBLOQUEAR CONTA", "Libera contas bloqueadas por erro de PIN", "#16a34a",
            [("Número da conta (ex: 1001):", "conta", False)],
            "Desbloquear Conta", salvar, self.mostrar_painel_admin,
        )

    def admin_tela_credenciais(self):
        """Tela do Gestor para alterar senha e/ou PIN de qualquer cliente."""
        def salvar(v):
            dados = banco.carregar_banco()
            conta = banco.buscar_por_numero(dados, v["conta"])
            if not conta:
                return self.mostrar_aviso("Erro", "Conta não encontrada.", "erro")
            if v["senha"] and len(v["senha"]) < 4:
                return self.mostrar_aviso("Erro", "A senha precisa ter no mínimo 4 caracteres.", "erro")
            if v["pin"] and (len(v["pin"]) != 4 or not v["pin"].isdigit()):
                return self.mostrar_aviso("Erro", "O PIN precisa ter exatamente 4 números.", "erro")
            if not v["senha"] and not v["pin"]:
                return self.mostrar_aviso("Aviso", "Nenhum campo novo foi preenchido.", "info")

            if v["senha"]:
                conta["senha_hash"] = banco.gerar_hash(v["senha"])
            if v["pin"]:
                conta["pin_hash"] = banco.gerar_hash(v["pin"])
                conta["tentativas_pin"] = 0
            banco.salvar_banco(dados)
            self.mostrar_aviso("Credenciais Atualizadas", f"Senha/PIN de {conta['nome']} atualizados no banco.json!", "sucesso")
            self.mostrar_painel_admin()

        self.mostrar_formulario(
            "ALTERAR SENHA / PIN", "Deixe em branco o campo que não quiser mudar", "#2563eb",
            [
                ("Número da conta (ex: 1001):", "conta", False),
                ("Nova senha de login (opcional):", "senha", True),
                ("Novo PIN de 4 números (opcional):", "pin", True),
            ],
            "Salvar Alterações", salvar, self.mostrar_painel_admin,
        )

    def admin_tela_limite(self):
        """Tela do Gestor para mudar o limite de Cheque Especial de um cliente."""
        def salvar(v):
            dados = banco.carregar_banco()
            conta = banco.buscar_por_numero(dados, v["conta"])
            if not conta:
                return self.mostrar_aviso("Erro", "Conta não encontrada.", "erro")
            novo = self.converter_valor(v["limite"])
            if not novo:
                return
            conta["limite_cheque"] = str(novo)
            banco.salvar_banco(dados)
            self.mostrar_aviso("Limite Atualizado", f"Limite de Cheque Especial de {conta['nome']} alterado para R$ {novo}!", "sucesso")
            self.mostrar_painel_admin()

        self.mostrar_formulario(
            "ALTERAR LIMITE CHEQUE", "Define o novo limite de Cheque Especial da conta", "#7c3aed",
            [
                ("Número da conta (ex: 2002):", "conta", False),
                ("Novo limite em R$ (ex: 500.00):", "limite", False),
            ],
            "Salvar Novo Limite", salvar, self.mostrar_painel_admin,
        )

    def admin_tela_juros(self):
        """Tela do Gestor para alterar as taxas de juros no banco.json."""
        cfg = banco.carregar_banco()["config"]

        def salvar(v):
            dados = banco.carregar_banco()
            try:
                if v["cheque"]:
                    pct = Decimal(v["cheque"].replace(",", "."))
                    if pct < Decimal("0") or pct > Decimal("100"):
                        return self.mostrar_aviso("Erro", "Digite uma porcentagem entre 0 e 100.", "erro")
                    dados["config"]["taxa_juros_cheque"] = str((pct / Decimal("100")).quantize(Decimal("0.0001"), rounding=ROUND_HALF_EVEN))
                if v["empr"]:
                    pct = Decimal(v["empr"].replace(",", "."))
                    if pct < Decimal("0") or pct > Decimal("100"):
                        return self.mostrar_aviso("Erro", "Digite uma porcentagem entre 0 e 100.", "erro")
                    dados["config"]["taxa_juros_emprestimo"] = str((pct / Decimal("100")).quantize(Decimal("0.0001"), rounding=ROUND_HALF_EVEN))
            except InvalidOperation:
                return self.mostrar_aviso("Erro", "Digite apenas números válidos (ex: 15 ou 5.5).", "erro")

            banco.salvar_banco(dados)
            self.mostrar_aviso("Taxas Atualizadas", "As novas taxas de juros foram salvas no banco.json!", "sucesso")
            self.mostrar_painel_admin()

        self.mostrar_formulario(
            "ALTERAR TAXAS DE JUROS",
            f"Atuais -> Cheque Especial: {banco.formatar_percentual(cfg['taxa_juros_cheque'])} | Empréstimo: {banco.formatar_percentual(cfg['taxa_juros_emprestimo'])}",
            "#d97706",
            [
                ("Nova taxa do Cheque Especial em % (ex: 15):", "cheque", False),
                ("Nova taxa do Empréstimo em % (ex: 8):", "empr", False),
            ],
            "Salvar Taxas", salvar, self.mostrar_painel_admin,
            dica="Deixe vazio o campo que você quiser manter igual.",
        )

    def admin_resetar(self):
        """Pede confirmação com o modal estilizado e restaura o banco.json."""
        if self.mostrar_aviso(
            "Confirmar Reset",
            "Tem certeza que deseja apagar todas as movimentações e restaurar o banco.json para o padrão inicial?",
            "erro",
            confirmar=True,
        ):
            banco.resetar_banco()
            self.mostrar_aviso("Banco Resetado", "O arquivo banco.json foi restaurado para os valores originais!", "sucesso")
            self.mostrar_painel_admin()


if __name__ == "__main__":
    raiz = tk.Tk()
    BancoInterface(raiz)
    raiz.mainloop()
