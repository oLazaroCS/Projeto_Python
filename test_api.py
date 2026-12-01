import pytest
from fastapi.testclient import TestClient
from main import app, criar_banco_inicial

cliente = TestClient(app)


@pytest.fixture(autouse=True)
def resetar_banco():
    """Antes de cada teste, reseta o arquivo banco.json para os valores originais."""
    criar_banco_inicial()


def test_deposito_e_extrato():
    """Testa se um depósito de R$ 500,00 aumenta o saldo da Alice de 2500.00 para 3000.00."""
    res = cliente.post("/depositar", json={"numero_conta": "1001", "valor": "500.00"})
    assert res.status_code == 200
    assert res.json()["novo_saldo"] == "3000.00"


def test_transferencia_pix():
    """Testa o envio de um PIX de R$ 300,00 da Alice (1001) para o Bruno (2002)."""
    res = cliente.post(
        "/pix",
        json={
            "conta_origem": "1001",
            "conta_destino": "2002",
            "valor": "300.00",
            "pin": "4826",
        },
    )
    assert res.status_code == 200
    assert res.json()["novo_saldo"] == "2200.00"

    # Confirma que o Bruno recebeu os R$ 300,00 (800 + 300 = 1100.00)
    conta_bruno = cliente.get("/contas/2002").json()
    assert conta_bruno["saldo"] == "1100.00"


def test_bloqueio_por_erro_de_pin():
    """Testa se errar o PIN 3 vezes seguidas bloqueia a conta (Erro 423)."""
    for _ in range(2):
        r = cliente.post(
            "/pix",
            json={"conta_origem": "1001", "conta_destino": "2002", "valor": "50.00", "pin": "0000"},
        )
        assert r.status_code == 401

    # Na 3ª tentativa errada, a conta é bloqueada
    r3 = cliente.post(
        "/pix",
        json={"conta_origem": "1001", "conta_destino": "2002", "valor": "50.00", "pin": "0000"},
    )
    assert r3.status_code == 423
