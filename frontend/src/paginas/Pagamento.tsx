// Tela 08 – Pagamento: UC28 passo 11. O pedido já existe (RECEBIDO) e é pago
// com um cartão salvo (UC32), cobrado pelo Gateway de Pagamento simulado.
// Decisões do grupo (2026-11-29): vale para entrega, retirada e drive-thru; só
// cartão salvo (Pix e pontos ficam para depois). Sem cartão, o cliente vai a
// "Meus cartões" e volta para o pagamento DESTE pedido, sem refazer nada.
// - RNF-02: o botão fica bloqueado enquanto paga; o back-end também barra.
// - RNF-01: gateway sem resposta → o pedido continua aguardando o pagamento.
import { useState } from "react";
import { api, CartaoSalvo, ErroApi, Pedido } from "../api";
import {
  Aviso, Botao, Cartao, Carregando, EstadoVazio, IconeCartaoCredito, OpcaoSelecao, ResumoValores, Tela,
} from "../componentes";
import { NOME_ATENDIMENTO, reais } from "../formatar";
import { ir } from "../navegacao";
import { useCarregar } from "../useCarregar";
import { guardarPedido } from "./PedidoRecebido";

type Dados = { pedido: Pedido; cartoes: CartaoSalvo[] };

const nomeDoCartao = (c: CartaoSalvo) => c.apelido ?? "Cartão de crédito";

export default function Pagamento({ pedidoId }: { pedidoId: number }) {
  const { dados, setDados, erro: erroCarga, carregando, recarregar } = useCarregar<Dados>(
    async () => {
      const [pedido, cartoes] = await Promise.all([api.pedido(pedidoId), api.cartoes()]);
      return { pedido, cartoes };
    },
    [pedidoId],
  );
  const [escolhido, setEscolhido] = useState<number | null>(null);
  const [pagando, setPagando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  const pedido = dados?.pedido;
  const cartoes = dados?.cartoes ?? [];
  const cartaoId = escolhido ?? cartoes[0]?.id ?? null;
  const aguardando = pedido?.status === "RECEBIDO";

  async function pagar() {
    if (!pedido || cartaoId === null || pagando) return;
    setPagando(true);
    setErro(null);
    try {
      const { pedido: pago } = await api.pagarPedido(pedido.id, cartaoId, pedido.total_centavos);
      guardarPedido(pago, pago.unidade?.nome ?? pedido.unidade?.nome ?? "");
      ir({ tela: "pedido-recebido", pedidoId: pedido.id }, { substituir: true });
    } catch (e) {
      setErro(e instanceof ErroApi ? e.message : "Não foi possível concluir o pagamento.");
      // Já pago, não pagável ou valor mudou: mostra o estado atual do pedido.
      if (e instanceof ErroApi && e.status === 409) {
        const novo = await api.pedido(pedido.id).catch(() => null);
        if (novo) setDados((d) => (d ? { ...d, pedido: novo } : d));
      }
    } finally {
      setPagando(false);
    }
  }

  const irParaCartoes = () => ir({ tela: "cartoes", pagamentoId: pedidoId });

  return (
    <Tela
      titulo="Pagamento"
      subtitulo={pedido ? `Pedido #${pedido.id} • ${pedido.unidade?.nome ?? ""}` : `Pedido #${pedidoId}`}
      fundo="cinza"
      aoVoltar={() => ir({ tela: "inicio" })}
      rodape={pedido && aguardando && cartoes.length > 0 ? (
        <Botao largo carregando={pagando} disabled={cartaoId === null} onClick={pagar}>
          Pagar {reais(pedido.total_centavos)}
        </Botao>
      ) : undefined}
    >
      {carregando ? <Carregando texto="Carregando o pedido…" /> : null}
      {erroCarga ? (
        <Aviso tom="erro" acao={<Botao variante="texto" onClick={recarregar}>Tentar de novo</Botao>}>{erroCarga}</Aviso>
      ) : null}

      {pedido && !aguardando ? (
        <Aviso tom="info" acao={<Botao variante="texto" onClick={() => ir({ tela: "pedido", pedidoId: pedido.id })}>Acompanhar</Botao>}>
          {pedido.status === "CANCELADO" ? "Este pedido foi cancelado e não pode ser pago." : "Este pedido já foi pago."}
        </Aviso>
      ) : null}

      {pedido && aguardando ? (
        <>
          <section className="pilha">
            <h2 className="titulo-secao">Forma de pagamento</h2>
            {cartoes.length === 0 ? (
              <Cartao>
                <EstadoVazio
                  icone={<span className="cartoes-vazio__icone"><IconeCartaoCredito tamanho={36} /></span>}
                  titulo="Você ainda não tem cartão salvo"
                  texto="Cadastre um cartão de crédito em Meus cartões e volte aqui para pagar. Seu pedido fica guardado."
                  acao={<Botao onClick={irParaCartoes}>Ir para Meus cartões</Botao>}
                />
              </Cartao>
            ) : (
              <>
                {cartoes.map((c) => (
                  <OpcaoSelecao
                    key={c.id}
                    nome="cartao"
                    selecionada={c.id === cartaoId}
                    aoSelecionar={() => setEscolhido(c.id)}
                    desabilitada={pagando}
                    titulo={nomeDoCartao(c)}
                    descricao={`${c.descricao} • validade ${c.validade}`}
                  />
                ))}
                <Botao variante="contorno" largo onClick={irParaCartoes} disabled={pagando}>
                  + Adicionar novo cartão
                </Botao>
              </>
            )}
          </section>

          {erro ? <Aviso tom="erro">{erro}</Aviso> : null}

          <Cartao>
            <p className="texto-suave">{NOME_ATENDIMENTO[pedido.tipo_atendimento]}</p>
            <ResumoValores linhas={[
              { rotulo: "Subtotal", centavos: pedido.subtotal_centavos },
              ...(pedido.tipo_atendimento === "ENTREGA"
                ? [{ rotulo: "Taxa de entrega", centavos: pedido.taxa_entrega_centavos,
                     texto: pedido.cupom?.isenta_taxa_entrega ? "Grátis (cupom)" : undefined }]
                : []),
              ...(pedido.desconto_cupom_centavos
                ? [{ rotulo: `Desconto (${pedido.cupom?.codigo ?? "cupom"})`, centavos: pedido.desconto_cupom_centavos, negativo: true }]
                : []),
              { rotulo: "Total a pagar", centavos: pedido.total_centavos, destaque: true },
            ]} />
          </Cartao>
        </>
      ) : null}
    </Tela>
  );
}
