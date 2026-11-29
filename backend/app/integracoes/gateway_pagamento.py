"""Cliente do Gateway de Pagamento, simulado.

O gateway é sistema externo (ERS 2.3, 3.3). No cadastro de cartão (UC32,
passos 5 e 6) o BurguerJá envia os dados digitados e recebe um token, a
bandeira e os 4 últimos dígitos, ou uma recusa. No pagamento de um pedido
(UC28 passo 11, tela 08) envia o token e o valor e recebe a aprovação (com um
código de autorização) ou a recusa da transação (ERS 3.3).

Este módulo faz o papel do gateway: todas as checagens do cartão (número pelo
algoritmo de Luhn, bandeira, validade, CVV) ficam aqui dentro, não no
BurguerJá (decisão do grupo em 2026-11-25; a ERS não dá essas regras ao
sistema). O gateway também devolve uma "impressão digital" (HMAC do número),
usada pelo BurguerJá só para barrar o mesmo cartão duas vezes no mesmo cliente.

Números de teste (dados_simulados/gateway_cartoes.json):
- 4111 1111 1111 1111 (Visa) e 5555 5555 5555 4444 (Mastercard): aprovados;
- 4000 0000 0000 0002: recusado;
- 4000 0000 0000 0119: o gateway não responde (estoura o tempo limite).
- 4000 0000 0000 0341: é salvo, mas toda cobrança com ele é recusada;
- 4000 0000 0000 9995: é salvo, mas o gateway não responde na cobrança.

Toda chamada tem tempo limite e tratamento de erro (RNF-19). O número completo
e o CVV nunca aparecem em mensagens de erro nem em exceções (RNF-12).
"""

import hashlib
import hmac
import json
import re
import secrets
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .. import relogio
from .base import IntegracaoIndisponivel, chamar_com_tempo_limite, tempo_limite_padrao

SISTEMA = "Gateway de Pagamento"
ARQUIVO_SIMULADO = Path(__file__).resolve().parent / "dados_simulados" / "gateway_cartoes.json"

# Chave interna do gateway simulado para calcular a impressão digital. Num
# gateway real ela fica só do lado dele; aqui é uma constante de simulação.
_CHAVE_IMPRESSAO_SIMULADA = b"gateway-simulado-burguerja"

Transporte = Callable[[dict], object]
"""Função que "fala" com o gateway: recebe os dados do cartão e devolve a
resposta bruta (JSON decodificado). Os testes trocam para simular falhas."""


@dataclass(frozen=True)
class CartaoTokenizado:
    token: str
    bandeira: str
    ultimos_4_digitos: str
    impressao_digital: str


@dataclass(frozen=True)
class CobrancaAprovada:
    codigo_autorizacao: str


class CartaoRecusado(Exception):
    """O gateway respondeu e recusou o cartão (UC32 E2).

    `campo` indica o campo do formulário ligado à recusa ("numero", "validade",
    "cvv"), ou None quando a recusa é geral.
    """

    def __init__(self, mensagem: str, campo: str | None = None):
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.campo = campo


# ---------------------------------------------------------------------------
# Gateway simulado
# ---------------------------------------------------------------------------

def _luhn_valido(numero: str) -> bool:
    soma = 0
    for i, d in enumerate(reversed(numero)):
        n = int(d)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        soma += n
    return soma % 10 == 0


def _bandeira(numero: str) -> str | None:
    if numero[0] == "4" and len(numero) in (13, 16, 19):
        return "Visa"
    if len(numero) == 16 and (51 <= int(numero[:2]) <= 55 or 2221 <= int(numero[:4]) <= 2720):
        return "Mastercard"
    if len(numero) == 15 and numero[:2] in ("34", "37"):
        return "American Express"
    return None


def _recusa(mensagem: str, campo: str | None = None) -> dict:
    return {"aprovado": False, "mensagem": mensagem, "campo": campo}


def _transporte_simulado(dados: dict) -> object:
    testes = json.loads(ARQUIVO_SIMULADO.read_text(encoding="utf-8"))
    numero = re.sub(r"[ .-]", "", dados["numero"])

    if numero in testes["sem_resposta"]:
        time.sleep(tempo_limite_padrao() + 1)  # passa do tempo limite de quem chama
        return _recusa("sem resposta")

    if not numero.isdigit() or not 13 <= len(numero) <= 19 or not _luhn_valido(numero):
        return _recusa("Número de cartão inválido.", "numero")
    bandeira = _bandeira(numero)
    if bandeira is None:
        return _recusa("Bandeira de cartão não aceita.", "numero")

    validade = re.fullmatch(r"(0[1-9]|1[0-2])/(\d{2})", dados["validade"])
    if validade is None:
        return _recusa("Validade inválida. Use o formato MM/AA.", "validade")
    hoje = relogio.hoje()
    if (2000 + int(validade.group(2)), int(validade.group(1))) < (hoje.year, hoje.month):
        return _recusa("Cartão vencido.", "validade")

    digitos_cvv = 4 if bandeira == "American Express" else 3
    if not re.fullmatch(rf"\d{{{digitos_cvv}}}", dados["cvv"]):
        return _recusa(f"Código de segurança inválido ({digitos_cvv} dígitos).", "cvv")

    if numero in testes["recusados"]:
        return _recusa("Cartão recusado pela operadora. Tente outro cartão.")

    # O comportamento na cobrança fica no próprio token, como num gateway real,
    # que sabe do lado dele o que acontece com cada cartão.
    prefixo = "tok_"
    if numero in testes["cobranca_recusada"]:
        prefixo = "tok_recusa_"
    elif numero in testes["cobranca_sem_resposta"]:
        prefixo = "tok_semresposta_"
    return {
        "aprovado": True,
        "token": prefixo + secrets.token_hex(16),  # aleatório a cada cadastro
        "bandeira": bandeira,
        "ultimos_4_digitos": numero[-4:],
        "impressao_digital": hmac.new(_CHAVE_IMPRESSAO_SIMULADA, numero.encode(), hashlib.sha256).hexdigest(),
    }


