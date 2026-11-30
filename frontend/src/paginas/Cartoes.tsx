// "Meus cartões" – UC32 (Cadastrar e Remover Cartão), no estilo da tela 08.
// A ERS não tem tela própria para a lista (o "UC13" citado não existe); a tela
// foi decisão do grupo em 2026-11-25, com acesso pelo cabeçalho do Início.
// - Fluxo principal: "+ Adicionar novo cartão" abre o formulário; o back-end
//   envia ao gateway e só salva token, 4 últimos dígitos, bandeira e validade (RF-24, RF-25).
// - Passo 8: o cartão aparece na lista como "Visa final 1234".
// - Apelido opcional (fora da ERS, decisão do grupo em 2026-11-26): sem apelido,
//   a tela mostra "Visa final 1234". O nome do titular nunca é usado como apelido.
// - A1: remover pede confirmação na <Folha>.
// - E1: campos vazios são apontados junto ao campo e nada é enviado.
// - E2: recusa ou gateway fora do ar mostram a mensagem; nada é salvo.
// O número e o CVV ficam só no estado do formulário e são apagados ao salvar (RNF-12).
// Vindo do pagamento (#/cartoes?pagamento=12), a tela oferece voltar ao pagamento
// do mesmo pedido (decisão do grupo em 2026-11-29).
import { FormEvent, useState } from "react";
import { api, CartaoSalvo, ErroApi, NovoCartao } from "../api";
import {
  Aviso, Botao, Campo, Carregando, Cartao, EstadoVazio, Folha, IconeCadeado, IconeCartaoCredito, IconeLixeira, Tela,
} from "../componentes";
import { ir, voltar } from "../navegacao";
import { useCarregar } from "../useCarregar";

const VAZIO: NovoCartao = { numero: "", nome: "", validade: "", cvv: "", apelido: "" };
const TAMANHO_MAXIMO_APELIDO = 30;

type Obrigatorio = "numero" | "nome" | "validade" | "cvv";

/** Nome mostrado do cartão: o apelido, ou "Visa final 1234". */
const nomeDoCartao = (c: CartaoSalvo) => c.apelido ?? c.descricao;

// Mesmas mensagens do back-end (UC32 E1).
const OBRIGATORIOS: Record<Obrigatorio, string> = {
  numero: "Informe o número do cartão.",
  nome: "Informe o nome impresso no cartão.",
  validade: "Informe a validade.",
  cvv: "Informe o código de segurança (CVV).",
};

/** "4111111111111111" → "4111 1111 1111 1111" (só formatação; quem valida é o gateway). */
function mascaraNumero(texto: string): string {
  return texto.replace(/\D/g, "").slice(0, 19).replace(/(\d{4})(?=\d)/g, "$1 ");
}

/** "1230" → "12/30". */
function mascaraValidade(texto: string): string {
  const d = texto.replace(/\D/g, "").slice(0, 4);
  return d.length > 2 ? `${d.slice(0, 2)}/${d.slice(2)}` : d;
}

