"""Ponto de entrada da API do BurguerJá (FastAPI).

Aqui só se cria o app e se registram os routers; as rotas ficam em app/routers/.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError

from . import db, seguranca
from .routers import (acompanhamento, auth, carrinho, cartoes, cupons, enderecos, pagamentos, pedidos,
                      saude, unidades)


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.inicializar()
    yield


app = FastAPI(title="BurguerJá API", lifespan=lifespan)
# O 422 de validação não repete o que o cliente enviou (número e CVV do cartão, RNF-12).
app.add_exception_handler(RequestValidationError, seguranca.erro_validacao_sem_entrada)

app.include_router(saude.router)
app.include_router(auth.router)
app.include_router(unidades.router)
app.include_router(carrinho.router)
app.include_router(cupons.router)
app.include_router(cartoes.router)
app.include_router(enderecos.router)
app.include_router(pedidos.router)
app.include_router(pagamentos.router)
app.include_router(acompanhamento.router)
