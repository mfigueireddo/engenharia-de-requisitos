// Tela 10 – Pedido confirmado: aparece depois que o pagamento (tela 08,
// paginas/Pagamento.tsx) é aprovado e o pedido passa a PAGO (RN-08).
import { Pedido } from "../api";
import { Aviso, Botao, Cartao, IconeCheck, ResumoValores, Selo } from "../componentes";
import { enderecoCurto, NOME_ATENDIMENTO, reais } from "../formatar";
import { ir } from "../navegacao";

type Guardado = { pedido: Pedido; unidade: string };
const chave = (id: number) => `burguerja.pedido.${id}`;

/** A API ainda não tem "ver pedido" (UC31); guardamos a resposta da confirmação nesta aba. */
export function guardarPedido(pedido: Pedido, unidade: string) {
  try {
    sessionStorage.setItem(chave(pedido.id), JSON.stringify({ pedido, unidade }));
  } catch {
    /* sem armazenamento: a tela mostra só o número */
  }
}

function lerPedido(id: number): Guardado | null {
  try {
    const t = sessionStorage.getItem(chave(id));
    return t ? (JSON.parse(t) as Guardado) : null;
  } catch {
    return null;
  }
}

export default function PedidoRecebido({ pedidoId }: { pedidoId: number }) {
  const guardado = lerPedido(pedidoId);
  const p = guardado?.pedido;

  return (
    <div className="tela tela--branco tela--com-rodape">
      <main className="tela__conteudo pagina-sucesso">
        <div className="pagina-sucesso__icone"><IconeCheck tamanho={48} /></div>
        <h1 className="pagina-sucesso__titulo">{p?.status === "PAGO" ? "Pedido confirmado!" : "Pedido recebido!"}</h1>
        <p className="texto-suave">Pedido #{pedidoId}{guardado?.unidade ? ` • ${guardado.unidade}` : ""}</p>
        {p ? (
          <Selo tom="aviso">
            {p.entrega ? `Tempo estimado: cerca de ${p.entrega.tempo_estimado_min} min` : NOME_ATENDIMENTO[p.tipo_atendimento]}
          </Selo>
        ) : null}

        {p ? (
          <Cartao className="pagina-sucesso__resumo">
            <ul className="lista-resumo">
              {p.itens.map((i) => (
                <li key={i.id}><span>{i.quantidade}x {i.nome}</span><span>{reais(i.valor_final_centavos)}</span></li>
              ))}
            </ul>
            <ResumoValores linhas={[
              ...(p.tipo_atendimento === "ENTREGA"
                ? [{
                    rotulo: "Taxa de entrega",
                    centavos: p.taxa_entrega_centavos,
                    texto: p.cupom?.isenta_taxa_entrega ? "Grátis (cupom)" : undefined,
                  }]
                : []),
              ...(p.desconto_cupom_centavos ? [{ rotulo: `Desconto (${p.cupom?.codigo ?? "cupom"})`, centavos: p.desconto_cupom_centavos, negativo: true }] : []),
              { rotulo: "Total", centavos: p.total_centavos, destaque: true },
            ]} />
            {p.entrega ? <p className="texto-fraco">Entrega em {enderecoCurto(p.entrega.endereco)}</p> : null}
          </Cartao>
        ) : null}

        {p?.status === "PAGO" ? (
          <Aviso tom="sucesso">Pagamento aprovado. Agora é com a loja: acompanhe o preparo pelo app.</Aviso>
        ) : (
          <Aviso tom="info" acao={<Botao variante="texto" onClick={() => ir({ tela: "pagamento", pedidoId })}>Pagar</Botao>}>
            Falta o pagamento deste pedido.
          </Aviso>
        )}
      </main>
      <div className="tela__rodape">
        <Botao largo onClick={() => ir({ tela: "pedido", pedidoId }, { substituir: true })}>Acompanhar pedido</Botao>
        <Botao variante="texto" largo onClick={() => ir({ tela: "inicio" }, { substituir: true })}>Voltar ao início</Botao>
      </div>
    </div>
  );
}