export default function Cartoes({ pagamentoId }: { pagamentoId?: number }) {
  const { dados: cartoes, setDados, erro: erroCarga, carregando, recarregar } = useCarregar(api.cartoes, []);
  const [formAberto, setFormAberto] = useState(false);
  const [form, setForm] = useState<NovoCartao>(VAZIO);
  const [errosCampo, setErrosCampo] = useState<Partial<Record<keyof NovoCartao, string>>>({});
  const [erro, setErro] = useState<string | null>(null);
  const [sucesso, setSucesso] = useState<string | null>(null);
  const [salvando, setSalvando] = useState(false);
  const [remover, setRemover] = useState<CartaoSalvo | null>(null);
  const [removendo, setRemovendo] = useState(false);

  function mudar(campo: keyof NovoCartao, valor: string) {
    setForm((f) => ({ ...f, [campo]: valor }));
    setErrosCampo((e) => ({ ...e, [campo]: undefined }));
  }

  function fecharForm() {
    setFormAberto(false);
    setForm(VAZIO);
    setErrosCampo({});
    setErro(null);
  }

  async function salvar(e: FormEvent) {
    e.preventDefault();
    setErro(null);
    setSucesso(null);
    // E1: aponta os campos vazios e não envia nada.
    const faltando = Object.fromEntries(
      (Object.keys(OBRIGATORIOS) as Obrigatorio[])
        .filter((c) => !form[c].trim())
        .map((c) => [c, OBRIGATORIOS[c]]),
    );
    setErrosCampo(faltando);
    if (Object.keys(faltando).length) return;

    setSalvando(true);
    try {
      const novo = await api.cadastrarCartao(form);
      setDados((lista) => [...(lista ?? []), novo]);
      setSucesso(`Cartão ${nomeDoCartao(novo)} salvo.`);
      fecharForm();
    } catch (err) {
      if (err instanceof ErroApi) {
        setErrosCampo(err.campos);
        // A mensagem geral só aparece quando não há campo para apontar.
        if (!Object.keys(err.campos).length) setErro(err.message);
      } else {
        setErro("Não foi possível salvar o cartão.");
      }
    } finally {
      setSalvando(false);
    }
  }

  async function confirmarRemocao() {
    if (!remover) return;
    setRemovendo(true);
    setErro(null);
    setSucesso(null);
    try {
      await api.removerCartao(remover.id);
      setDados((lista) => (lista ?? []).filter((c) => c.id !== remover.id));
      setSucesso(`Cartão ${nomeDoCartao(remover)} removido.`);
    } catch (err) {
      setErro(err instanceof ErroApi ? err.message : "Não foi possível remover o cartão.");
      recarregar();
    } finally {
      setRemovendo(false);
      setRemover(null);
    }
  }

  function voltarAoPagamento() {
    if (pagamentoId) ir({ tela: "pagamento", pedidoId: pagamentoId }, { substituir: true });
  }

  function abrirForm() {
    setSucesso(null);
    setErro(null);
    setFormAberto(true);
  }

  const vazio = cartoes !== null && cartoes.length === 0;

  return (
    <Tela titulo="Meus cartões" subtitulo="Para pagar seus pedidos mais rápido" fundo="cinza"
      aoVoltar={() => (pagamentoId ? voltarAoPagamento() : voltar({ tela: "inicio" }))}>
      {pagamentoId && !(cartoes && cartoes.length > 0) ? (
        <Aviso tom="info">Salve um cartão e volte para pagar o pedido #{pagamentoId}.</Aviso>
      ) : null}
      {pagamentoId && cartoes && cartoes.length > 0 && !formAberto ? (
        <Aviso tom={sucesso ? "sucesso" : "info"}
          acao={<Botao variante="texto" onClick={voltarAoPagamento}>Voltar ao pagamento</Botao>}>
          {sucesso ?? `Escolha o cartão no pagamento do pedido #${pagamentoId}.`}
        </Aviso>
      ) : sucesso ? <Aviso tom="sucesso">{sucesso}</Aviso> : null}
      {erro && !formAberto ? <Aviso tom="erro">{erro}</Aviso> : null}

      {carregando ? <Carregando texto="Buscando seus cartões…" /> : null}
      {erroCarga ? (
        <Aviso tom="erro" acao={<Botao variante="texto" onClick={recarregar}>Tentar de novo</Botao>}>{erroCarga}</Aviso>
      ) : null}

      {/* Estado vazio: convite para salvar o primeiro cartão. */}
      {vazio && !formAberto ? (
        <EstadoVazio
          icone={<span className="cartoes-vazio__icone"><IconeCartaoCredito tamanho={36} /></span>}
          titulo="Nenhum cartão salvo ainda"
          texto="Salve um cartão de crédito e pague seus pedidos em poucos toques, sem digitar tudo de novo."
          acao={<Botao onClick={abrirForm}>Adicionar cartão</Botao>}
        />
      ) : null}

      {/* Passo 8: cada cartão com bandeira, final e validade. */}
      {cartoes && cartoes.length > 0 ? (
        <section className="pilha">
          <h2 className="titulo-secao">
            {cartoes.length === 1 ? "1 cartão salvo" : `${cartoes.length} cartões salvos`}
          </h2>
          {cartoes.map((c) => <CartaoVisual key={c.id} cartao={c} aoRemover={() => setRemover(c)} />)}
        </section>
      ) : null}

      {formAberto ? (
        <Cartao>
          <form className="pilha" onSubmit={salvar} noValidate>
            <h2 className="titulo-secao">Novo cartão</h2>
            <Campo rotulo="Número do cartão" value={form.numero} erro={errosCampo.numero}
              inputMode="numeric" autoComplete="cc-number" placeholder="0000 0000 0000 0000"
              onChange={(e) => mudar("numero", mascaraNumero(e.target.value))} />
            <Campo rotulo="Nome impresso no cartão" value={form.nome} erro={errosCampo.nome}
              autoComplete="cc-name" placeholder="Como está no cartão"
              onChange={(e) => mudar("nome", e.target.value.toUpperCase())} />
            <Campo rotulo="Apelido (opcional)" value={form.apelido} erro={errosCampo.apelido}
              placeholder="Ex.: Cartão da empresa" maxLength={TAMANHO_MAXIMO_APELIDO} autoComplete="off"
              dica="Se ficar em branco, mostramos a bandeira e o final, como Visa final 1234."
              onChange={(e) => mudar("apelido", e.target.value)} />
            <div className="cartao-salvo__linha">
              <Campo rotulo="Validade" value={form.validade} erro={errosCampo.validade}
                inputMode="numeric" autoComplete="cc-exp" placeholder="MM/AA"
                onChange={(e) => mudar("validade", mascaraValidade(e.target.value))} />
              <Campo rotulo="CVV" type="password" value={form.cvv} erro={errosCampo.cvv}
                inputMode="numeric" autoComplete="cc-csc" placeholder="123" maxLength={4}
                onChange={(e) => mudar("cvv", e.target.value.replace(/\D/g, ""))} />
            </div>
            {erro ? <Aviso tom="erro">{erro}</Aviso> : null}
            <Botao type="submit" largo carregando={salvando}>Salvar cartão</Botao>
            <Botao variante="texto" largo onClick={fecharForm} disabled={salvando}>Cancelar</Botao>
          </form>
        </Cartao>
      ) : cartoes && cartoes.length > 0 ? (
        <Botao variante="contorno" largo onClick={abrirForm}>+ Adicionar novo cartão</Botao>
      ) : null}

      {/* RF-24 / RNF-12, dito ao cliente. */}
      {cartoes !== null ? (
        <p className="cartoes-seguranca">
          <IconeCadeado tamanho={16} />
          <span>Guardamos só a bandeira, o final, a validade e o apelido, se você der um. O número completo, o nome do titular e o CVV nunca ficam salvos.</span>
        </p>
      ) : null}

      <Folha aberta={remover !== null} aoFechar={() => setRemover(null)} titulo="Remover cartão?">
        <p className="texto-suave">
          O cartão {remover ? nomeDoCartao(remover) : ""} será removido da sua conta. Os pagamentos já feitos com ele continuam no histórico.
        </p>
        <Botao largo carregando={removendo} onClick={confirmarRemocao}>Remover cartão</Botao>
        <Botao variante="texto" largo onClick={() => setRemover(null)} disabled={removendo}>Voltar</Botao>
      </Folha>
    </Tela>
  );
}

