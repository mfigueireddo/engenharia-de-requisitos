"""UC32 — Cadastrar e Remover Cartão (RF-24 a RF-28, E1, E2, A1, RNF-12, RNF-13).

O Gateway de Pagamento é simulado (app/integracoes/gateway_pagamento.py), com
números de teste: 4111 1111 1111 1111 aprova, 4000 0000 0000 0002 recusa,
4000 0000 0000 0119 não responde. O relógio dos testes está em 2026-11-18.
"""

import functools
import logging
import sqlite3

import pytest

from app.integracoes import gateway_pagamento
from app.integracoes.base import IntegracaoIndisponivel

VISA = "4111111111111111"
MASTER = "5555555555554444"
RECUSADO = "4000000000000002"
SEM_RESPOSTA = "4000000000000119"
CVV = "737"


def _cartao(numero=VISA, nome="ANA SILVA", validade="12/30", cvv=CVV, **extra):
    return {"numero": numero, "nome": nome, "validade": validade, "cvv": cvv, **extra}


def _cadastrar(client, cabecalho, **dados):
    return client.post("/api/cartoes", json=_cartao(**dados), headers=cabecalho)


def _linhas_cartao(banco):
    return [dict(l) for l in banco.execute("SELECT * FROM cartao_salvo").fetchall()]


