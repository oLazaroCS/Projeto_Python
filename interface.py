import math
import os
import random
import sys
import tkinter as tk
from datetime import datetime
from tkinter import ttk

# Evita gerar __pycache__ e garante que o import banco funcione de qualquer pasta
sys.dont_write_bytecode = True
PASTA_PROJETO = os.path.dirname(os.path.abspath(__file__))
if PASTA_PROJETO not in sys.path:
    sys.path.insert(0, PASTA_PROJETO)

import banco

# Paleta de cores do sistema
CORES = {
    "fundo": "#F6F3FA", "cartao": "#FFFFFF", "borda": "#D5CCE0",
    "primaria": "#420093", "primaria_hover": "#5B21B6",
    "secundaria_bg": "#EBDDFF", "secundaria_fg": "#38255D",
    "texto": "#1D1A23", "texto_suave": "#4A4453", "icone": "#7B7485", "hover_claro": "#F9F6FC",
    "sucesso": "#15803D", "sucesso_bg": "#DCFCE7", "sucesso_fg": "#14532D",
    "aviso": "#C2410C", "aviso_bg": "#FFEDD5", "aviso_fg": "#7C2D12",
    "info": "#1D4ED8", "info_bg": "#DBEAFE", "info_fg": "#1E3A8A",
    "erro": "#BA1A1A", "erro_bg": "#FFDAD6", "erro_fg": "#93000A",
}


def formatar_brl(valor: float) -> str:
    """Formata um float no padrão brasileiro (ex: 2500.0 -> 'R$ 2.500,00')."""
    return "R$ " + f"{float(valor):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def formatar_cpf_visual(cpf: str) -> str:
    """Formata 11 dígitos de CPF para exibição (ex: 111.222.333-44)."""
    return f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}" if len(cpf) == 11 and cpf.isdigit() else cpf