/** Cartão desenhado: bandeira, "•••• 1234" e validade (UC32 passo 8). Sem logos de marcas. */
function CartaoVisual({ cartao, aoRemover }: { cartao: CartaoSalvo; aoRemover: () => void }) {
  const modelo = cartao.bandeira.toLowerCase().replace(/\s+/g, "-");
  const rotulo = cartao.apelido ? `${cartao.apelido} (${cartao.descricao})` : cartao.descricao;
  return (
    <article className={`cartao-visual cartao-visual--${modelo}`} aria-label={rotulo}>
      <div className="cartao-visual__topo">
        <span className="cartao-visual__chip" aria-hidden />
        {/* Sem apelido, bandeira e final já estão no próprio cartão. */}
        <span className="cartao-visual__nome">{cartao.apelido ?? ""}</span>
        <span className="cartao-visual__bandeira">{cartao.bandeira}</span>
      </div>
      <p className="cartao-visual__numero" aria-hidden>•••• •••• •••• {cartao.ultimos_4_digitos}</p>
      <div className="cartao-visual__base">
        <div className="cartao-visual__dado">
          <span className="cartao-visual__rotulo">Final</span>
          <span>{cartao.ultimos_4_digitos}</span>
        </div>
        <div className="cartao-visual__dado">
          <span className="cartao-visual__rotulo">Validade</span>
          <span>{cartao.validade}</span>
        </div>
        <button type="button" className="cartao-visual__remover" onClick={aoRemover}
          aria-label={`Remover ${rotulo}`}>
          <IconeLixeira tamanho={16} />
          <span>Remover</span>
        </button>
      </div>
    </article>
  );
}
