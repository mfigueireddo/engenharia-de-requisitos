"""Pagamento do pedido com cartão salvo (UC28 passo 11, tela 08).

Rota:
- `POST /api/pedidos/{id}/pagamento` com `{cartao_id, total_centavos}`: cobra o
  pedido no cartão pelo Gateway de Pagamento (simulado). Respostas: 201 pago;
  404 pedido ou cartão de outro cliente/inexistente; 409 já pago, não pagável
  ou total diferente do mostrado; 422 recusado; 503 gateway sem resposta.

Exige login (RN-01). Regras em `servicos/pagamentos.py`.
"""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from .. import db, seguranca
from ..servicos import acompanhamento, pagamentos

router = APIRouter(prefix="/api/pedidos", tags=["pagamento do pedido (UC28, tela 08)"])


class PagamentoEntrada(BaseModel):
    cartao_id: int
    total_centavos: int = Field(ge=0)  # o total que o cliente viu (RNF-26)


def _pagar(cliente_id: int, pedido_id: int, entrada: PagamentoEntrada) -> dict:
    # Conexão própria (como o webhook do UC31): o serviço faz os commits.
    conn = db.conectar()
    try:
        return pagamentos.pagar_com_cartao(conn, cliente_id, pedido_id, entrada.cartao_id,
                                           entrada.total_centavos)
    finally:
        if conn.in_transaction:
            conn.rollback()
        conn.close()


@router.post("/{pedido_id}/pagamento", status_code=201)
async def pagar(pedido_id: int, entrada: PagamentoEntrada, cliente=Depends(seguranca.cliente_atual)):
    try:
        resultado = await run_in_threadpool(_pagar, cliente["id"], pedido_id, entrada)
    except pagamentos.ErroPagamento as e:
        raise HTTPException(e.status, {"motivo": e.motivo, "mensagem": e.mensagem}) from None
    # Quem estiver acompanhando o pedido (UC31) recebe o PAGO na hora.
    await acompanhamento.conexoes.publicar(pedido_id, {
        "tipo": "status_atualizado", "avisar": resultado["avisar"], "notificacao": resultado["notificacao"]})
    return {"pedido": resultado["pedido"], "notificacao": resultado["notificacao"]}
