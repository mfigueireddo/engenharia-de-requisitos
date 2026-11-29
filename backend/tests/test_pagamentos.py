"""Pagamento do pedido com cartão salvo (UC28 passo 11, tela 08).

Regras testadas: RN-01, RN-02, RN-08, RNF-01, RNF-02, RNF-13, RNF-14, RNF-22,
RNF-26 e as três modalidades (decisão do grupo em 2026-11-29). Números de teste
do gateway simulado: 4111… aprova; 4000…0341 é salvo mas a cobrança é recusada;
4000…9995 é salvo mas o gateway não responde na cobrança.
"""

import sqlite3
import threading
import time

import pytest

from app import db
from app.integracoes import gateway_pagamento
from app.servicos import pagamentos
from conftest import produtos, unidade_id

VISA = "4111111111111111"
COBRANCA_RECUSADA = "4000000000000341"
COBRANCA_SEM_RESPOSTA = "4000000000009995"
CEP_PUC = "22451-900"  # dentro do raio da unidade Gávea


def _cartao(client, headers, numero=VISA):
    r = client.post("/api/cartoes", headers=headers,
                    json={"numero": numero, "nome": "ANA", "validade": "12/30", "cvv": "123"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _pedido(client, headers, banco=None, tipo="RETIRADA", unidade="BurguerJá Gávea"):
    """Monta a sacola e confirma o pedido (UC28); devolve o pedido criado."""
    produto_id = next(iter(produtos(client, unidade).values()))  # os cardápios variam por unidade
    r = client.post("/api/carrinho/itens", headers=headers, json={
        "unidade_id": unidade_id(client, unidade), "produto_id": produto_id, "quantidade": 2})
    assert r.status_code == 201, r.text
    endereco_id = None
    if tipo == "ENTREGA":
        cliente_id = client.get("/api/clientes/me", headers=headers).json()["id"]
        cur = banco.execute(
            "INSERT INTO endereco_cliente (cliente_id, logradouro, numero, complemento, bairro, cidade, estado, cep) "
            "VALUES (?, 'Rua Marquês de São Vicente', '225', NULL, 'Gávea', 'Rio de Janeiro', 'RJ', ?)",
            (cliente_id, CEP_PUC))
        banco.commit()
        endereco_id = cur.lastrowid
    escolha = {"tipo_atendimento": tipo, "endereco_id": endereco_id}
    previa = client.post("/api/pedidos/previa", headers=headers, json=escolha)
    assert previa.status_code == 200, previa.text
    r = client.post("/api/pedidos", headers=headers,
                    json={**escolha, "total_centavos": previa.json()["total_centavos"]})
    assert r.status_code == 201, r.text
    return r.json()


def _pagar(client, headers, pedido, cartao_id, total=None):
    return client.post(f"/api/pedidos/{pedido['id']}/pagamento", headers=headers,
                       json={"cartao_id": cartao_id,
                             "total_centavos": pedido["total_centavos"] if total is None else total})


def _pagamentos(banco, pedido_id):
    return [dict(l) for l in banco.execute(
        "SELECT g.status, g.valor_centavos, c.cartao_salvo_id, c.codigo_autorizacao "
        "FROM pagamento g JOIN pagamento_cartao c ON c.pagamento_id = g.id WHERE g.pedido_id = ? ORDER BY g.id",
        (pedido_id,))]


def _status(banco, pedido_id):
    return banco.execute("SELECT status FROM pedido WHERE id = ?", (pedido_id,)).fetchone()["status"]


@pytest.fixture
def bia(novo_cliente):
    return novo_cliente(email="bia@exemplo.com", nome="Bia")


# --- Fluxo principal nas três modalidades -----------------------------------------

@pytest.mark.parametrize("tipo, unidade", [
    ("RETIRADA", "BurguerJá Gávea"),
    ("DRIVE_THRU", "BurguerJá Botafogo"),
    ("ENTREGA", "BurguerJá Gávea"),
])
def test_rn08_pagamento_aprovado_marca_pedido_como_pago(client, ana, sgl, banco, tipo, unidade):
    pedido = _pedido(client, ana, banco, tipo, unidade)
    assert pedido["status"] == "RECEBIDO"
    cartao_id = _cartao(client, ana)

    r = _pagar(client, ana, pedido, cartao_id)
    assert r.status_code == 201, r.text
    pago = r.json()["pedido"]
    assert pago["status"] == "PAGO"
    assert [n["status"] for n in pago["notificacoes"]] == ["RECEBIDO", "PAGO"]  # RF-22
    [pagamento] = _pagamentos(banco, pedido["id"])
    assert pagamento["status"] == "APROVADO"
    assert pagamento["valor_centavos"] == pedido["total_centavos"]  # RNF-14
    assert pagamento["cartao_salvo_id"] == cartao_id
    assert pagamento["codigo_autorizacao"].startswith("AUT")


def test_rn01_pagamento_exige_login(client):
    assert client.post("/api/pedidos/1/pagamento", json={"cartao_id": 1, "total_centavos": 0}).status_code == 401


# --- RNF-02: no máximo uma cobrança por pedido ---------------------------------------

def test_rnf02_segundo_pagamento_do_mesmo_pedido_e_barrado(client, ana, sgl, banco, monkeypatch):
    chamadas = []
    original = gateway_pagamento.cobrar_cartao
    monkeypatch.setattr(gateway_pagamento, "cobrar_cartao",
                        lambda *a, **k: chamadas.append(a) or original(*a, **k))
    pedido = _pedido(client, ana)
    cartao_id = _cartao(client, ana)
    assert _pagar(client, ana, pedido, cartao_id).status_code == 201
    r = _pagar(client, ana, pedido, cartao_id)
    assert r.status_code == 409
    assert r.json()["detail"]["motivo"] == "pedido_ja_pago"
    assert len(chamadas) == 1
    assert [p["status"] for p in _pagamentos(banco, pedido["id"])] == ["APROVADO"]


def test_rnf02_dois_toques_ao_mesmo_tempo_cobram_uma_vez(client, ana, sgl, banco, monkeypatch):
    pedido = _pedido(client, ana)
    cartao_id = _cartao(client, ana)
    cliente_id = client.get("/api/clientes/me", headers=ana).json()["id"]
    chamadas = []

    def gateway_lento(token, valor, chave, **_):
        chamadas.append(chave)
        time.sleep(0.3)
        return gateway_pagamento.CobrancaAprovada("AUT000001")
    monkeypatch.setattr(gateway_pagamento, "cobrar_cartao", gateway_lento)

    resultados = []

    def tocar():
        conn = db.conectar()
        try:
            pagamentos.pagar_com_cartao(conn, cliente_id, pedido["id"], cartao_id, pedido["total_centavos"])
            resultados.append("pago")
        except pagamentos.ErroPagamento as e:
            resultados.append(e.motivo)
        finally:
            if conn.in_transaction:
                conn.rollback()
            conn.close()

    toques = [threading.Thread(target=tocar) for _ in range(2)]
    for t in toques:
        t.start()
    for t in toques:
        t.join()
    assert sorted(resultados) == ["pago", "pedido_ja_pago"]
    assert chamadas == [f"pedido-{pedido['id']}"]  # chave de idempotência = o pedido


def test_rnf02_esquema_barra_segundo_pagamento_aprovado(client, ana, sgl, banco):
    pedido = _pedido(client, ana)
    assert _pagar(client, ana, pedido, _cartao(client, ana)).status_code == 201
    with pytest.raises(sqlite3.IntegrityError):
        banco.execute("INSERT INTO pagamento (pedido_id, tipo, status, valor_centavos, data_hora) "
                      "VALUES (?, 'CARTAO', 'APROVADO', 1, '2026-11-29T00:00:00+00:00')", (pedido["id"],))


# --- Recusa e gateway fora do ar (RNF-01) ----------------------------------------------

def test_pagamento_recusado_fica_no_historico_e_pedido_continua_aguardando(client, ana, sgl, banco):
    pedido = _pedido(client, ana)
    recusa = _cartao(client, ana, COBRANCA_RECUSADA)
    r = _pagar(client, ana, pedido, recusa)
    assert r.status_code == 422
    assert r.json()["detail"]["motivo"] == "pagamento_recusado"
    assert "recusado" in r.json()["detail"]["mensagem"]
    assert _status(banco, pedido["id"]) == "RECEBIDO"
    assert [p["status"] for p in _pagamentos(banco, pedido["id"])] == ["RECUSADO"]  # RNF-22

    # O cliente tenta de novo com outro cartão e consegue.
    assert _pagar(client, ana, pedido, _cartao(client, ana)).status_code == 201
    assert [p["status"] for p in _pagamentos(banco, pedido["id"])] == ["RECUSADO", "APROVADO"]


def test_rnf01_gateway_sem_resposta_nao_marca_como_pago_nem_grava(client, ana, sgl, banco, monkeypatch):
    monkeypatch.setenv("BURGUERJA_TIMEOUT_INTEGRACOES", "0.2")
    pedido = _pedido(client, ana)
    r = _pagar(client, ana, pedido, _cartao(client, ana, COBRANCA_SEM_RESPOSTA))
    assert r.status_code == 503
    assert r.json()["detail"]["motivo"] == "gateway_indisponivel"
    assert "mais tarde" in r.json()["detail"]["mensagem"]
    assert _status(banco, pedido["id"]) == "RECEBIDO"
    assert _pagamentos(banco, pedido["id"]) == []


# --- Valores e dados de outro cliente --------------------------------------------------

def test_rnf26_total_diferente_do_mostrado_nao_cobra(client, ana, sgl, banco, monkeypatch):
    monkeypatch.setattr(gateway_pagamento, "cobrar_cartao",
                        lambda *a, **k: pytest.fail("o gateway não devia ser chamado"))
    pedido = _pedido(client, ana)
    r = _pagar(client, ana, pedido, _cartao(client, ana), total=1)
    assert r.status_code == 409
    assert r.json()["detail"]["motivo"] == "valores_mudaram"
    assert _pagamentos(banco, pedido["id"]) == []


def test_rnf13_pedido_ou_cartao_de_outro_cliente_responde_404(client, ana, bia, sgl, banco):
    pedido_ana = _pedido(client, ana)
    cartao_ana = _cartao(client, ana)
    cartao_bia = _cartao(client, bia)
    r = _pagar(client, bia, pedido_ana, cartao_bia)  # pedido da Ana, pago pela Bia
    assert r.status_code == 404 and r.json()["detail"]["motivo"] == "pedido_nao_encontrado"
    r = _pagar(client, ana, pedido_ana, cartao_bia)  # cartão da Bia no pedido da Ana
    assert r.status_code == 404 and r.json()["detail"]["motivo"] == "cartao_nao_encontrado"
    assert _pagamentos(banco, pedido_ana["id"]) == []
    assert _pagar(client, ana, pedido_ana, cartao_ana).status_code == 201


def test_pedido_cancelado_nao_pode_ser_pago(client, ana, sgl, banco):
    pedido = _pedido(client, ana)
    banco.execute("INSERT INTO notificacao (pedido_id, status, titulo, mensagem, data_hora) "
                  "VALUES (?, 'CANCELADO', 'Cancelado', 'Cancelado', '2026-11-29T00:00:00+00:00')",
                  (pedido["id"],))
    banco.commit()
    r = _pagar(client, ana, pedido, _cartao(client, ana))
    assert r.status_code == 409
    assert r.json()["detail"]["motivo"] == "pedido_nao_pode_ser_pago"


# --- Esquema (RNF-21, RNF-22, RNF-13) --------------------------------------------------

def test_rnf22_pagamento_nunca_e_apagado(client, ana, sgl, banco):
    pedido = _pedido(client, ana)
    assert _pagar(client, ana, pedido, _cartao(client, ana)).status_code == 201
    with pytest.raises(sqlite3.IntegrityError):
        banco.execute("DELETE FROM pagamento")


def test_rnf13_esquema_barra_cartao_de_outro_cliente_no_pagamento(client, ana, bia, sgl, banco):
    pedido = _pedido(client, ana)
    cartao_bia = _cartao(client, bia)
    cur = banco.execute("INSERT INTO pagamento (pedido_id, tipo, status, valor_centavos, data_hora) "
                        "VALUES (?, 'CARTAO', 'RECUSADO', 1, '2026-11-29T00:00:00+00:00')", (pedido["id"],))
    with pytest.raises(sqlite3.IntegrityError):
        banco.execute("INSERT INTO pagamento_cartao (pagamento_id, cartao_salvo_id, tipo_cartao) "
                      "VALUES (?, ?, 'CREDITO')", (cur.lastrowid, cartao_bia))