# ---------------------------------------------------------------------------
# Chamada usada pelo BurguerJá
# ---------------------------------------------------------------------------

def _sem_dados_do_cartao(motivo: str, dados: dict) -> str:
    """Garante que o motivo de uma falha não carrega número nem CVV (RNF-12)."""
    numero = re.sub(r"\D", "", dados.get("numero", ""))
    sensiveis = [v for v in (dados.get("numero", "").strip(), numero, dados.get("cvv", "").strip()) if v]
    if any(v in motivo for v in sensiveis):
        return "erro na chamada"
    return motivo


def _validar(resposta: object) -> CartaoTokenizado:
    if not isinstance(resposta, dict) or not isinstance(resposta.get("aprovado"), bool):
        raise IntegracaoIndisponivel(SISTEMA, "resposta em formato inesperado")
    if not resposta["aprovado"]:
        mensagem = resposta.get("mensagem")
        if not isinstance(mensagem, str) or not mensagem:
            mensagem = "Cartão recusado. Tente outro cartão."
        campo = resposta.get("campo")
        raise CartaoRecusado(mensagem, campo if campo in ("numero", "validade", "cvv") else None)
    campos = ("token", "bandeira", "ultimos_4_digitos", "impressao_digital")
    if not all(isinstance(resposta.get(c), str) and resposta[c] for c in campos):
        raise IntegracaoIndisponivel(SISTEMA, "resposta em formato inesperado")
    if not re.fullmatch(r"\d{4}", resposta["ultimos_4_digitos"]):
        raise IntegracaoIndisponivel(SISTEMA, "resposta em formato inesperado")
    return CartaoTokenizado(*(resposta[c] for c in campos))


def tokenizar_cartao(
    numero: str,
    nome: str,
    validade: str,
    cvv: str,
    *,
    transporte: Transporte = _transporte_simulado,
    tempo_limite: float | None = None,
) -> CartaoTokenizado:
    """Envia o cartão ao gateway e devolve token, bandeira, 4 últimos dígitos e
    impressão digital (UC32 passos 5 e 6).

    Levanta CartaoRecusado se o gateway recusar, e IntegracaoIndisponivel se ele
    não responder a tempo, der erro ou responder em formato inesperado (RNF-19).
    """
    dados = {"numero": numero, "nome": nome, "validade": validade, "cvv": cvv}
    try:
        resposta = chamar_com_tempo_limite(SISTEMA, transporte, dados, tempo_limite=tempo_limite)
    except IntegracaoIndisponivel as exc:
        # `from None`: a exceção original (que pode citar os dados) não vai para o log.
        raise IntegracaoIndisponivel(SISTEMA, _sem_dados_do_cartao(exc.motivo, dados)) from None
    return _validar(resposta)


# ---------------------------------------------------------------------------
# Cobrança (pagamento de pedido com cartão salvo)
# ---------------------------------------------------------------------------

def _transporte_cobranca_simulado(dados: dict) -> object:
    token = dados["token"]
    if token.startswith("tok_semresposta_"):
        time.sleep(tempo_limite_padrao() + 1)  # passa do tempo limite de quem chama
        return _recusa("sem resposta")
    if token.startswith("tok_recusa_"):
        return _recusa("Pagamento recusado pela operadora. Tente outro cartão.")
    if not token.startswith("tok_"):
        return _recusa("Cartão não reconhecido pelo gateway.")
    return {"aprovado": True, "codigo_autorizacao": "AUT" + "".join(secrets.choice("0123456789") for _ in range(6))}


def cobrar_cartao(
    token: str,
    valor_centavos: int,
    chave_idempotencia: str,
    *,
    transporte: Transporte = _transporte_cobranca_simulado,
    tempo_limite: float | None = None,
) -> CobrancaAprovada:
    """Cobra `valor_centavos` no cartão do `token` (UC28 passo 11, ERS 3.3).

    `chave_idempotencia` identifica a cobrança (um pedido): um gateway real não
    cobra duas vezes a mesma chave (RNF-02). Levanta CartaoRecusado se o gateway
    recusar, e IntegracaoIndisponivel se ele não responder a tempo, der erro ou
    responder em formato inesperado (RNF-01, RNF-19).
    """
    dados = {"token": token, "valor_centavos": valor_centavos, "chave_idempotencia": chave_idempotencia}
    resposta = chamar_com_tempo_limite(SISTEMA, transporte, dados, tempo_limite=tempo_limite)
    if not isinstance(resposta, dict) or not isinstance(resposta.get("aprovado"), bool):
        raise IntegracaoIndisponivel(SISTEMA, "resposta em formato inesperado")
    if not resposta["aprovado"]:
        mensagem = resposta.get("mensagem")
        raise CartaoRecusado(mensagem if isinstance(mensagem, str) and mensagem
                             else "Pagamento recusado. Tente outro cartão.")
    codigo = resposta.get("codigo_autorizacao")
    if not isinstance(codigo, str) or not codigo:
        raise IntegracaoIndisponivel(SISTEMA, "resposta em formato inesperado")
    return CobrancaAprovada(codigo)
