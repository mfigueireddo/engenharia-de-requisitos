"""Pagamento de pedido com cartão salvo (UC28 passo 11, tela 08).

Regras (decisões do grupo em 2026-11-29; ver registro da sessão):
- Vale para as três modalidades: entrega, retirada e drive-thru (UC28 passo 11).
- Só cartão salvo (UC32); Pix e pontos ficam para depois. O envio ao SGL depois
  de PAGO (RN-08) também fica para depois.
- O valor cobrado é o total calculado no servidor (RNF-14) e tem de ser igual ao
  que o cliente viu (RNF-26).
- O pedido só passa a PAGO com a aprovação do gateway (RN-08, RNF-01): a
  notificação PAGO é registrada e o trigger do esquema atualiza o status (RF-20, RF-22).
- No máximo uma cobrança aprovada por pedido (RNF-02): a requisição trava o
  banco para escrita (BEGIN IMMEDIATE) antes de falar com o gateway. Assim, um
  segundo toque em "Pagar" espera o primeiro terminar e encontra o pedido pago.
  O índice único `pagamento_um_aprovado_por_pedido` garante o mesmo no esquema, e
  a chave de idempotência `pedido-<id>` vai junto para o gateway.
- Recusa: o pagamento RECUSADO fica no histórico (RNF-22) e o pedido segue
  aguardando pagamento. Gateway sem resposta: nada é gravado e o cliente é
  avisado para tentar mais tarde (RNF-01).
"""

import sqlite3

from ..integracoes import gateway_pagamento
from ..integracoes.base import IntegracaoIndisponivel
from .. import relogio
from . import acompanhamento, checkout


class ErroPagamento(Exception):
    def __init__(self, status: int, motivo: str, mensagem: str):
        super().__init__(mensagem)
        self.status, self.motivo, self.mensagem = status, motivo, mensagem


def _registrar(conn: sqlite3.Connection, pedido_id: int, cartao_id: int, status: str,
               valor: int, codigo_autorizacao: str | None) -> int:
    cur = conn.execute(
        "INSERT INTO pagamento (pedido_id, tipo, status, valor_centavos, data_hora) "
        "VALUES (?, 'CARTAO', ?, ?, ?)",
        (pedido_id, status, valor, relogio.para_texto(relogio.agora())))
    conn.execute(
        "INSERT INTO pagamento_cartao (pagamento_id, cartao_salvo_id, tipo_cartao, codigo_autorizacao) "
        "VALUES (?, ?, 'CREDITO', ?)",  # o app só salva cartão de crédito (ERS 1.2)
        (cur.lastrowid, cartao_id, codigo_autorizacao))
    return cur.lastrowid


def pagar_com_cartao(conn: sqlite3.Connection, cliente_id: int, pedido_id: int,
                     cartao_id: int, total_mostrado: int) -> dict:
    """Cobra o pedido no cartão salvo. Devolve o pedido e a notificação PAGO.

    Levanta ErroPagamento (404, 409, 422 ou 503). Faz o próprio commit, para a
    recusa ficar no histórico mesmo com o erro devolvido ao cliente.
    """
    if conn.in_transaction:
        conn.commit()
    conn.execute("BEGIN IMMEDIATE")  # RNF-02: uma cobrança por vez no banco

    pedido = conn.execute(
        "SELECT id, status FROM pedido WHERE id = ? AND cliente_id = ?", (pedido_id, cliente_id)
    ).fetchone()
    if pedido is None:  # RN-02, RNF-13: pedido de outro cliente responde como inexistente
        raise ErroPagamento(404, "pedido_nao_encontrado", "Pedido não encontrado.")
    if conn.execute(
        "SELECT 1 FROM pagamento WHERE pedido_id = ? AND status IN ('PENDENTE', 'APROVADO')", (pedido_id,)
    ).fetchone():
        raise ErroPagamento(409, "pedido_ja_pago", "Este pedido já foi pago.")
    if pedido["status"] != "RECEBIDO":
        raise ErroPagamento(409, "pedido_nao_pode_ser_pago", "Este pedido não pode mais ser pago.")

    cartao = conn.execute(
        "SELECT token_gateway, bandeira, ultimos_4_digitos, apelido FROM cartao_salvo "
        "WHERE id = ? AND cliente_id = ?", (cartao_id, cliente_id)
    ).fetchone()
    if cartao is None:
        raise ErroPagamento(404, "cartao_nao_encontrado", "Cartão não encontrado. Escolha outro cartão.")

    total = checkout.pedido_publico(conn, pedido_id)["total_centavos"]  # RNF-14
    if total != total_mostrado:  # RNF-26
        raise ErroPagamento(409, "valores_mudaram",
                            "O valor do pedido mudou. Confira o total antes de pagar.")

    try:
        cobranca = gateway_pagamento.cobrar_cartao(cartao["token_gateway"], total, f"pedido-{pedido_id}")
    except gateway_pagamento.CartaoRecusado as e:
        _registrar(conn, pedido_id, cartao_id, "RECUSADO", total, None)
        conn.commit()
        raise ErroPagamento(422, "pagamento_recusado", e.mensagem) from None
    except IntegracaoIndisponivel:  # RNF-01: não marca como pago e nada é gravado
        raise ErroPagamento(
            503, "gateway_indisponivel",
            "Não conseguimos falar com o gateway de pagamento. Seu pedido continua "
            "aguardando o pagamento; tente de novo mais tarde.") from None

    _registrar(conn, pedido_id, cartao_id, "APROVADO", total, cobranca.codigo_autorizacao)
    descricao = f"{cartao['bandeira']} final {cartao['ultimos_4_digitos']}"
    notificacao, avisar = acompanhamento.registrar_notificacao(  # RF-20, RF-22, RN-08
        conn, pedido_id, "PAGO", "Pagamento aprovado",
        f"Pagamento aprovado no cartão {descricao}.", None)
    conn.commit()
    return {"pedido": checkout.pedido_publico(conn, pedido_id),
            "notificacao": notificacao, "avisar": avisar}
