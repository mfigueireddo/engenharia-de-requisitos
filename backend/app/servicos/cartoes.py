"""UC32 — Cadastrar e Remover Cartão (regras de negócio, sem HTTP).

- Cadastro (fluxo principal): confere os campos (E1), envia ao gateway
  (passos 5 e 6) e só então salva token, 4 últimos dígitos, bandeira e validade
  (passo 7; RF-24, RF-25). Recusa ou gateway fora do ar: nada é salvo (E2, RNF-01).
- Mesmo cartão duas vezes no mesmo cliente: barrado pela impressão digital
  devolvida pelo gateway (decisão do grupo em 2026-11-25; a ERS não fala disso).
- Apelido opcional, só no cadastro (decisão do grupo em 2026-11-26; fora da
  ERS). Vazio vira NULL e a tela mostra "Visa final 1234". O nome do titular
  vai ao gateway mas nunca é gravado (RF-24, RNF-12, RNF-16).
- Remoção (A1): só do próprio cliente (RN-02, RNF-13). Os pagamentos feitos com
  o cartão ficam (RF-27), o que o esquema garantirá com ON DELETE SET NULL
  quando PAGAMENTO_CARTAO existir.

O número completo e o CVV só passam por aqui a caminho do gateway: não são
gravados, registrados em log nem devolvidos em mensagens (RF-24, RNF-12).
"""

import re
import sqlite3

from ..integracoes import gateway_pagamento
from ..integracoes.base import IntegracaoIndisponivel

CAMPOS_OBRIGATORIOS = {
    "numero": "Informe o número do cartão.",
    "nome": "Informe o nome impresso no cartão.",
    "validade": "Informe a validade.",
    "cvv": "Informe o código de segurança (CVV).",
}


TAMANHO_MAXIMO_APELIDO = 30


class ErroCartao(Exception):
    def __init__(self, status: int, motivo: str, mensagem: str, campos: dict[str, str] | None = None):
        super().__init__(mensagem)
        self.status, self.motivo, self.mensagem, self.campos = status, motivo, mensagem, campos or {}


def _como_resposta(linha: sqlite3.Row) -> dict:
    """O que a API mostra de um cartão: nunca o token nem a impressão digital."""
    return {
        "id": linha["id"],
        "bandeira": linha["bandeira"],
        "ultimos_4_digitos": linha["ultimos_4_digitos"],
        "validade": linha["validade"],
        "apelido": linha["apelido"],
        "descricao": f"{linha['bandeira']} final {linha['ultimos_4_digitos']}",  # UC32 passo 8
    }


_SELECT = "SELECT id, bandeira, ultimos_4_digitos, validade, apelido FROM cartao_salvo"


def listar(conn: sqlite3.Connection, cliente_id: int) -> list[dict]:
    """Cartões do cliente logado (RF-26; RN-02, RNF-13)."""
    linhas = conn.execute(f"{_SELECT} WHERE cliente_id = ? ORDER BY id", (cliente_id,)).fetchall()
    return [_como_resposta(l) for l in linhas]


def cadastrar(conn: sqlite3.Connection, cliente_id: int, dados: dict[str, str]) -> dict:
    """UC32, fluxo principal. Levanta ErroCartao em E1, E2 e cartão repetido."""
    limpos = {c: (dados.get(c) or "").strip() for c in CAMPOS_OBRIGATORIOS}

    # E1: aponta cada campo vazio e não envia nada ao gateway.
    faltando = {c: msg for c, msg in CAMPOS_OBRIGATORIOS.items() if not limpos[c]}
    if faltando:
        raise ErroCartao(422, "campos_vazios", "Preencha os campos indicados.", faltando)

    # Apelido opcional, conferido antes de ir ao gateway.
    apelido = (dados.get("apelido") or "").strip() or None
    if apelido and len(apelido) > TAMANHO_MAXIMO_APELIDO:
        raise ErroCartao(422, "apelido_invalido", f"Use até {TAMANHO_MAXIMO_APELIDO} caracteres.",
                         {"apelido": f"Use até {TAMANHO_MAXIMO_APELIDO} caracteres."})
    # O apelido não pode virar um jeito de guardar o número completo (RF-24).
    numero_digitos = re.sub(r"\D", "", limpos["numero"])
    if apelido and numero_digitos and numero_digitos in re.sub(r"\D", "", apelido):
        raise ErroCartao(422, "apelido_invalido", "O apelido não pode conter o número do cartão.",
                         {"apelido": "O apelido não pode conter o número do cartão."})

    # Passos 5 e 6 (RF-25: só salva depois da validação do gateway).
    try:
        cartao = gateway_pagamento.tokenizar_cartao(
            limpos["numero"], limpos["nome"], limpos["validade"], limpos["cvv"])
    except gateway_pagamento.CartaoRecusado as e:  # E2: recusado
        raise ErroCartao(422, "cartao_recusado", e.mensagem,
                         {e.campo: e.mensagem} if e.campo else None) from None
    except IntegracaoIndisponivel:  # E2: sem resposta (RNF-01, RNF-19)
        raise ErroCartao(503, "gateway_indisponivel",
                         "Não conseguimos validar o cartão agora. Tente mais tarde.") from None

    ja_salvo = conn.execute(
        "SELECT 1 FROM cartao_salvo WHERE cliente_id = ? AND impressao_digital = ?",
        (cliente_id, cartao.impressao_digital)).fetchone()
    if ja_salvo:
        raise ErroCartao(409, "cartao_repetido", "Esse cartão já está salvo.")

    # Passo 7 (RF-24): só token, 4 últimos dígitos, bandeira e validade
    # (+ impressão digital e apelido, decisões do grupo). O nome do titular não.
    try:
        cursor = conn.execute(
            """INSERT INTO cartao_salvo
                   (cliente_id, ultimos_4_digitos, bandeira, validade, token_gateway,
                    impressao_digital, apelido)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (cliente_id, cartao.ultimos_4_digitos, cartao.bandeira, limpos["validade"],
             cartao.token, cartao.impressao_digital, apelido))
    except sqlite3.IntegrityError:  # dois cadastros iguais ao mesmo tempo
        raise ErroCartao(409, "cartao_repetido", "Esse cartão já está salvo.") from None
    linha = conn.execute(f"{_SELECT} WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return _como_resposta(linha)


def remover(conn: sqlite3.Connection, cliente_id: int, cartao_id: int) -> None:
    """UC32 A1, passo 4. Cartão de outro cliente responde como inexistente (RNF-13)."""
    apagou = conn.execute(
        "DELETE FROM cartao_salvo WHERE id = ? AND cliente_id = ?", (cartao_id, cliente_id)).rowcount
    if not apagou:
        raise ErroCartao(404, "cartao_nao_encontrado", "Cartão não encontrado.")
