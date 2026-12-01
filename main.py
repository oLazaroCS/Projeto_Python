import hashlib
import json
import os
import random
import sys
from datetime import datetime
from decimal import Decimal, ROUND_HALF_EVEN
from typing import Any, Dict

# Evita que o Python crie a pasta __pycache__ ao rodar o projeto
sys.dont_write_bytecode = True

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="Banco Digital Simples", version="1.0.0")

# Caminho do arquivo JSON que funciona como nosso Banco de Dados local
ARQUIVO_BANCO = "banco.json"


# =============================================================================
# 1. FUNÇÕES AUXILIARES (BANCO DE DADOS JSON, DINHEIRO E SEGURANÇA DO PIN)
# =============================================================================
def gerar_hash(texto: str) -> str:
    """Transforma a senha ou o PIN em um hash SHA-256 para não salvar texto puro."""
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def formatar_moeda(valor: Decimal) -> Decimal:
    """Garante que todo valor em dinheiro tenha exatamente 2 casas decimais."""
    return valor.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)


def criar_banco_inicial() -> Dict[str, Any]:
    """Cria o banco de dados inicial com 2 contas prontas para teste."""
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


def carregar_banco() -> Dict[str, Any]:
    """Lê os dados do arquivo banco.json. Se não existir, cria o banco inicial."""
    if not os.path.exists(ARQUIVO_BANCO):
        return criar_banco_inicial()
    with open(ARQUIVO_BANCO, "r", encoding="utf-8") as arquivo:
        return json.load(arquivo)


def salvar_banco(dados: Dict[str, Any]) -> None:
    """Salva o dicionário de contas e transações no arquivo banco.json."""
    with open(ARQUIVO_BANCO, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, indent=2, ensure_ascii=False)


def buscar_conta(dados: Dict[str, Any], numero_conta: str) -> Dict[str, Any]:
    """Procura uma conta pelo número. Se não achar, retorna erro 404."""
    for conta in dados["contas"]:
        if conta["numero_conta"] == numero_conta:
            return conta
    raise HTTPException(status_code=404, detail="Conta não encontrada.")


def validar_pin(dados: Dict[str, Any], conta: Dict[str, Any], pin_digitado: str) -> None:
    """Verifica se o PIN está correto. Bloqueia a conta após 3 erros seguidos."""
    if conta["bloqueada"]:
        raise HTTPException(status_code=423, detail="Conta bloqueada por excesso de erros de PIN.")

    if conta["pin_hash"] != gerar_hash(pin_digitado):
        conta["tentativas_pin"] += 1
        if conta["tentativas_pin"] >= 3:
            conta["bloqueada"] = True
            salvar_banco(dados)
            raise HTTPException(status_code=423, detail="Você errou o PIN 3 vezes. Conta bloqueada!")

        salvar_banco(dados)
        restantes = 3 - conta["tentativas_pin"]
        raise HTTPException(status_code=401, detail=f"PIN incorreto! Tentativas restantes: {restantes}")

    # Se acertou o PIN, zera a contagem de erros
    conta["tentativas_pin"] = 0
    salvar_banco(dados)


# =============================================================================
# 2. MODELOS DE DADOS (SCHEMAS PYDANTIC EM PORTUGUÊS)
# =============================================================================
class NovaContaDados(BaseModel):
    nome: str = Field(min_length=3)
    cpf: str = Field(pattern=r"^\d{11}$", description="CPF com 11 números")
    senha: str = Field(min_length=4)
    pin: str = Field(pattern=r"^\d{4}$", description="PIN de 4 números")


class LoginDados(BaseModel):
    cpf: str
    senha: str


class DepositoDados(BaseModel):
    numero_conta: str
    valor: Decimal = Field(gt=Decimal("0.00"))


class PixDados(BaseModel):
    conta_origem: str
    conta_destino: str
    valor: Decimal = Field(gt=Decimal("0.00"))
    pin: str = Field(pattern=r"^\d{4}$")