def _tudo_do_banco(banco) -> str:
    """Todo o conteúdo do banco como texto, para procurar dados que não podem estar lá."""
    tabelas = [n for (n,) in banco.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    return "\n".join(str(tuple(l)) for t in tabelas for l in banco.execute(f"SELECT * FROM {t}"))


def _valores_legiveis(banco) -> list[str]:
    """Valores de texto do banco, sem tokens, hashes e datas: um CVV de 3 dígitos
    pode aparecer por acaso dentro de um hash aleatório (teste instável)."""
    import re
    tabelas = [n for (n,) in banco.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    valores = [str(v) for t in tabelas for l in banco.execute(f"SELECT * FROM {t}") for v in tuple(l) if v is not None]
    aleatorio = re.compile(r"^(tok_\w+|[0-9a-f]{32,}|\$2[aby]\$.+|\d{4}-\d{2}-\d{2}T.*)$")
    return [v for v in valores if not aleatorio.match(v)]


@pytest.fixture
def bia(novo_cliente):
    return novo_cliente(email="bia@exemplo.com", nome="Bia")


@pytest.fixture
def gateway_nao_deve_ser_chamado(monkeypatch):
    def falha(*_, **__):
        raise AssertionError("o gateway não devia ter sido chamado")
    monkeypatch.setattr(gateway_pagamento, "tokenizar_cartao", falha)


def _trocar_transporte(monkeypatch, transporte):
    original = gateway_pagamento.tokenizar_cartao
    monkeypatch.setattr(gateway_pagamento, "tokenizar_cartao",
                        functools.partial(original, transporte=transporte))


# --- Fluxo principal ----------------------------------------------------------

def test_uc32_cadastrar_cartao_aprovado_aparece_na_lista_como_bandeira_final(client, ana, relogio):
    r = _cadastrar(client, ana)
    assert r.status_code == 201, r.text
    cartao = r.json()
    assert cartao["bandeira"] == "Visa"
    assert cartao["ultimos_4_digitos"] == "1111"
    assert cartao["validade"] == "12/30"
    assert cartao["descricao"] == "Visa final 1111"  # UC32 passo 8

    lista = client.get("/api/cartoes", headers=ana).json()
    assert [c["descricao"] for c in lista] == ["Visa final 1111"]


def test_uc32_numero_com_espacos_e_aceito(client, ana, relogio):
    r = _cadastrar(client, ana, numero="5555 5555 5555 4444")
    assert r.status_code == 201, r.text
    assert r.json()["descricao"] == "Mastercard final 4444"


def test_rn01_cartoes_exigem_login(client):
    assert client.get("/api/cartoes").status_code == 401
    assert client.post("/api/cartoes", json=_cartao()).status_code == 401
    assert client.delete("/api/cartoes/1").status_code == 401


# --- RF-24 / RNF-12: só token, 4 dígitos, bandeira e validade ------------------

def test_rf24_guarda_apenas_token_ultimos_digitos_bandeira_e_validade(client, ana, banco, relogio):
    assert _cadastrar(client, ana).status_code == 201
    [linha] = _linhas_cartao(banco)
    assert set(linha) == {"id", "cliente_id", "ultimos_4_digitos", "bandeira", "validade",
                          "token_gateway", "impressao_digital", "apelido"}  # extras: decisões do grupo
    assert linha["ultimos_4_digitos"] == "1111"
    assert linha["token_gateway"].startswith("tok_")

    conteudo = _tudo_do_banco(banco)
    assert VISA not in conteudo
    assert all(CVV not in v for v in _valores_legiveis(banco))
    assert "ANA SILVA" not in conteudo  # o nome do titular não é gravado (decisão de 2026-11-26)


def test_rf24_resposta_da_api_nao_mostra_token_numero_nem_cvv(client, ana, relogio):
    r = _cadastrar(client, ana)
    lista = client.get("/api/cartoes", headers=ana)
    for texto in (r.text, lista.text):
        assert VISA not in texto and CVV not in texto
        assert "tok_" not in texto and "impressao" not in texto


def test_token_do_gateway_e_aleatorio(client, ana, bia, banco, relogio):
    assert _cadastrar(client, ana).status_code == 201
    assert _cadastrar(client, bia).status_code == 201
    tokens = {l["token_gateway"] for l in _linhas_cartao(banco)}
    assert len(tokens) == 2


def test_rnf12_numero_e_cvv_nao_aparecem_em_erros_nem_em_log(client, ana, relogio, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    monkeypatch.setenv("BURGUERJA_TIMEOUT_INTEGRACOES", "0.2")
    respostas = [
        _cadastrar(client, ana, numero=RECUSADO),                       # E2 recusado
        _cadastrar(client, ana, numero=SEM_RESPOSTA),                   # E2 sem resposta
        _cadastrar(client, ana, numero="4111111111111112"),             # Luhn inválido
        _cadastrar(client, ana, nome=""),                               # E1
        client.post("/api/cartoes", headers=ana,                        # 422 do FastAPI
                    json={**_cartao(numero=RECUSADO), "cvv": 737}),
    ]
    for r in respostas:
        assert r.status_code >= 400
        for sensivel in (RECUSADO, SEM_RESPOSTA, "4111111111111112", CVV):
            assert sensivel not in r.text
    for sensivel in (VISA, RECUSADO, SEM_RESPOSTA, "4111111111111112", CVV):
        assert sensivel not in caplog.text


def test_rnf12_falha_no_transporte_nao_repete_o_numero(client, ana, relogio, monkeypatch):
    def quebrado(dados):
        raise ConnectionError(f"falhou ao enviar {dados['numero']} cvv {dados['cvv']}")
    _trocar_transporte(monkeypatch, quebrado)
    with pytest.raises(IntegracaoIndisponivel) as erro:
        gateway_pagamento.tokenizar_cartao(VISA, "ANA", "12/30", CVV)
    assert VISA not in str(erro.value) and CVV not in str(erro.value)
    assert erro.value.__suppress_context__  # a exceção original não vai para o log

    r = _cadastrar(client, ana)
    assert r.status_code == 503
    assert VISA not in r.text and CVV not in r.text


def test_rnf12_validacao_do_fastapi_nao_devolve_o_que_foi_enviado(client, ana):
    r = client.post("/api/cartoes", headers=ana, json={**_cartao(), "cvv": 737, "numero": ["x"]})
    assert r.status_code == 422
    assert all("input" not in e for e in r.json()["detail"])
    assert "737" not in r.text


# --- RF-25 / E2: só salva depois do gateway ---------------------------------------

def test_rf25_e2_cartao_recusado_nao_salva_nada(client, ana, banco, relogio):
    r = _cadastrar(client, ana, numero=RECUSADO)
    assert r.status_code == 422
    assert r.json()["detail"]["motivo"] == "cartao_recusado"
    assert "recusado" in r.json()["detail"]["mensagem"]
    assert _linhas_cartao(banco) == []
    assert client.get("/api/cartoes", headers=ana).json() == []


def test_rf25_e2_gateway_sem_resposta_nao_salva_e_pede_para_tentar_mais_tarde(
        client, ana, banco, relogio, monkeypatch):
    monkeypatch.setenv("BURGUERJA_TIMEOUT_INTEGRACOES", "0.2")
    r = _cadastrar(client, ana, numero=SEM_RESPOSTA)
    assert r.status_code == 503
    assert r.json()["detail"]["motivo"] == "gateway_indisponivel"
    assert "mais tarde" in r.json()["detail"]["mensagem"]  # RNF-01
    assert _linhas_cartao(banco) == []


def test_rf25_e2_gateway_com_resposta_estranha_nao_salva(client, ana, banco, relogio, monkeypatch):
    _trocar_transporte(monkeypatch, lambda _: {"aprovado": True, "token": "tok_x"})
    assert _cadastrar(client, ana).status_code == 503
    assert _linhas_cartao(banco) == []


@pytest.mark.parametrize("dados, campo", [
    ({"numero": "4111111111111112"}, "numero"),        # Luhn
    ({"numero": "6011111111111117"}, "numero"),        # bandeira não aceita pelo gateway simulado
    ({"validade": "13/30"}, "validade"),
    ({"validade": "10/26"}, "validade"),               # vencido (relógio em 11/2026)
    ({"cvv": "12"}, "cvv"),
])
def test_rf25_e2_recusa_do_gateway_aponta_o_campo(client, ana, banco, relogio, dados, campo):
    r = _cadastrar(client, ana, **dados)
    assert r.status_code == 422
    detalhe = r.json()["detail"]
    assert detalhe["motivo"] == "cartao_recusado"
    assert list(detalhe["campos"]) == [campo]
    assert _linhas_cartao(banco) == []


def test_cartao_que_vence_no_mes_atual_ainda_vale(client, ana, relogio):
    assert _cadastrar(client, ana, validade="11/26").status_code == 201


# --- E1: campos não preenchidos -----------------------------------------------

def test_e1_campos_vazios_sao_apontados_e_nada_vai_ao_gateway(client, ana, banco, gateway_nao_deve_ser_chamado):
    r = client.post("/api/cartoes", headers=ana, json={"numero": VISA, "nome": "   "})
    assert r.status_code == 422
    detalhe = r.json()["detail"]
    assert detalhe["motivo"] == "campos_vazios"
    assert set(detalhe["campos"]) == {"nome", "validade", "cvv"}
    assert _linhas_cartao(banco) == []


# --- Cartão repetido (decisão do grupo, 2026-11-25) --------------------------------

def test_mesmo_cartao_duas_vezes_no_mesmo_cliente_e_barrado(client, ana, banco, relogio):
    assert _cadastrar(client, ana).status_code == 201
    r = _cadastrar(client, ana, numero="4111 1111 1111 1111", validade="01/31", cvv="123")
    assert r.status_code == 409
    assert r.json()["detail"]["mensagem"] == "Esse cartão já está salvo."
    assert len(_linhas_cartao(banco)) == 1


def test_mesmo_cartao_em_clientes_diferentes_e_permitido(client, ana, bia, relogio):
    assert _cadastrar(client, ana).status_code == 201
    assert _cadastrar(client, bia).status_code == 201


def test_esquema_barra_impressao_digital_repetida_no_mesmo_cliente(client, ana, banco, relogio):
    assert _cadastrar(client, ana).status_code == 201
    [linha] = _linhas_cartao(banco)
    with pytest.raises(sqlite3.IntegrityError):
        banco.execute(
            "INSERT INTO cartao_salvo (cliente_id, ultimos_4_digitos, bandeira, validade, token_gateway, impressao_digital)"
            " VALUES (?, '1111', 'Visa', '12/30', 'tok_outro', ?)",
            (linha["cliente_id"], linha["impressao_digital"]))


# --- RF-26: zero ou mais cartões ----------------------------------------------------

def test_rf26_cliente_pode_ter_zero_ou_mais_cartoes(client, ana, relogio):
    assert client.get("/api/cartoes", headers=ana).json() == []
    assert _cadastrar(client, ana).status_code == 201
    assert _cadastrar(client, ana, numero=MASTER).status_code == 201
    descricoes = [c["descricao"] for c in client.get("/api/cartoes", headers=ana).json()]
    assert descricoes == ["Visa final 1111", "Mastercard final 4444"]


# --- A1: remover cartão; RNF-13: cartão de outro cliente ----------------------------

def test_a1_remover_cartao_retira_da_lista(client, ana, relogio):
    cartao = _cadastrar(client, ana).json()
    assert client.delete(f"/api/cartoes/{cartao['id']}", headers=ana).status_code == 204
    assert client.get("/api/cartoes", headers=ana).json() == []
    assert client.delete(f"/api/cartoes/{cartao['id']}", headers=ana).status_code == 404


def test_rnf13_cartao_de_outro_cliente_nao_aparece_nem_pode_ser_removido(client, ana, bia, relogio):
    cartao = _cadastrar(client, ana).json()
    assert client.get("/api/cartoes", headers=bia).json() == []
    assert client.delete(f"/api/cartoes/{cartao['id']}", headers=bia).status_code == 404
    assert [c["id"] for c in client.get("/api/cartoes", headers=ana).json()] == [cartao["id"]]


def test_rf27_remover_cartao_nao_apaga_pagamentos(client, ana, sgl, banco):
    from test_pagamentos import _cartao as cadastrar, _pagar, _pedido
    pedido = _pedido(client, ana)
    cartao_id = cadastrar(client, ana)
    assert _pagar(client, ana, pedido, cartao_id).status_code == 201
    assert client.delete(f"/api/cartoes/{cartao_id}", headers=ana).status_code == 204
    [pagamento] = banco.execute(
        "SELECT g.status, c.cartao_salvo_id FROM pagamento g JOIN pagamento_cartao c ON c.pagamento_id = g.id "
        "WHERE g.pedido_id = ?", (pedido["id"],)).fetchall()
    assert (pagamento["status"], pagamento["cartao_salvo_id"]) == ("APROVADO", None)  # ON DELETE SET NULL


# --- RF-28 / RN-13: excluir a conta exclui os cartões ---------------------------------

def test_rf28_excluir_cliente_exclui_cartoes(client, ana, banco, relogio):
    assert _cadastrar(client, ana).status_code == 201
    [linha] = _linhas_cartao(banco)
    banco.execute("DELETE FROM cliente WHERE id = ?", (linha["cliente_id"],))
    banco.commit()
    assert _linhas_cartao(banco) == []


# --- Gateway simulado (RNF-19) --------------------------------------------------------

def test_gateway_simulado_devolve_token_bandeira_digitos_e_impressao(relogio):
    a = gateway_pagamento.tokenizar_cartao(VISA, "ANA", "12/30", CVV)
    b = gateway_pagamento.tokenizar_cartao("4111 1111 1111 1111", "ANA", "01/29", "999")
    assert (a.bandeira, a.ultimos_4_digitos) == ("Visa", "1111")
    assert a.token != b.token
    assert a.impressao_digital == b.impressao_digital  # mesmo cartão
    amex = gateway_pagamento.tokenizar_cartao("378282246310005", "ANA", "12/30", "1234")
    assert amex.bandeira == "American Express"


def test_gateway_simulado_numero_sem_resposta_estoura_tempo_limite(relogio):
    with pytest.raises(IntegracaoIndisponivel):
        gateway_pagamento.tokenizar_cartao(SEM_RESPOSTA, "ANA", "12/30", CVV, tempo_limite=0.1)


# --- Apelido opcional (decisão do grupo em 2026-11-26; fora da ERS) ----------------

def test_apelido_informado_e_salvo_e_devolvido(client, ana, banco, relogio):
    r = _cadastrar(client, ana, apelido="  Cartão da empresa  ")
    assert r.status_code == 201, r.text
    assert r.json()["apelido"] == "Cartão da empresa"
    assert r.json()["descricao"] == "Visa final 1111"
    assert client.get("/api/cartoes", headers=ana).json()[0]["apelido"] == "Cartão da empresa"


@pytest.mark.parametrize("apelido", [None, "", "   "])
def test_apelido_vazio_fica_nulo_e_nao_usa_o_nome_do_titular(client, ana, banco, relogio, apelido):
    extra = {} if apelido is None else {"apelido": apelido}
    r = _cadastrar(client, ana, **extra)
    assert r.status_code == 201, r.text
    assert r.json()["apelido"] is None
    assert r.json()["descricao"] == "Visa final 1111"  # a tela mostra isto no lugar do apelido
    assert [l["apelido"] for l in _linhas_cartao(banco)] == [None]
    assert "ANA SILVA" not in _tudo_do_banco(banco)


def test_apelido_longo_e_apontado_e_nada_vai_ao_gateway(client, ana, banco, gateway_nao_deve_ser_chamado):
    r = _cadastrar(client, ana, apelido="x" * 31)
    assert r.status_code == 422
    assert list(r.json()["detail"]["campos"]) == ["apelido"]
    assert _linhas_cartao(banco) == []


def test_apelido_nao_pode_conter_o_numero_do_cartao(client, ana, banco, gateway_nao_deve_ser_chamado):
    r = _cadastrar(client, ana, apelido="meu 4111-1111-1111-1111")
    assert r.status_code == 422
    assert list(r.json()["detail"]["campos"]) == ["apelido"]
    assert VISA not in r.text
    assert _linhas_cartao(banco) == []


def test_banco_antigo_sem_apelido_e_recusado(banco_temporario):
    from app import db
    conn = sqlite3.connect(banco_temporario)
    conn.execute("CREATE TABLE cartao_salvo (id INTEGER PRIMARY KEY)")
    conn.close()
    with pytest.raises(RuntimeError, match="apelido"):
        db.inicializar()