class BancoInterface:
    def __init__(self, janela: tk.Tk):
        self.janela = janela
        self.janela.title("Banco Digital")
        self.janela.geometry("1020x680")
        self.janela.configure(bg=CORES["fundo"])
        self.janela.resizable(False, False)

        estilo = ttk.Style()
        estilo.theme_use("clam")
        estilo.configure("Treeview", font=("Segoe UI", 9), rowheight=28, background="white", fieldbackground="white")
        estilo.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"), background="#F9F6FC", foreground=CORES["texto_suave"])

        banco.carregar_banco()
        self.conta_atual: str = ""
        self.saldo_oculto: bool = False
        self.mostrar_login()

    # --- Componentes de apoio ---
    def limpar_tela(self):
        for item in self.janela.winfo_children():
            item.destroy()

    def btn_primario(self, pai, texto: str, comando, cor: str, cor_hover: str = "", pady: int = 10):
        hover = cor_hover or cor
        btn = tk.Button(
            pai, text=texto, command=comando, bg=cor, fg="white",
            activebackground=hover, activeforeground="white",
            font=("Segoe UI", 10, "bold"), relief="flat", pady=pady, cursor="hand2",
        )
        if cor_hover:
            btn.bind("<Enter>", lambda _e: btn.config(bg=hover))
            btn.bind("<Leave>", lambda _e: btn.config(bg=cor))
        return btn

    def btn_secundario(self, pai, texto: str, comando, padx: int = 12, pady: int = 9):
        borda = tk.Frame(pai, bg=CORES["borda"], padx=1, pady=1)
        btn = tk.Button(
            borda, text=texto, command=comando, bg=CORES["cartao"], fg=CORES["texto"],
            activebackground=CORES["hover_claro"], activeforeground=CORES["texto"],
            font=("Segoe UI", 10, "bold"), relief="flat", padx=padx, pady=pady, cursor="hand2",
        )
        btn.pack(fill="x")
        btn.bind("<Enter>", lambda _e: btn.config(bg=CORES["hover_claro"]))
        btn.bind("<Leave>", lambda _e: btn.config(bg=CORES["cartao"]))
        return borda

    def registrar_tx(self, dados: dict, tipo: str, origem: str, destino: str, valor: float, detalhe: str):
        dados["transacoes"].append({
            "data": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
            "tipo": tipo, "origem": origem, "destino": destino,
            "valor": f"{valor:.2f}", "detalhe": detalhe,
        })
        banco.salvar_banco(dados)

    def mostrar_aviso(self, titulo: str, texto: str, tipo: str = "info", confirmar: bool = False) -> bool:
        """Cartão modal moderno desenhado dentro da própria janela (sem popups cinzas do Windows)."""
        mapa = {"sucesso": (CORES["sucesso"], "✓"), "erro": (CORES["erro"], "✕"), "aviso": (CORES["aviso"], "!"), "info": (CORES["primaria"], "i")}
        cor, icone = mapa.get(tipo, mapa["info"])
        resposta, encerrado = tk.BooleanVar(self.janela, False), tk.BooleanVar(self.janela, False)

        fundo = tk.Frame(self.janela, bg="#cbd5e1")
        fundo.place(relx=0, rely=0, relwidth=1, relheight=1)
        fundo.lift()

        borda = tk.Frame(fundo, bg=cor, padx=2, pady=2)
        borda.place(relx=0.5, rely=0.5, anchor="center", width=450)
        caixa = tk.Frame(borda, bg="white")
        caixa.pack(fill="both", expand=True)

        barra = tk.Frame(caixa, bg=cor, padx=18, pady=12)
        barra.pack(fill="x")
        tk.Label(barra, text=f"{icone}  {titulo}", bg=cor, fg="white", font=("Segoe UI", 12, "bold")).pack(anchor="w")

        corpo = tk.Frame(caixa, bg="white", padx=22, pady=18)
        corpo.pack(fill="both", expand=True)
        tk.Label(corpo, text=texto, bg="white", fg=CORES["texto"], font=("Segoe UI", 10), justify="left", wraplength=395).pack(anchor="w")

        rodape = tk.Frame(caixa, bg=CORES["hover_claro"], padx=18, pady=12)
        rodape.pack(fill="x")

        def fechar(val: bool):
            resposta.set(val)
            encerrado.set(True)

        btn_ok = tk.Button(
            rodape, text="Confirmar" if confirmar else "Entendi", command=lambda: fechar(True),
            bg=cor, fg="white", font=("Segoe UI", 10, "bold"), relief="flat", padx=20, pady=7, cursor="hand2",
        )
        btn_ok.pack(side="right")
        if confirmar:
            tk.Button(
                rodape, text="Cancelar", command=lambda: fechar(False),
                bg="#e5e7eb", fg=CORES["texto"], font=("Segoe UI", 10), relief="flat", padx=16, pady=7, cursor="hand2",
            ).pack(side="right", padx=(0, 8))

        btn_ok.focus_set()
        try:
            self.janela.wait_variable(encerrado)
            if fundo.winfo_exists():
                fundo.destroy()
            return bool(resposta.get())
        except tk.TclError:
            return False

    def converter_valor(self, texto: str):
        """Converte texto para float positivo (2 casas decimais) ou mostra aviso de erro."""
        try:
            valor = banco.formatar_dinheiro(texto.replace(",", "."))
            if valor <= 0.0:
                self.mostrar_aviso("Valor Inválido", "Digite um valor maior que zero.", "erro")
                return None
            return valor
        except ValueError:
            self.mostrar_aviso("Valor Inválido", "Digite apenas números válidos (ex: 150,00).", "erro")
            return None

    def autorizar_saida(self, dados: dict, conta: dict, valor: float, pin: str):
        """Valida limite (Saldo + Cheque Especial), PIN (3 erros = bloqueio) e cobra juros só na diferença."""
        saldo, usado = float(conta["saldo"]), float(conta["cheque_usado"])
        cheque_disp = banco.formatar_dinheiro(max(0.0, float(conta["limite_cheque"]) - usado))
        total_disp = banco.formatar_dinheiro(saldo + cheque_disp)

        if valor > total_disp:
            self.mostrar_aviso("Limite Insuficiente", f"Seu total disponível (Saldo + Cheque Especial) é {formatar_brl(total_disp)}.", "erro")
            return False, 0.0, 0.0

        if conta["pin_hash"] != banco.gerar_hash(pin):
            conta["tentativas_pin"] += 1
            if conta["tentativas_pin"] >= 3:
                conta["bloqueada"] = True
                banco.salvar_banco(dados)
                self.mostrar_aviso("Conta Bloqueada", "Você errou o PIN 3 vezes seguidas.\nSua conta foi bloqueada por segurança.", "erro")
            else:
                banco.salvar_banco(dados)
                self.mostrar_aviso("PIN Incorreto", f"PIN errado! Tentativas restantes: {3 - conta['tentativas_pin']}", "aviso")
            return False, 0.0, 0.0

        conta["tentativas_pin"] = 0
        taxa = float(dados["config"]["taxa_juros_cheque"])
        v_cheque, juros = 0.0, 0.0

        if valor > saldo:
            v_cheque = banco.formatar_dinheiro(valor - saldo)
            juros = banco.formatar_dinheiro(v_cheque * taxa)
            resumo = (
                f"Seu saldo ({formatar_brl(saldo)}) não cobre {formatar_brl(valor)}.\n\n"
                f"• Do Saldo será usado:  {formatar_brl(saldo)}\n"
                f"• Do Cheque Especial:  {formatar_brl(v_cheque)}\n"
                f"• Juros ({banco.formatar_percentual(taxa)} apenas nos {formatar_brl(v_cheque)}):  {formatar_brl(juros)}\n"
                f"• Nova dívida gerada:  {formatar_brl(v_cheque + juros)}\n\n"
                "Deseja continuar usando o Cheque Especial?"
            )
            if not self.mostrar_aviso("Confirmar Cheque Especial", resumo, "aviso", confirmar=True):
                return False, 0.0, 0.0

            conta["saldo"] = 0.0
            conta["cheque_usado"] = banco.formatar_dinheiro(usado + v_cheque)
            conta["juros_cheque"] = banco.formatar_dinheiro(float(conta["juros_cheque"]) + juros)
        else:
            conta["saldo"] = banco.formatar_dinheiro(saldo - valor)

        return True, v_cheque, juros

    # --- Login e cadastro ---
    def criar_campo_login(self, pai, rotulo: str, icone: str, placeholder: str, eh_senha: bool = False, mono: bool = False):
        tk.Label(pai, text=rotulo, bg=CORES["cartao"], fg=CORES["texto"], font=("Segoe UI", 10, "bold")).pack(anchor="w")
        moldura = tk.Frame(pai, bg=CORES["cartao"], highlightbackground=CORES["borda"], highlightthickness=1)
        moldura.pack(fill="x", pady=(4, 14))

        tk.Label(moldura, text=icone, bg=CORES["cartao"], fg=CORES["icone"], font=("Segoe UI", 11), padx=10).pack(side="left")
        ent = tk.Entry(moldura, font=("Consolas", 11) if mono else ("Segoe UI", 11), bg=CORES["cartao"], fg=CORES["icone"], bd=0, relief="flat")
        ent.pack(side="left", fill="x", expand=True, ipady=9, padx=(0, 6))
        ent.insert(0, placeholder)

        estado = {"ph": True, "oculto": eh_senha}

        def focar(_e):
            moldura.config(highlightbackground=CORES["primaria"], highlightthickness=2)
            if estado["ph"]:
                ent.delete(0, "end")
                ent.config(fg=CORES["texto"], show="•" if estado["oculto"] else "")
                estado["ph"] = False

        def sair(_e):
            moldura.config(highlightbackground=CORES["borda"], highlightthickness=1)
            if not ent.get():
                ent.config(fg=CORES["icone"], show="")
                ent.insert(0, placeholder)
                estado["ph"] = True

        ent.bind("<FocusIn>", focar)
        ent.bind("<FocusOut>", sair)

        if eh_senha:
            def alternar():
                estado["oculto"] = not estado["oculto"]
                if not estado["ph"]:
                    ent.config(show="•" if estado["oculto"] else "")
                btn_olho.config(text="👁" if estado["oculto"] else "✕")

            btn_olho = tk.Button(
                moldura, text="👁", command=alternar, bg=CORES["cartao"], fg=CORES["icone"],
                activebackground=CORES["cartao"], font=("Segoe UI", 11), bd=0, relief="flat", padx=10, cursor="hand2",
            )
            btn_olho.pack(side="right")

        return ent, (lambda: "" if estado["ph"] else ent.get().strip())

    def mostrar_login(self):
        self.limpar_tela()
        self.conta_atual = ""

        centro = tk.Frame(self.janela, bg=CORES["fundo"])
        centro.place(relx=0.5, rely=0.5, anchor="center", width=430)

        badge = tk.Frame(centro, bg=CORES["primaria"], width=52, height=52)
        badge.pack()
        badge.pack_propagate(False)
        tk.Label(badge, text="🏛", bg=CORES["primaria"], fg="white", font=("Segoe UI", 20)).pack(expand=True)

        tk.Label(centro, text="Banco Digital", bg=CORES["fundo"], fg=CORES["texto"], font=("Segoe UI", 19, "bold")).pack(pady=(10, 2))
        tk.Label(centro, text="Acesse sua conta com CPF e senha", bg=CORES["fundo"], fg=CORES["texto_suave"], font=("Segoe UI", 10)).pack(pady=(0, 22))

        cartao = tk.Frame(centro, bg=CORES["cartao"], padx=28, pady=28, highlightbackground=CORES["borda"], highlightthickness=1)
        cartao.pack(fill="x")

        ent_cpf, ler_cpf = self.criar_campo_login(cartao, "CPF", "🪪", "000.000.000-00", mono=True)
        ent_senha, ler_senha = self.criar_campo_login(cartao, "Senha", "🔒", "Digite sua senha", eh_senha=True)

        def tentar_login(_e=None):
            cpf_txt, senha_txt = ler_cpf(), ler_senha()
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

        ent_cpf.bind("<Return>", lambda _e: ent_senha.focus_set())
        ent_senha.bind("<Return>", tentar_login)

        self.btn_primario(cartao, "Entrar", tentar_login, CORES["primaria"], CORES["primaria_hover"]).pack(fill="x", pady=(6, 8))
        self.btn_secundario(cartao, "Abrir Nova Conta", self.mostrar_cadastro).pack(fill="x")

        rodape = tk.Frame(centro, bg=CORES["fundo"])
        rodape.pack(pady=(18, 0))
        tk.Label(rodape, text="🛡", bg=CORES["fundo"], fg=CORES["primaria"], font=("Segoe UI", 11)).pack(side="left", padx=(0, 5))
        tk.Label(rodape, text="Conexão protegida · Ambiente seguro", bg=CORES["fundo"], fg=CORES["texto_suave"], font=("Segoe UI", 9)).pack(side="left")

    def mostrar_formulario(self, titulo, subtitulo, cor, campos, texto_btn, ao_salvar, ao_voltar, dica=""):
        """Formulário centralizado reutilizado no Cadastro e nas telas do Gestor."""
        self.limpar_tela()
        centro = tk.Frame(self.janela, bg=CORES["fundo"])
        centro.place(relx=0.5, rely=0.5, anchor="center", width=480)

        tk.Label(centro, text=titulo, bg=CORES["fundo"], fg=CORES["texto"], font=("Segoe UI", 17, "bold")).pack(anchor="w")
        tk.Label(centro, text=subtitulo, bg=CORES["fundo"], fg=CORES["texto_suave"], font=("Segoe UI", 10)).pack(anchor="w", pady=(0, 14))

        cartao = tk.Frame(centro, bg=CORES["cartao"], padx=26, pady=24, highlightbackground=CORES["borda"], highlightthickness=1)
        cartao.pack(fill="x")

        if dica:
            tk.Label(cartao, text=dica, bg=CORES["hover_claro"], fg=CORES["texto_suave"], font=("Segoe UI", 9), padx=10, pady=8, wraplength=410, justify="left").pack(fill="x", pady=(0, 12))

        entradas = {}
        for idx, (rotulo, chave, oculto) in enumerate(campos):
            tk.Label(cartao, text=rotulo, bg=CORES["cartao"], fg=CORES["texto"], font=("Segoe UI", 10, "bold")).pack(anchor="w")
            mold = tk.Frame(cartao, bg=CORES["cartao"], highlightbackground=CORES["borda"], highlightthickness=1)
            mold.pack(fill="x", pady=(3, 12))
            ent = tk.Entry(mold, font=("Segoe UI", 11), show="•" if oculto else "", bg=CORES["cartao"], fg=CORES["texto"], bd=0, relief="flat")
            ent.pack(fill="x", ipady=8, padx=10)
            ent.bind("<FocusIn>", lambda _e, m=mold: m.config(highlightbackground=cor, highlightthickness=2))
            ent.bind("<FocusOut>", lambda _e, m=mold: m.config(highlightbackground=CORES["borda"], highlightthickness=1))
            entradas[chave] = ent
            if idx == 0:
                ent.focus()

        def enviar(_e=None):
            ao_salvar({k: e.get().strip() for k, e in entradas.items()})
            return "break"

        if entradas:
            list(entradas.values())[-1].bind("<Return>", enviar)

        self.btn_primario(cartao, texto_btn, enviar, cor).pack(fill="x", pady=(6, 8))
        self.btn_secundario(cartao, "Voltar", ao_voltar).pack(fill="x")

    def mostrar_cadastro(self):
        """Tela de abertura de nova conta."""
        def salvar(v):
            cpf = banco.limpar_cpf(v["cpf"])
            if len(v["nome"]) < 3:
                return self.mostrar_aviso("Erro", "Digite um nome válido (mínimo 3 letras).", "erro")
            if len(cpf) != 11 or not cpf.isdigit():
                return self.mostrar_aviso("Erro", "O CPF deve ter exatamente 11 números.", "erro")
            if len(v["senha"]) < 4:
                return self.mostrar_aviso("Erro", "A senha precisa ter no mínimo 4 caracteres.", "erro")
            if len(v["pin"]) != 4 or not v["pin"].isdigit():
                return self.mostrar_aviso("Erro", "O PIN precisa ter exatamente 4 números.", "erro")

            dados = banco.carregar_banco()
            if banco.buscar_por_cpf(dados, cpf):
                return self.mostrar_aviso("CPF Já Cadastrado", "Já existe uma conta com este CPF.", "erro")

            numero = str(random.randint(3000, 9999))
            while banco.buscar_por_numero(dados, numero):
                numero = str(random.randint(3000, 9999))

            dados["contas"].append({
                "numero_conta": numero, "nome": v["nome"], "cpf": cpf,
                "senha_hash": banco.gerar_hash(v["senha"]), "pin_hash": banco.gerar_hash(v["pin"]),
                "tentativas_pin": 0, "bloqueada": False, "saldo": 0.0,
                "limite_cheque": 200.0, "cheque_usado": 0.0, "juros_cheque": 0.0, "emprestimo_devido": 0.0,
            })
            banco.salvar_banco(dados)
            self.mostrar_aviso("Conta Criada", f"Bem-vindo(a), {v['nome']}!\nNúmero da conta: {numero}\nCheque Especial liberado: R$ 200,00", "sucesso")
            self.mostrar_login()

        self.mostrar_formulario(
            "Abrir Nova Conta", "Ganhe R$ 200,00 de Cheque Especial na hora", CORES["sucesso"],
            [("Nome completo", "nome", False), ("CPF (11 números)", "cpf", False), ("Senha (mín. 4 caracteres)", "senha", True), ("PIN de 4 números (Saque/PIX)", "pin", True)],
            "Criar Conta", salvar, self.mostrar_login,
        )

    # --- Telas do cliente ---
    def criar_layout_cliente(self, pagina_ativa: str, conta: dict):
        # Monta o menu lateral do cliente e devolve o frame principal
        self.limpar_tela()
        sidebar = tk.Frame(self.janela, bg=CORES["cartao"], width=225)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)
        tk.Frame(self.janela, bg=CORES["borda"], width=1).pack(side="left", fill="y")

        area = tk.Frame(self.janela, bg=CORES["fundo"], padx=28, pady=22)
        area.pack(side="left", fill="both", expand=True)

        # Marca no topo da Sidebar
        topo = tk.Frame(sidebar, bg=CORES["cartao"], padx=18, pady=20)
        topo.pack(fill="x")
        marca = tk.Frame(topo, bg=CORES["cartao"])
        marca.pack(fill="x", pady=(0, 22))
        badge = tk.Frame(marca, bg=CORES["primaria"], width=34, height=34)
        badge.pack(side="left")
        badge.pack_propagate(False)
        tk.Label(badge, text="🏛", bg=CORES["primaria"], fg="white", font=("Segoe UI", 13)).pack(expand=True)
        tk.Label(marca, text="Banco Digital", bg=CORES["cartao"], fg=CORES["texto"], font=("Segoe UI", 12, "bold")).pack(side="left", padx=(10, 0))

        # Navegação
        for nome, ic, cmd in [
            ("Painel", "⌂", self.mostrar_painel_cliente), ("Depositar", "↓", self.tela_depositar),
            ("Sacar", "↑", self.tela_sacar), ("Enviar PIX", "❖", self.tela_pix),
            ("Empréstimo", "¤", self.tela_emprestimo), ("Extrato", "☰", self.tela_extrato),
        ]:
            ativo = nome == pagina_ativa
            btn = tk.Button(
                topo, text=f"  {ic}   {nome}", command=cmd, anchor="w",
                bg=CORES["secundaria_bg"] if ativo else CORES["cartao"],
                fg=CORES["secundaria_fg"] if ativo else CORES["texto_suave"],
                activebackground=CORES["secundaria_bg"], font=("Segoe UI", 10, "bold"),
                relief="flat", padx=10, pady=8, cursor="hand2",
            )
            btn.pack(fill="x", pady=2)
            if not ativo:
                btn.bind("<Enter>", lambda _e, b=btn: b.config(bg=CORES["hover_claro"], fg=CORES["texto"]))
                btn.bind("<Leave>", lambda _e, b=btn: b.config(bg=CORES["cartao"], fg=CORES["texto_suave"]))

        # Rodapé da Sidebar
        rodape = tk.Frame(sidebar, bg=CORES["cartao"], padx=18, pady=16)
        rodape.pack(side="bottom", fill="x")
        tk.Frame(rodape, bg=CORES["borda"], height=1).pack(fill="x", pady=(0, 12))
        tk.Label(rodape, text=conta["nome"], bg=CORES["cartao"], fg=CORES["texto"], font=("Segoe UI", 10, "bold")).pack(anchor="w")
        tk.Label(rodape, text=f"Conta {conta['numero_conta']}", bg=CORES["cartao"], fg=CORES["texto_suave"], font=("Consolas", 9)).pack(anchor="w", pady=(0, 10))
        self.btn_secundario(rodape, "⎋  Sair da Conta", self.mostrar_login, pady=7).pack(fill="x")
        return area

    def criar_card_acao(self, pai, titulo, subtitulo, icone, cor_borda, cor_bg, cor_fg, comando):
        """Cartão interativo da grade 2x2 de Operações Rápidas."""
        card = tk.Frame(pai, bg=CORES["cartao"], padx=16, pady=14, highlightbackground=CORES["borda"], highlightthickness=1, cursor="hand2")
        box = tk.Frame(card, bg=cor_bg, width=44, height=44)
        box.pack(side="left")
        box.pack_propagate(False)
        ic = tk.Label(box, text=icone, bg=cor_bg, fg=cor_fg, font=("Segoe UI", 15, "bold"))
        ic.pack(expand=True)

        tx = tk.Frame(card, bg=CORES["cartao"])
        tx.pack(side="left", fill="both", expand=True, padx=(12, 0))
        lt = tk.Label(tx, text=titulo, bg=CORES["cartao"], fg=CORES["texto"], font=("Segoe UI", 11, "bold"), anchor="w")
        lt.pack(fill="x")
        ls = tk.Label(tx, text=subtitulo, bg=CORES["cartao"], fg=CORES["texto_suave"], font=("Segoe UI", 9), anchor="w")
        ls.pack(fill="x")

        for w in (card, box, ic, tx, lt, ls):
            w.bind("<Button-1>", lambda _e: comando())
            w.bind("<Enter>", lambda _e: (card.config(bg=CORES["hover_claro"], highlightbackground=cor_borda), tx.config(bg=CORES["hover_claro"]), lt.config(bg=CORES["hover_claro"]), ls.config(bg=CORES["hover_claro"])))
            w.bind("<Leave>", lambda _e: (card.config(bg=CORES["cartao"], highlightbackground=CORES["borda"]), tx.config(bg=CORES["cartao"]), lt.config(bg=CORES["cartao"]), ls.config(bg=CORES["cartao"])))
        return card

    def criar_tela_operacao(self, pagina, conta, titulo, subtitulo, icone, cor_tema, cor_bg_ic, cor_fg_ic, alerta_txt, alerta_bg, alerta_fg, campos, texto_btn, ao_confirmar, chips_valor=False):
        """Modelo reutilizado em Depositar, Sacar, Enviar PIX e telas do Gestor."""
        area = self.criar_layout_cliente(pagina, conta) if conta else self.criar_layout_admin(pagina)
        voltar = self.mostrar_painel_cliente if conta else self.mostrar_painel_admin
        col = tk.Frame(area, bg=CORES["fundo"], width=540, height=600)
        col.pack(anchor="n", pady=(8, 0))
        col.pack_propagate(False)

        cab = tk.Frame(col, bg=CORES["fundo"])
        cab.pack(fill="x", pady=(0, 18))
        box_ic = tk.Frame(cab, bg=cor_bg_ic, width=42, height=42)
        box_ic.pack(side="left")
        box_ic.pack_propagate(False)
        tk.Label(box_ic, text=icone, bg=cor_bg_ic, fg=cor_fg_ic, font=("Segoe UI", 16, "bold")).pack(expand=True)
        tits = tk.Frame(cab, bg=CORES["fundo"])
        tits.pack(side="left", padx=(12, 0))
        tk.Label(tits, text=titulo, bg=CORES["fundo"], fg=CORES["texto"], font=("Segoe UI", 17, "bold")).pack(anchor="w")
        tk.Label(tits, text=subtitulo, bg=CORES["fundo"], fg=CORES["texto_suave"], font=("Segoe UI", 10)).pack(anchor="w")

        cartao = tk.Frame(col, bg=CORES["cartao"], padx=26, pady=24, highlightbackground=CORES["borda"], highlightthickness=1)
        cartao.pack(fill="x")

        if alerta_txt:
            al = tk.Frame(cartao, bg=alerta_bg, padx=12, pady=10, highlightbackground=cor_tema, highlightthickness=1)
            al.pack(fill="x", pady=(0, 16))
            tk.Label(al, text=alerta_txt, bg=alerta_bg, fg=alerta_fg, font=("Segoe UI", 9), justify="left", wraplength=440).pack(anchor="w")

        entradas = {}
        for idx, (rotulo, chave, prefixo, eh_senha, eh_valor) in enumerate(campos):
            tk.Label(cartao, text=rotulo, bg=CORES["cartao"], fg=CORES["texto"], font=("Segoe UI", 10, "bold")).pack(anchor="w")
            mold = tk.Frame(cartao, bg=CORES["cartao"], highlightbackground=CORES["borda"], highlightthickness=1)
            mold.pack(fill="x", pady=(5, 14))
            if prefixo:
                tk.Label(mold, text=prefixo, bg=CORES["cartao"], fg=CORES["texto_suave"], font=("Segoe UI", 11, "bold"), padx=12).pack(side="left")
            ent = tk.Entry(mold, font=("Segoe UI", 15, "bold") if eh_valor else ("Consolas", 11), show="•" if eh_senha else "", bg=CORES["cartao"], fg=CORES["texto"], bd=0, relief="flat")
            ent.pack(side="left", fill="x", expand=True, ipady=8, padx=(0 if prefixo else 10, 10))
            ent.bind("<FocusIn>", lambda _e, m=mold: m.config(highlightbackground=cor_tema, highlightthickness=2))
            ent.bind("<FocusOut>", lambda _e, m=mold: m.config(highlightbackground=CORES["borda"], highlightthickness=1))
            entradas[chave] = ent
            if idx == 0:
                ent.focus()

        if chips_valor and "valor" in entradas:
            chips = tk.Frame(cartao, bg=CORES["cartao"])
            chips.pack(fill="x", pady=(0, 16))
            for rot, v_str in [("+ R$ 50", "50,00"), ("+ R$ 100", "100,00"), ("+ R$ 200", "200,00"), ("+ R$ 500", "500,00")]:
                ch = tk.Button(
                    chips, text=rot, command=lambda s=v_str: (entradas["valor"].delete(0, "end"), entradas["valor"].insert(0, s)),
                    bg="#F1ECF7", fg=CORES["texto"], activebackground="#EAE3F2", font=("Segoe UI", 9, "bold"), relief="flat", padx=12, pady=5, cursor="hand2",
                )
                ch.pack(side="left", padx=(0, 8))

        def disparar(_e=None):
            ao_confirmar({k: e.get().strip() for k, e in entradas.items()})
            return "break"

        if entradas:
            list(entradas.values())[-1].bind("<Return>", disparar)

        self.btn_primario(cartao, texto_btn, disparar, cor_tema).pack(fill="x", pady=(4, 8))
        self.btn_secundario(cartao, "Voltar", voltar).pack(fill="x")

    def mostrar_painel_cliente(self):
        dados = banco.carregar_banco()
        conta = banco.buscar_por_numero(dados, self.conta_atual)
        if not conta:
            return self.mostrar_login()

        area = self.criar_layout_cliente("Painel", conta)
        cheque_disp = banco.formatar_dinheiro(max(0.0, conta["limite_cheque"] - conta["cheque_usado"]))
        div_cheque = banco.formatar_dinheiro(conta["cheque_usado"] + conta["juros_cheque"])

        # Cabeçalho + Badge de Status
        cab = tk.Frame(area, bg=CORES["fundo"])
        cab.pack(fill="x", pady=(0, 16))
        esq = tk.Frame(cab, bg=CORES["fundo"])
        esq.pack(side="left")
        tk.Label(esq, text=f"Olá, {conta['nome']}", bg=CORES["fundo"], fg=CORES["texto"], font=("Segoe UI", 17, "bold")).pack(anchor="w")
        tk.Label(esq, text=f"Conta: {conta['numero_conta']}  ·  CPF: {formatar_cpf_visual(conta['cpf'])}", bg=CORES["fundo"], fg=CORES["texto_suave"], font=("Consolas", 10)).pack(anchor="w")

        st_bg, st_fg = (CORES["erro_bg"], CORES["erro_fg"]) if conta["bloqueada"] else (CORES["sucesso_bg"], CORES["sucesso_fg"])
        tk.Label(cab, text="●  Status: BLOQUEADA" if conta["bloqueada"] else "●  Status: ATIVA", bg=st_bg, fg=st_fg, font=("Segoe UI", 9, "bold"), padx=12, pady=5).pack(side="right", anchor="n")

        # Cartao de saldo
        hero = tk.Frame(area, bg=CORES["cartao"], padx=22, pady=18, highlightbackground=CORES["borda"], highlightthickness=1)
        hero.pack(fill="x", pady=(0, 18))

        topo_h = tk.Frame(hero, bg=CORES["cartao"])
        topo_h.pack(fill="x")
        bloco_s = tk.Frame(topo_h, bg=CORES["cartao"])
        bloco_s.pack(side="left")
        tk.Label(bloco_s, text="Saldo Disponível", bg=CORES["cartao"], fg=CORES["texto_suave"], font=("Segoe UI", 9, "bold")).pack(anchor="w")
        val_real = formatar_brl(conta["saldo"])
        lbl_s = tk.Label(bloco_s, text="R$ ••••••" if self.saldo_oculto else val_real, bg=CORES["cartao"], fg=CORES["texto"], font=("Segoe UI", 24, "bold"))
        lbl_s.pack(anchor="w")

        def alternar_saldo():
            self.saldo_oculto = not self.saldo_oculto
            lbl_s.config(text="R$ ••••••" if self.saldo_oculto else val_real)

        tk.Button(topo_h, text="👁", command=alternar_saldo, bg=CORES["cartao"], fg=CORES["texto_suave"], activebackground=CORES["hover_claro"], font=("Segoe UI", 14), relief="flat", padx=8, pady=4, cursor="hand2").pack(side="right", anchor="n")
        tk.Frame(hero, bg=CORES["borda"], height=1).pack(fill="x", pady=(12, 10))

        base_h = tk.Frame(hero, bg=CORES["cartao"])
        base_h.pack(fill="x")
        tk.Label(base_h, text=f"Cheque Especial disponível: {formatar_brl(cheque_disp)}  (Limite: {formatar_brl(conta['limite_cheque'])})", bg=CORES["cartao"], fg=CORES["texto_suave"], font=("Segoe UI", 10)).pack(side="left")
        lnk = tk.Label(base_h, text="Ver Extrato Completo", bg=CORES["cartao"], fg=CORES["primaria"], font=("Segoe UI", 10, "bold"), cursor="hand2")
        lnk.pack(side="right")
        lnk.bind("<Button-1>", lambda _e: self.tela_extrato())

        if div_cheque > 0.0 or conta["emprestimo_devido"] > 0.0:
            tk.Label(hero, text=f"Dívidas em aberto  ·  Cheque Especial: {formatar_brl(div_cheque)}  |  Empréstimo: {formatar_brl(conta['emprestimo_devido'])}", bg=CORES["erro_bg"], fg=CORES["erro_fg"], font=("Segoe UI", 9, "bold"), padx=10, pady=4, anchor="w").pack(fill="x", pady=(10, 0))

        # Grade 2x2 de Operações Rápidas
        tk.Label(area, text="Operações Rápidas", bg=CORES["fundo"], fg=CORES["texto"], font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(0, 8))
        grade = tk.Frame(area, bg=CORES["fundo"])
        grade.pack(fill="x", pady=(0, 18))
        grade.columnconfigure(0, weight=1)
        grade.columnconfigure(1, weight=1)

        cards = [
            ("Depositar", "Adicionar saldo ou quitar cheque especial", "↓", CORES["sucesso"], CORES["sucesso_bg"], CORES["sucesso_fg"], self.tela_depositar, 0, 0),
            ("Sacar", "Retirada em dinheiro com PIN de 4 dígitos", "↑", CORES["aviso"], CORES["aviso_bg"], CORES["aviso_fg"], self.tela_sacar, 0, 1),
            ("Enviar PIX", "Transferência instantânea entre contas", "❖", CORES["info"], CORES["info_bg"], CORES["info_fg"], self.tela_pix, 1, 0),
            ("Empréstimo", "Solicitar crédito ou pagar dívida", "¤", CORES["primaria"], CORES["secundaria_bg"], CORES["secundaria_fg"], self.tela_emprestimo, 1, 1),
        ]
        for t, s, ic, cb, bg_i, fg_i, cmd, lin, col in cards:
            self.criar_card_acao(grade, t, s, ic, cb, bg_i, fg_i, cmd).grid(row=lin, column=col, padx=(0 if col == 0 else 6, 6 if col == 0 else 0), pady=(0, 10 if lin == 0 else 0), sticky="ew")

        # Últimas Movimentações
        topo_m = tk.Frame(area, bg=CORES["fundo"])
        topo_m.pack(fill="x", pady=(0, 8))
        tk.Label(topo_m, text="Últimas Movimentações", bg=CORES["fundo"], fg=CORES["texto"], font=("Segoe UI", 12, "bold")).pack(side="left")
        lnk2 = tk.Label(topo_m, text="Ver Extrato Completo", bg=CORES["fundo"], fg=CORES["primaria"], font=("Segoe UI", 10, "bold"), cursor="hand2")
        lnk2.pack(side="right")
        lnk2.bind("<Button-1>", lambda _e: self.tela_extrato())

        box_m = tk.Frame(area, bg=CORES["cartao"], highlightbackground=CORES["borda"], highlightthickness=1)
        box_m.pack(fill="both", expand=True)
        txs = [t for t in dados["transacoes"] if t["origem"] == self.conta_atual or t["destino"] == self.conta_atual]
        if not txs:
            tk.Label(box_m, text="Nenhuma movimentação registrada ainda.", bg=CORES["cartao"], fg=CORES["texto_suave"], font=("Segoe UI", 10), pady=24).pack()
        else:
            for idx, t in enumerate(list(reversed(txs))[:4]):
                if idx > 0:
                    tk.Frame(box_m, bg=CORES["borda"], height=1).pack(fill="x")
                lin = tk.Frame(box_m, bg=CORES["cartao"], padx=16, pady=9)
                lin.pack(fill="x")
                saida = t["origem"] == self.conta_atual
                tk.Label(lin, text=t["data"], bg=CORES["cartao"], fg=CORES["texto_suave"], font=("Consolas", 9), width=19, anchor="w").pack(side="left")
                tk.Label(lin, text=t["tipo"], bg=CORES["erro_bg"] if saida else CORES["sucesso_bg"], fg=CORES["erro_fg"] if saida else CORES["sucesso_fg"], font=("Segoe UI", 8, "bold"), padx=8, pady=2, width=10).pack(side="left", padx=(6, 12))
                tk.Label(lin, text=t.get("detalhe", ""), bg=CORES["cartao"], fg=CORES["texto"], font=("Segoe UI", 9), anchor="w").pack(side="left", fill="x", expand=True)
                tk.Label(lin, text=f"{'-' if saida else '+'} {formatar_brl(float(t['valor']))}", bg=CORES["cartao"], fg=CORES["erro"] if saida else CORES["sucesso"], font=("Segoe UI", 10, "bold")).pack(side="right")

    def tela_depositar(self):
        """Tela de depósito usando criar_tela_operacao."""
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
            self.registrar_tx(d, "DEPOSITO", "-", self.conta_atual, valor, f"Quitou R$ {abatido:.2f} do cheque especial" if abatido > 0 else "Depósito em conta")
            msg = f"Depósito de {formatar_brl(valor)} concluído!\nNovo saldo: {formatar_brl(novo_saldo)}" + (f"\n\nQuitado do Cheque Especial: {formatar_brl(abatido)}" if abatido > 0 else "")
            self.mostrar_aviso("Depósito Realizado", msg, "sucesso")
            self.mostrar_painel_cliente()

        self.criar_tela_operacao(
            "Depositar", conta, "Depositar Dinheiro", f"Saldo atual: {formatar_brl(conta['saldo'])}",
            "↓", CORES["sucesso"], CORES["sucesso_bg"], CORES["sucesso_fg"],
            "ℹ  Se você tiver dívida no Cheque Especial, o valor depositado quita ela primeiro.", CORES["info_bg"], CORES["info_fg"],
            [("Valor do depósito (ex: 200,00)", "valor", "R$", False, True)], "Confirmar Depósito", confirmar, chips_valor=True,
        )

    def tela_sacar(self):
        """Tela de saque usando criar_tela_operacao."""
        dados = banco.carregar_banco()
        conta = banco.buscar_por_numero(dados, self.conta_atual)
        if not conta:
            return self.mostrar_login()
        if conta["bloqueada"]:
            return self.mostrar_aviso("Conta Bloqueada", "Sua conta está bloqueada por erro de PIN.\nProcure o Gestor para desbloquear.", "erro")

        cheque_disp = banco.formatar_dinheiro(max(0.0, conta["limite_cheque"] - conta["cheque_usado"]))
        taxa_txt = banco.formatar_percentual(dados["config"]["taxa_juros_cheque"])

        def confirmar(v):
            valor = self.converter_valor(v["valor"])
            if not valor:
                return
            d = banco.carregar_banco()
            c = banco.buscar_por_numero(d, self.conta_atual)
            if not c:
                return self.mostrar_login()
            ok, v_ch, jur = self.autorizar_saida(d, c, valor, v["pin"])
            if not ok:
                if c["bloqueada"]:
                    self.mostrar_painel_cliente()
                return
            det = f"Saque usando R$ {v_ch:.2f} do cheque especial (+ R$ {jur:.2f} juros)" if v_ch > 0 else "Saque em dinheiro"
            self.registrar_tx(d, "SAQUE", self.conta_atual, "CAIXA", valor, det)
            msg = f"Saque de {formatar_brl(valor)} realizado!\nSaldo atual: {formatar_brl(c['saldo'])}"
            if v_ch > 0:
                msg += f"\nDívida no Cheque Especial: {formatar_brl(c['cheque_usado'] + c['juros_cheque'])}"
            self.mostrar_aviso("Saque Concluído", msg, "sucesso")
            self.mostrar_painel_cliente()

        self.criar_tela_operacao(
            "Sacar", conta, "Sacar Dinheiro", f"Saldo: {formatar_brl(conta['saldo'])}  ·  Cheque Especial: {formatar_brl(cheque_disp)}",
            "↑", CORES["aviso"], CORES["aviso_bg"], CORES["aviso_fg"],
            f"⚠  Se o saque passar do saldo, o Cheque Especial cobra {taxa_txt} de juros apenas sobre o valor usado.", CORES["aviso_bg"], CORES["aviso_fg"],
            [("Valor do saque (ex: 150,00)", "valor", "R$", False, True), ("Seu PIN de 4 números", "pin", "🔒", True, False)],
            "Confirmar Saque", confirmar,
        )

    def tela_pix(self):
        """Tela de PIX usando criar_tela_operacao."""
        dados = banco.carregar_banco()
        origem = banco.buscar_por_numero(dados, self.conta_atual)
        if not origem:
            return self.mostrar_login()
        if origem["bloqueada"]:
            return self.mostrar_aviso("Conta Bloqueada", "Sua conta está bloqueada por erro de PIN.\nProcure o Gestor para desbloquear.", "erro")

        cheque_disp = banco.formatar_dinheiro(max(0.0, origem["limite_cheque"] - origem["cheque_usado"]))
        taxa_txt = banco.formatar_percentual(dados["config"]["taxa_juros_cheque"])

        def confirmar(v):
            dest_num = v["destino"]
            if dest_num == self.conta_atual:
                return self.mostrar_aviso("Operação Inválida", "Você não pode enviar PIX para a própria conta.", "erro")
            valor = self.converter_valor(v["valor"])
            if not valor:
                return
            d = banco.carregar_banco()
            orig, dest = banco.buscar_por_numero(d, self.conta_atual), banco.buscar_por_numero(d, dest_num)
            if not orig:
                return self.mostrar_login()
            if not dest:
                return self.mostrar_aviso("Conta Não Encontrada", f"Não existe conta com o número '{dest_num}'.", "erro")
            ok, v_ch, jur = self.autorizar_saida(d, orig, valor, v["pin"])
            if not ok:
                if orig["bloqueada"]:
                    self.mostrar_painel_cliente()
                return
            banco.aplicar_entrada_dinheiro(dest, valor)
            det = f"Usou R$ {v_ch:.2f} do cheque especial (+ R$ {jur:.2f} juros)" if v_ch > 0 else "PIX usando apenas saldo"
            self.registrar_tx(d, "PIX", self.conta_atual, dest_num, valor, det)
            msg = f"PIX de {formatar_brl(valor)} enviado para {dest['nome']}!\nNovo saldo: {formatar_brl(orig['saldo'])}"
            if v_ch > 0:
                msg += f"\nDívida no Cheque Especial: {formatar_brl(orig['cheque_usado'] + orig['juros_cheque'])}"
            self.mostrar_aviso("PIX Enviado", msg, "sucesso")
            self.mostrar_painel_cliente()

        self.criar_tela_operacao(
            "Enviar PIX", origem, "Enviar PIX", f"Saldo: {formatar_brl(origem['saldo'])}  ·  Cheque Especial: {formatar_brl(cheque_disp)}",
            "❖", CORES["info"], CORES["info_bg"], CORES["info_fg"],
            f"ℹ  Cheque Especial ({taxa_txt}): se o PIX passar do saldo, cobra juros apenas no valor usado do limite.", CORES["info_bg"], CORES["info_fg"],
            [("Número da conta de destino (ex: 1001 ou 2002)", "destino", "🏛", False, False), ("Valor do PIX (ex: 300,00)", "valor", "R$", False, True), ("Seu PIN de 4 números", "pin", "🔒", True, False)],
            "Enviar PIX", confirmar,
        )

    def tela_emprestimo(self):
        """Tela de Crédito e Empréstimo integrada à Sidebar fixa."""
        dados = banco.carregar_banco()
        conta = banco.buscar_por_numero(dados, self.conta_atual)
        if not conta:
            return self.mostrar_login()

        area = self.criar_layout_cliente("Empréstimo", conta)
        taxa = float(dados["config"]["taxa_juros_emprestimo"])
        taxa_txt = banco.formatar_percentual(taxa)
        devido = float(conta["emprestimo_devido"])

        col = tk.Frame(area, bg=CORES["fundo"], width=540, height=580)
        col.pack(anchor="n", pady=(8, 0))
        col.pack_propagate(False)

        cab = tk.Frame(col, bg=CORES["fundo"])
        cab.pack(fill="x", pady=(0, 18))
        box_ic = tk.Frame(cab, bg=CORES["secundaria_bg"], width=42, height=42)
        box_ic.pack(side="left")
        box_ic.pack_propagate(False)
        tk.Label(box_ic, text="¤", bg=CORES["secundaria_bg"], fg=CORES["secundaria_fg"], font=("Segoe UI", 16, "bold")).pack(expand=True)
        tits = tk.Frame(cab, bg=CORES["fundo"])
        tits.pack(side="left", padx=(12, 0))
        tk.Label(tits, text="Crédito e Empréstimo", bg=CORES["fundo"], fg=CORES["texto"], font=("Segoe UI", 17, "bold")).pack(anchor="w")
        tk.Label(tits, text=f"Taxa atual: {taxa_txt}  ·  Limite máximo: {formatar_brl(banco.LIMITE_EMPRESTIMO_MAX)}", bg=CORES["fundo"], fg=CORES["texto_suave"], font=("Segoe UI", 10)).pack(anchor="w")

        cartao = tk.Frame(col, bg=CORES["cartao"], padx=26, pady=24, highlightbackground=CORES["borda"], highlightthickness=1)
        cartao.pack(fill="x")

        tk.Label(cartao, text=f"Saldo em conta: {formatar_brl(conta['saldo'])}", bg=CORES["cartao"], fg=CORES["texto_suave"], font=("Segoe UI", 10)).pack(anchor="w")
        tk.Label(cartao, text=f"Empréstimo em aberto: {formatar_brl(devido)}", bg=CORES["cartao"], fg=CORES["erro"] if devido > 0 else CORES["sucesso"], font=("Segoe UI", 15, "bold")).pack(anchor="w", pady=(4, 16))

        tk.Label(cartao, text="Valor para pedir ou pagar (ex: 500,00)", bg=CORES["cartao"], fg=CORES["texto"], font=("Segoe UI", 10, "bold")).pack(anchor="w")
        mold = tk.Frame(cartao, bg=CORES["cartao"], highlightbackground=CORES["borda"], highlightthickness=1)
        mold.pack(fill="x", pady=(6, 18))
        tk.Label(mold, text="R$", bg=CORES["cartao"], fg=CORES["texto_suave"], font=("Segoe UI", 12, "bold"), padx=12).pack(side="left")
        ent = tk.Entry(mold, font=("Segoe UI", 15, "bold"), bg=CORES["cartao"], fg=CORES["texto"], bd=0, relief="flat")
        ent.pack(side="left", fill="x", expand=True, ipady=8, padx=(0, 10))
        ent.focus()

        def pedir():
            if conta["bloqueada"]:
                return self.mostrar_aviso("Conta Bloqueada", "Conta bloqueada não pode contratar empréstimo.", "erro")
            val = self.converter_valor(ent.get().strip())
            if not val:
                return
            if val > banco.LIMITE_EMPRESTIMO_MAX:
                return self.mostrar_aviso("Limite Excedido", f"O máximo por empréstimo é {formatar_brl(banco.LIMITE_EMPRESTIMO_MAX)}.", "erro")
            juros = banco.formatar_dinheiro(val * taxa)
            total = banco.formatar_dinheiro(val + juros)
            if not self.mostrar_aviso("Confirmar Empréstimo", f"• Valor creditado agora: {formatar_brl(val)}\n• Juros ({taxa_txt}): {formatar_brl(juros)}\n• Total a pagar: {formatar_brl(total)}\n\nConfirmar?", "info", confirmar=True):
                return
            d = banco.carregar_banco()
            c = banco.buscar_por_numero(d, self.conta_atual)
            if not c:
                return self.mostrar_login()
            banco.aplicar_entrada_dinheiro(c, val)
            c["emprestimo_devido"] = banco.formatar_dinheiro(float(c["emprestimo_devido"]) + total)
            self.registrar_tx(d, "EMPRESTIMO", "BANCO", self.conta_atual, val, f"Total a pagar ({taxa_txt} juros): {formatar_brl(total)}")
            self.mostrar_aviso("Empréstimo Liberado", f"{formatar_brl(val)} creditado!\nNovo saldo: {formatar_brl(c['saldo'])}", "sucesso")
            self.tela_emprestimo()

        def pagar():
            if devido <= 0.0:
                return self.mostrar_aviso("Tudo Quitado", "Você não possui empréstimo em aberto!", "info")
            val = self.converter_valor(ent.get().strip())
            if not val:
                return
            d = banco.carregar_banco()
            c = banco.buscar_por_numero(d, self.conta_atual)
            if not c:
                return self.mostrar_login()
            pag = min(val, float(c["emprestimo_devido"]))
            if float(c["saldo"]) < pag:
                return self.mostrar_aviso("Saldo Insuficiente", f"Seu saldo atual é {formatar_brl(c['saldo'])}.", "erro")
            c["saldo"] = banco.formatar_dinheiro(float(c["saldo"]) - pag)
            c["emprestimo_devido"] = banco.formatar_dinheiro(float(c["emprestimo_devido"]) - pag)
            self.registrar_tx(d, "PAG_EMPR", self.conta_atual, "BANCO", pag, f"Restante: {formatar_brl(c['emprestimo_devido'])}")
            self.mostrar_aviso("Pagamento Realizado", f"Você pagou {formatar_brl(pag)}!\nRestante: {formatar_brl(c['emprestimo_devido'])}", "sucesso")
            self.tela_emprestimo()

        btns = tk.Frame(cartao, bg=CORES["cartao"])
        btns.pack(fill="x", pady=(0, 10))
        btns.columnconfigure(0, weight=1)
        btns.columnconfigure(1, weight=1)
        self.btn_primario(btns, "Pedir Empréstimo", pedir, CORES["primaria"], CORES["primaria_hover"]).grid(row=0, column=0, padx=(0, 6), sticky="ew")
        self.btn_primario(btns, "Pagar Dívida", pagar, CORES["sucesso"]).grid(row=0, column=1, padx=(6, 0), sticky="ew")
        self.btn_secundario(cartao, "Voltar ao Painel", self.mostrar_painel_cliente).pack(fill="x")

    def tela_extrato(self):
        """Tela de Extrato com Sidebar, 3 cartões de resumo e tabela estilizada."""
        dados = banco.carregar_banco()
        conta = banco.buscar_por_numero(dados, self.conta_atual)
        if not conta:
            return self.mostrar_login()

        area = self.criar_layout_cliente("Extrato", conta)
        div_cheque = banco.formatar_dinheiro(conta["cheque_usado"] + conta["juros_cheque"])

        cab = tk.Frame(area, bg=CORES["fundo"])
        cab.pack(fill="x", pady=(0, 16))
        esq = tk.Frame(cab, bg=CORES["fundo"])
        esq.pack(side="left")
        tk.Label(esq, text=f"Extrato — Conta {conta['numero_conta']}", bg=CORES["fundo"], fg=CORES["texto"], font=("Segoe UI", 17, "bold")).pack(anchor="w")
        tk.Label(esq, text="Histórico completo de movimentações financeiras", bg=CORES["fundo"], fg=CORES["texto_suave"], font=("Segoe UI", 10)).pack(anchor="w")
        self.btn_secundario(cab, "←  Voltar ao Painel", self.mostrar_painel_cliente, padx=14, pady=8).pack(side="right", anchor="n")

        resumo = tk.Frame(area, bg=CORES["fundo"])
        resumo.pack(fill="x", pady=(0, 16))
        for idx, (rot, val_txt, cor_v) in enumerate([
            ("Saldo", formatar_brl(conta["saldo"]), CORES["texto"]),
            ("Cheque Especial (Dívida)", formatar_brl(div_cheque), CORES["erro"] if div_cheque > 0 else CORES["texto"]),
            ("Empréstimo em aberto", formatar_brl(conta["emprestimo_devido"]), CORES["erro"] if conta["emprestimo_devido"] > 0 else CORES["texto"]),
        ]):
            resumo.columnconfigure(idx, weight=1)
            cb = tk.Frame(resumo, bg=CORES["cartao"], padx=16, pady=12, highlightbackground=CORES["borda"], highlightthickness=1)
            cb.grid(row=0, column=idx, padx=(0 if idx == 0 else 6, 0 if idx == 2 else 6), sticky="ew")
            tk.Label(cb, text=rot, bg=CORES["cartao"], fg=CORES["texto_suave"], font=("Segoe UI", 9, "bold")).pack(anchor="w")
            tk.Label(cb, text=val_txt, bg=CORES["cartao"], fg=cor_v, font=("Segoe UI", 15, "bold")).pack(anchor="w", pady=(2, 0))

        box = tk.Frame(area, bg=CORES["cartao"], highlightbackground=CORES["borda"], highlightthickness=1)
        box.pack(fill="both", expand=True)
        tabela = ttk.Treeview(box, columns=("data", "tipo", "valor", "detalhe"), show="headings")
        for col, txt, w in [("data", "Data", 135), ("tipo", "Tipo", 95), ("valor", "Valor", 120), ("detalhe", "Detalhes", 340)]:
            tabela.heading(col, text=txt)
            tabela.column(col, width=w, anchor="e" if col == "valor" else ("w" if col == "detalhe" else "center"))
        tabela.tag_configure("entrada", foreground=CORES["sucesso"])
        tabela.tag_configure("saida", foreground=CORES["erro"])

        rol = ttk.Scrollbar(box, orient="vertical", command=tabela.yview)
        tabela.configure(yscrollcommand=rol.set)
        tabela.pack(side="left", fill="both", expand=True)
        rol.pack(side="right", fill="y")

        txs = [t for t in dados["transacoes"] if t["origem"] == self.conta_atual or t["destino"] == self.conta_atual]
        if not txs:
            tabela.insert("", "end", values=("-", "-", "-", "Nenhuma movimentação registrada ainda."))
        else:
            for t in reversed(txs):
                saida = t["origem"] == self.conta_atual
                tabela.insert("", "end", values=(t["data"], t["tipo"], f"{'-' if saida else '+'} {formatar_brl(float(t['valor']))}", t.get("detalhe", "")), tags=("saida" if saida else "entrada",))

    # --- Painel do gestor (admin) ---
    def criar_layout_admin(self, pagina_ativa: str):
        # Monta o menu lateral do gestor e devolve o frame principal
        self.limpar_tela()
        sidebar = tk.Frame(self.janela, bg=CORES["cartao"], width=230)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)
        tk.Frame(self.janela, bg=CORES["borda"], width=1).pack(side="left", fill="y")

        area = tk.Frame(self.janela, bg=CORES["fundo"], padx=28, pady=22)
        area.pack(side="left", fill="both", expand=True)

        # Marca no topo da Sidebar do Gestor
        topo = tk.Frame(sidebar, bg=CORES["cartao"], padx=18, pady=20)
        topo.pack(fill="x")
        marca = tk.Frame(topo, bg=CORES["cartao"])
        marca.pack(fill="x", pady=(0, 22))
        badge = tk.Frame(marca, bg="#322F38", width=34, height=34)
        badge.pack(side="left")
        badge.pack_propagate(False)
        tk.Label(badge, text="⚙", bg="#322F38", fg="#F6EEFB", font=("Segoe UI", 14, "bold")).pack(expand=True)
        tit_marca = tk.Frame(marca, bg=CORES["cartao"])
        tit_marca.pack(side="left", padx=(10, 0))
        tk.Label(tit_marca, text="Banco Digital", bg=CORES["cartao"], fg=CORES["texto"], font=("Segoe UI", 11, "bold")).pack(anchor="w")
        tk.Label(tit_marca, text="Modo Gestor", bg=CORES["cartao"], fg=CORES["primaria"], font=("Segoe UI", 9, "bold")).pack(anchor="w")

        # Navegação do Gestor
        for nome, ic, cmd in [
            ("Painel do Gestor", "⚙", self.mostrar_painel_admin),
            ("Desbloquear Conta", "🔓", self.admin_tela_desbloquear),
            ("Alterar Senha / PIN", "🔑", self.admin_tela_credenciais),
            ("Limite de Cheque", "💳", self.admin_tela_limite),
            ("Taxas de Juros", "%", self.admin_tela_juros),
        ]:
            ativo = nome == pagina_ativa
            btn = tk.Button(
                topo, text=f"  {ic}   {nome}", command=cmd, anchor="w",
                bg=CORES["secundaria_bg"] if ativo else CORES["cartao"],
                fg=CORES["secundaria_fg"] if ativo else CORES["texto_suave"],
                activebackground=CORES["secundaria_bg"], font=("Segoe UI", 10, "bold"),
                relief="flat", padx=10, pady=8, cursor="hand2",
            )
            btn.pack(fill="x", pady=2)
            if not ativo:
                btn.bind("<Enter>", lambda _e, b=btn: b.config(bg=CORES["hover_claro"], fg=CORES["texto"]))
                btn.bind("<Leave>", lambda _e, b=btn: b.config(bg=CORES["cartao"], fg=CORES["texto_suave"]))

        # Rodapé da Sidebar (Resetar banco.json + Sair do Modo Gestor)
        rodape = tk.Frame(sidebar, bg=CORES["cartao"], padx=18, pady=16)
        rodape.pack(side="bottom", fill="x")
        tk.Frame(rodape, bg=CORES["borda"], height=1).pack(fill="x", pady=(0, 12))
        btn_reset = tk.Button(
            rodape, text="↻  Resetar banco.json", command=self.admin_resetar,
            bg=CORES["erro_bg"], fg=CORES["erro_fg"], activebackground="#F8C8C3",
            activeforeground=CORES["erro_fg"], font=("Segoe UI", 9, "bold"),
            relief="flat", pady=8, cursor="hand2",
        )
        btn_reset.pack(fill="x", pady=(0, 8))
        btn_reset.bind("<Enter>", lambda _e: btn_reset.config(bg="#F8C8C3"))
        btn_reset.bind("<Leave>", lambda _e: btn_reset.config(bg=CORES["erro_bg"]))
        self.btn_secundario(rodape, "⎋  Sair do Modo Gestor", self.mostrar_login, pady=7).pack(fill="x")
        return area

    def mostrar_painel_admin(self):
        dados = banco.carregar_banco()
        cfg = dados["config"]
        area = self.criar_layout_admin("Painel do Gestor")

        # Cabeçalho + Badges de Taxas Globais
        cab = tk.Frame(area, bg=CORES["fundo"])
        cab.pack(fill="x", pady=(0, 18))
        esq = tk.Frame(cab, bg=CORES["fundo"])
        esq.pack(side="left")
        tk.Label(esq, text="Painel Secreto do Gestor", bg=CORES["fundo"], fg=CORES["texto"], font=("Segoe UI", 17, "bold")).pack(anchor="w")
        tk.Label(esq, text="Administração de contas, limites e taxas globais do sistema", bg=CORES["fundo"], fg=CORES["texto_suave"], font=("Segoe UI", 10)).pack(anchor="w")

        taxas_box = tk.Frame(cab, bg=CORES["fundo"])
        taxas_box.pack(side="right", anchor="n", pady=(4, 0))
        for rot, pct in [
            ("Juros Cheque Especial: ", banco.formatar_percentual(cfg["taxa_juros_cheque"])),
            ("Juros Empréstimo: ", banco.formatar_percentual(cfg["taxa_juros_emprestimo"])),
        ]:
            pill = tk.Frame(taxas_box, bg=CORES["cartao"], padx=10, pady=6, highlightbackground=CORES["borda"], highlightthickness=1)
            pill.pack(side="left", padx=(8, 0))
            tk.Label(pill, text=rot, bg=CORES["cartao"], fg=CORES["texto_suave"], font=("Segoe UI", 9)).pack(side="left")
            tk.Label(pill, text=pct, bg=CORES["cartao"], fg=CORES["primaria"], font=("Segoe UI", 9, "bold")).pack(side="left")

        # Seção 1: Contas Cadastradas
        ativas = sum(1 for c in dados["contas"] if not c["bloqueada"])
        topo_tab = tk.Frame(area, bg=CORES["fundo"])
        topo_tab.pack(fill="x", pady=(0, 8))
        tk.Label(topo_tab, text="Contas Cadastradas", bg=CORES["fundo"], fg=CORES["texto"], font=("Segoe UI", 11, "bold")).pack(side="left")
        tk.Label(topo_tab, text=f"{ativas} de {len(dados['contas'])} contas ativas", bg=CORES["fundo"], fg=CORES["texto_suave"], font=("Segoe UI", 9)).pack(side="right")

        box = tk.Frame(area, bg=CORES["cartao"], highlightbackground=CORES["borda"], highlightthickness=1)
        box.pack(fill="x", pady=(0, 20))
        tabela = ttk.Treeview(box, columns=("conta", "nome", "saldo", "cheque", "status"), show="headings", height=7)
        for col, txt, w in [("conta", "Conta", 70), ("nome", "Nome", 170), ("saldo", "Saldo", 125), ("cheque", "Cheque (Lim / Dív)", 225), ("status", "Status", 100)]:
            tabela.heading(col, text=txt)
            tabela.column(col, width=w, anchor="center" if col in ("conta", "status") else ("e" if col == "saldo" else "w"))
        tabela.tag_configure("ativa", foreground=CORES["sucesso"])
        tabela.tag_configure("bloqueada", foreground=CORES["erro"])

        rol = ttk.Scrollbar(box, orient="vertical", command=tabela.yview)
        tabela.configure(yscrollcommand=rol.set)
        tabela.pack(side="left", fill="both", expand=True)
        rol.pack(side="right", fill="y")

        for c in dados["contas"]:
            div = banco.formatar_dinheiro(c["cheque_usado"] + c["juros_cheque"])
            st = "BLOQUEADA" if c["bloqueada"] else "ATIVA"
            tabela.insert(
                "", "end",
                values=(c["numero_conta"], c["nome"], formatar_brl(c["saldo"]), f"{formatar_brl(c['limite_cheque'])} / {formatar_brl(div)}", st),
                tags=("bloqueada" if c["bloqueada"] else "ativa",),
            )

        # Seção 2: Ações Administrativas (Grade 2x2 reutilizando criar_card_acao)
        tk.Label(area, text="Ações Administrativas", bg=CORES["fundo"], fg=CORES["texto"], font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 8))
        grade = tk.Frame(area, bg=CORES["fundo"])
        grade.pack(fill="x")
        grade.columnconfigure(0, weight=1)
        grade.columnconfigure(1, weight=1)

        for idx, (tit, sub, ic, cb, cbg, cfg_cor, cmd) in enumerate([
            ("Desbloquear Conta", "Libera contas bloqueadas por erro de PIN", "🔓", CORES["sucesso"], CORES["sucesso_bg"], CORES["sucesso_fg"], self.admin_tela_desbloquear),
            ("Alterar Senha / PIN", "Redefinir senha de login ou PIN de 4 dígitos", "🔑", CORES["info"], CORES["info_bg"], CORES["info_fg"], self.admin_tela_credenciais),
            ("Alterar Limite Cheque", "Definir novo limite de Cheque Especial", "💳", CORES["primaria"], CORES["secundaria_bg"], CORES["secundaria_fg"], self.admin_tela_limite),
            ("Alterar Taxas de Juros", "Atualizar juros do Cheque Especial e Empréstimo", "%", CORES["aviso"], CORES["aviso_bg"], CORES["aviso_fg"], self.admin_tela_juros),
        ]):
            card = self.criar_card_acao(grade, tit, sub, ic, cb, cbg, cfg_cor, cmd)
            card.grid(row=idx // 2, column=idx % 2, padx=(0 if idx % 2 == 0 else 7, 7 if idx % 2 == 0 else 0), pady=6, sticky="ew")

    def admin_tela_desbloquear(self):
        def salvar(v):
            dados = banco.carregar_banco()
            conta = banco.buscar_por_numero(dados, v["conta"])
            if not conta:
                return self.mostrar_aviso("Erro", "Conta não encontrada.", "erro")
            conta["bloqueada"], conta["tentativas_pin"] = False, 0
            banco.salvar_banco(dados)
            self.mostrar_aviso("Conta Desbloqueada", f"Conta {v['conta']} ({conta['nome']}) desbloqueada!", "sucesso")
            self.mostrar_painel_admin()

        self.criar_tela_operacao(
            "Desbloquear Conta", None, "Desbloquear Conta", "Libera contas travadas após 3 erros de PIN",
            "🔓", CORES["sucesso"], CORES["sucesso_bg"], CORES["sucesso_fg"],
            "ℹ  Ao desbloquear, o contador de tentativas de PIN é zerado imediatamente.", CORES["sucesso_bg"], CORES["sucesso_fg"],
            [("Número da conta (ex: 1001 ou 2002)", "conta", "🏛", False, False)],
            "Desbloquear Conta", salvar,
        )

    def admin_tela_credenciais(self):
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
                conta["pin_hash"], conta["tentativas_pin"] = banco.gerar_hash(v["pin"]), 0
            banco.salvar_banco(dados)
            self.mostrar_aviso("Atualizado", f"Senha/PIN de {conta['nome']} atualizados!", "sucesso")
            self.mostrar_painel_admin()

        self.criar_tela_operacao(
            "Alterar Senha / PIN", None, "Alterar Senha / PIN", "Redefinir senha de login ou PIN de 4 dígitos",
            "🔑", CORES["info"], CORES["info_bg"], CORES["info_fg"],
            "ℹ  Deixe vazio o campo que não quiser alterar. O novo PIN também zera as tentativas.", CORES["info_bg"], CORES["info_fg"],
            [("Número da conta (ex: 1001)", "conta", "🏛", False, False), ("Nova senha (opcional, mín. 4 caracteres)", "senha", "🔒", True, False), ("Novo PIN de 4 números (opcional)", "pin", "🔑", True, False)],
            "Salvar Alterações", salvar,
        )

    def admin_tela_limite(self):
        def salvar(v):
            dados = banco.carregar_banco()
            conta = banco.buscar_por_numero(dados, v["conta"])
            if not conta:
                return self.mostrar_aviso("Erro", "Conta não encontrada.", "erro")
            novo = self.converter_valor(v["limite"])
            if not novo:
                return
            conta["limite_cheque"] = novo
            banco.salvar_banco(dados)
            self.mostrar_aviso("Limite Atualizado", f"Limite de {conta['nome']} alterado para {formatar_brl(novo)}!", "sucesso")
            self.mostrar_painel_admin()

        self.criar_tela_operacao(
            "Limite de Cheque", None, "Alterar Limite Cheque", "Define o novo limite de Cheque Especial da conta",
            "💳", CORES["primaria"], CORES["secundaria_bg"], CORES["secundaria_fg"],
            "ℹ  O novo limite entra em vigor na hora para saques e transferências PIX.", CORES["secundaria_bg"], CORES["secundaria_fg"],
            [("Número da conta (ex: 1001)", "conta", "🏛", False, False), ("Novo limite de Cheque Especial (ex: 500,00)", "limite", "R$", False, True)],
            "Salvar Limite", salvar,
        )

    def admin_tela_juros(self):
        cfg = banco.carregar_banco()["config"]

        def salvar(v):
            dados = banco.carregar_banco()
            try:
                for campo, chave in [("cheque", "taxa_juros_cheque"), ("empr", "taxa_juros_emprestimo")]:
                    if v[campo]:
                        pct = float(v[campo].replace(",", "."))
                        if not math.isfinite(pct) or pct < 0 or pct > 100:
                            return self.mostrar_aviso("Erro", "Digite uma porcentagem entre 0 e 100.", "erro")
                        dados["config"][chave] = round(pct / 100, 4)
            except ValueError:
                return self.mostrar_aviso("Erro", "Digite apenas números válidos (ex: 15 ou 5.5).", "erro")
            banco.salvar_banco(dados)
            self.mostrar_aviso("Taxas Atualizadas", "Novas taxas salvas no banco.json!", "sucesso")
            self.mostrar_painel_admin()

        self.criar_tela_operacao(
            "Taxas de Juros", None, "Alterar Taxas de Juros",
            f"Atuais: Cheque {banco.formatar_percentual(cfg['taxa_juros_cheque'])}  ·  Empréstimo {banco.formatar_percentual(cfg['taxa_juros_emprestimo'])}",
            "%", CORES["aviso"], CORES["aviso_bg"], CORES["aviso_fg"],
            "ℹ  Deixe vazio o campo que quiser manter igual. Digite valores entre 0 e 100.", CORES["aviso_bg"], CORES["aviso_fg"],
            [("Nova taxa de Cheque Especial (%)", "cheque", "%", False, True), ("Nova taxa de Empréstimo (%)", "empr", "%", False, True)],
            "Salvar Taxas", salvar,
        )

    def admin_resetar(self):
        if self.mostrar_aviso("Confirmar Reset", "Tem certeza que deseja restaurar o banco.json para o padrão inicial?", "erro", confirmar=True):
            banco.resetar_banco()
            self.mostrar_aviso("Resetado", "banco.json restaurado para os valores originais!", "sucesso")
            self.mostrar_painel_admin()


if __name__ == "__main__":
    raiz = tk.Tk()
    BancoInterface(raiz)
    raiz.mainloop()