# =============================================================================
# 3. ROTAS DA API (APENAS AS 5 ESSENCIAIS)
# =============================================================================
@app.post("/contas", status_code=201)
def criar_conta(entrada: NovaContaDados):
    """Cria uma nova conta bancária e salva no banco.json."""
    dados = carregar_banco()

    for conta in dados["contas"]:
        if conta["cpf"] == entrada.cpf:
            raise HTTPException(status_code=409, detail="Este CPF já possui uma conta.")

    novo_numero = str(random.randint(3000, 9999))
    nova_conta = {
        "numero_conta": novo_numero,
        "nome": entrada.nome,
        "cpf": entrada.cpf,
        "senha_hash": gerar_hash(entrada.senha),
        "pin_hash": gerar_hash(entrada.pin),
        "tentativas_pin": 0,
        "bloqueada": False,
        "saldo": "0.00",
    }
    dados["contas"].append(nova_conta)
    salvar_banco(dados)

    return {
        "mensagem": "Conta criada com sucesso!",
        "numero_conta": novo_numero,
        "nome": entrada.nome,
        "saldo": "0.00",
    }


@app.post("/login")
def fazer_login(entrada: LoginDados):
    """Autentica o cliente usando CPF e senha."""
    dados = carregar_banco()

    for conta in dados["contas"]:
        if conta["cpf"] == entrada.cpf and conta["senha_hash"] == gerar_hash(entrada.senha):
            return {
                "mensagem": f"Bem-vindo(a), {conta['nome']}!",
                "numero_conta": conta["numero_conta"],
                "nome": conta["nome"],
                "saldo": conta["saldo"],
            }

    raise HTTPException(status_code=401, detail="CPF ou senha incorretos.")


@app.get("/contas/{numero_conta}")
def consultar_extrato(numero_conta: str):
    """Retorna os dados da conta, o saldo atual e o histórico de transações."""
    dados = carregar_banco()
    conta = buscar_conta(dados, numero_conta)

    # Filtra apenas as transações em que esta conta participou
    historico = [
        t for t in dados["transacoes"]
        if t["conta_origem"] == numero_conta or t["conta_destino"] == numero_conta
    ]

    return {
        "numero_conta": conta["numero_conta"],
        "nome": conta["nome"],
        "saldo": conta["saldo"],
        "bloqueada": conta["bloqueada"],
        "extrato": historico,
    }


@app.post("/depositar")
def depositar(entrada: DepositoDados):
    """Adiciona dinheiro ao saldo de uma conta e registra no extrato."""
    dados = carregar_banco()
    conta = buscar_conta(dados, entrada.numero_conta)

    valor = formatar_moeda(entrada.valor)
    saldo_atual = Decimal(conta["saldo"])
    novo_saldo = formatar_moeda(saldo_atual + valor)

    conta["saldo"] = str(novo_saldo)
    dados["transacoes"].append(
        {
            "tipo": "DEPOSITO",
            "conta_origem": "-",
            "conta_destino": conta["numero_conta"],
            "valor": str(valor),
            "data": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
        }
    )
    salvar_banco(dados)

    return {
        "mensagem": "Depósito realizado com sucesso!",
        "valor_depositado": str(valor),
        "novo_saldo": str(novo_saldo),
    }


@app.post("/pix")
def transferir_pix(entrada: PixDados):
    """Transfere dinheiro entre contas via PIX após validar o PIN e o saldo."""
    if entrada.conta_origem == entrada.conta_destino:
        raise HTTPException(status_code=400, detail="Não é permitido enviar PIX para a própria conta.")

    dados = carregar_banco()
    origem = buscar_conta(dados, entrada.conta_origem)
    destino = buscar_conta(dados, entrada.conta_destino)

    # 1. Valida o PIN de 4 dígitos (bloqueia após 3 tentativas erradas)
    validar_pin(dados, origem, entrada.pin)

    # 2. Verifica se há saldo suficiente usando Decimal
    valor = formatar_moeda(entrada.valor)
    saldo_origem = Decimal(origem["saldo"])

    if saldo_origem < valor:
        raise HTTPException(status_code=422, detail="Saldo insuficiente para realizar o PIX.")

    # 3. Atualiza os saldos das duas contas e salva no banco.json
    origem["saldo"] = str(formatar_moeda(saldo_origem - valor))
    destino["saldo"] = str(formatar_moeda(Decimal(destino["saldo"]) + valor))

    dados["transacoes"].append(
        {
            "tipo": "PIX",
            "conta_origem": origem["numero_conta"],
            "conta_destino": destino["numero_conta"],
            "valor": str(valor),
            "data": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
        }
    )
    salvar_banco(dados)

    return {
        "mensagem": f"PIX de R$ {valor} enviado para {destino['nome']}!",
        "novo_saldo": origem["saldo"],
    }
