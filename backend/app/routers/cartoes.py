"""UC32 — Cadastrar e Remover Cartão.

Rotas:
- `GET /api/cartoes`: cartões salvos do cliente logado (lista da tela "Meus cartões").
- `POST /api/cartoes`: cadastra um cartão (fluxo principal, E1, E2).
- `DELETE /api/cartoes/{id}`: remove um cartão (A1; a confirmação é feita na tela).

Exige login (RN-01) e só enxerga os cartões do próprio cliente (RN-02, RNF-13).
Os erros devolvem `{motivo, mensagem, campos}` e nunca repetem o número nem o
CVV (RNF-12); o 422 de validação do FastAPI também não (ver
`seguranca.erro_validacao_sem_entrada`).
"""

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel

from .. import seguranca
from ..servicos import cartoes

router = APIRouter(prefix="/api/cartoes", tags=["cadastrar e remover cartão (UC32)"])


class CartaoEntrada(BaseModel):
    # Vazios por padrão: quem confere os campos (E1) é o serviço, para apontar
    # cada um com a mensagem certa.
    numero: str = ""
    nome: str = ""
    validade: str = ""
    cvv: str = ""
    apelido: str | None = None  # opcional; fora da ERS (decisão do grupo em 2026-11-26)


def _http(e: cartoes.ErroCartao) -> HTTPException:
    return HTTPException(e.status, {"motivo": e.motivo, "mensagem": e.mensagem, "campos": e.campos})


@router.get("")
def meus_cartoes(cliente=Depends(seguranca.cliente_atual),
                 conn: sqlite3.Connection = Depends(seguranca.conexao)):
    return cartoes.listar(conn, cliente["id"])


@router.post("", status_code=201)
def cadastrar_cartao(entrada: CartaoEntrada,
                     cliente=Depends(seguranca.cliente_atual),
                     conn: sqlite3.Connection = Depends(seguranca.conexao)):
    try:
        return cartoes.cadastrar(conn, cliente["id"], entrada.model_dump())
    except cartoes.ErroCartao as e:
        raise _http(e) from None


@router.delete("/{cartao_id}", status_code=204)
def remover_cartao(cartao_id: int,
                   cliente=Depends(seguranca.cliente_atual),
                   conn: sqlite3.Connection = Depends(seguranca.conexao)):
    try:
        cartoes.remover(conn, cliente["id"], cartao_id)
    except cartoes.ErroCartao as e:
        raise _http(e) from None
    return Response(status_code=204)
