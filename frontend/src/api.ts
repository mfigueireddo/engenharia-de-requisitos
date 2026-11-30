// Cliente da API REST do back-end. Toda comunicação com dados passa por aqui
// (ESTRUTURA.md, regra 4). Valores em centavos inteiros, como na API (RNF-23).

const CHAVE_TOKEN = "burguerja.token";

export function lerToken(): string | null {
  try {
    return localStorage.getItem(CHAVE_TOKEN);
  } catch {
    return null;
  }
}

export function salvarToken(token: string | null) {
  try {
    if (token) localStorage.setItem(CHAVE_TOKEN, token);
    else localStorage.removeItem(CHAVE_TOKEN);
  } catch {
    /* navegador sem armazenamento: a sessão dura só esta aba */
  }
}

/** Erro devolvido pela API, com a mensagem pronta para mostrar ao cliente. */
export class ErroApi extends Error {
  constructor(
    public status: number,
    mensagem: string,
    public motivo?: string,
    /** Erros por campo do formulário ({ numero: "Informe o número do cartão." }). */
    public campos: Record<string, string> = {},
  ) {
    super(mensagem);
  }
}

function mensagemDoErro(
  status: number,
  corpo: unknown,
): { mensagem: string; motivo?: string; campos?: Record<string, string> } {
  const detail = (corpo as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return { mensagem: detail };
  if (detail && typeof detail === "object" && !Array.isArray(detail)) {
    const d = detail as { mensagem?: string; motivo?: string; campos?: Record<string, string> };
    if (d.mensagem) return { mensagem: d.mensagem, motivo: d.motivo, campos: d.campos };
  }
  if (Array.isArray(detail)) return { mensagem: "Confira os dados informados." };
  if (status >= 500) return { mensagem: "O serviço está indisponível agora. Tente de novo em instantes." };
  return { mensagem: `Algo deu errado (erro ${status}).` };
}

/** Chamado quando a API responde 401 (sessão expirada): o app volta ao login. */
let aoExpirarSessao: () => void = () => {};
export function definirAoExpirarSessao(fn: () => void) {
  aoExpirarSessao = fn;
}

async function requisitar<T>(caminho: string, init: RequestInit = {}): Promise<T> {
  const token = lerToken();
  let resp: Response;
  try {
    resp = await fetch(`/api${caminho}`, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...init.headers,
      },
    });
  } catch {
    throw new ErroApi(0, "Sem conexão com o servidor. Verifique sua internet.");
  }
  if (resp.status === 204) return undefined as T;
  const corpo = await resp.json().catch(() => null);
  if (!resp.ok) {
    if (resp.status === 401 && token) aoExpirarSessao();
    const { mensagem, motivo, campos } = mensagemDoErro(resp.status, corpo);
    throw new ErroApi(resp.status, mensagem, motivo, campos);
  }
  return corpo as T;
}

const json = (metodo: string, corpo?: unknown): RequestInit => ({
  method: metodo,
  body: corpo === undefined ? undefined : JSON.stringify(corpo),
});

// ---------------------------------------------------------------------------
// Tipos (espelham as respostas do back-end)
// ---------------------------------------------------------------------------

export type Cliente = { id: number; nome: string; email: string };
export type Sessao = { token: string; expira_em: string; cliente: Cliente };

export type Unidade = {
  id: number;
  nome: string;
  rua: string;
  numero: string;
  bairro: string;
  cidade: string;
  estado: string;
  cep: string;
  tem_drive_thru: boolean;
};

export type Componente = {
  produto_id: number;
  nome: string;
  quantidade: number;
  preco_unitario_centavos: number;
  desconto_unitario_centavos: number;
};

export type Produto = {
  id: number;
  nome: string;
  descricao: string;
  categoria: string;
  tipo: "SIMPLES" | "COMBO";
  preco_centavos: number;
  desconto_centavos: number;
  preco_final_centavos: number;
  componentes: Componente[];
};

export type Cardapio = {
  unidade: Unidade;
  produtos: Produto[];
  cardapio_atualizado_em: string | null;
  sgl_indisponivel: boolean;
};

export type ItemCarrinho = {
  id: number;
  produto_id: number;
  nome: string;
  tipo: "SIMPLES" | "COMBO";
  quantidade: number;
  observacao: string | null;
  preco_unitario_centavos: number;
  desconto_unitario_centavos: number;
  valor_final_centavos: number;
  componentes: Componente[];
};

export type Carrinho = {
  unidade: { id: number; nome: string } | null;
  itens: ItemCarrinho[];
  subtotal_centavos: number;
  avisos: string[];
  cardapio_atualizado_em: string | null;
  sgl_indisponivel: boolean;
};

export type Endereco = {
  id: number;
  rua: string;
  numero: string;
  complemento: string | null;
  bairro: string;
  cidade: string;
  estado: string;
  cep: string;
};

export type TipoAtendimento = "ENTREGA" | "RETIRADA" | "DRIVE_THRU";
export type StatusPedido =
  | "RECEBIDO"
  | "PAGO"
  | "EM_PREPARO"
  | "PRONTO"
  | "SAIU_PARA_ENTREGA"
  | "ENTREGUE"
  | "CANCELADO";

export type CupomDisponivel = {
  id: number;
  codigo: string;
  descricao: string;
  percentual_desconto_centesimos: number;
  valor_maximo_desconto_centavos: number | null;
  isenta_taxa_entrega: boolean;
  valor_minimo_pedido_centavos: number;
  validade_inicio: string;
  validade_fim: string;
  limite_usos: number;
  usos_realizados: number;
  disponivel: boolean;
};

export type CupomAplicado = {
  cupom_id: number;
  codigo: string;
  descricao: string;
  percentual_desconto_centesimos: number;
  valor_maximo_desconto_centavos: number | null;
  isenta_taxa_entrega: boolean;
  desconto_cupom_centavos: number;
};

/** Cartão salvo (UC32): só bandeira, 4 últimos dígitos e validade chegam ao app (RF-24). */
export type CartaoSalvo = {
  id: number;
  bandeira: string;
  ultimos_4_digitos: string;
  validade: string;
  apelido: string | null; // opcional, dado pelo cliente no cadastro (fora da ERS, decisão de 2026-11-26)
  descricao: string; // "Visa final 1234"
};

/** Dados digitados no formulário. Vão ao back-end só para o gateway; nunca são guardados (RNF-12). */
export type NovoCartao = { numero: string; nome: string; validade: string; cvv: string; apelido: string };

export type Previa = {
  carrinho: Carrinho;
  tipos_atendimento_disponiveis: TipoAtendimento[];
  tipo_atendimento: TipoAtendimento;
  entrega: { endereco: Endereco; distancia_m: number; tempo_estimado_min: number } | null;
  cupom: CupomAplicado | null;
  subtotal_centavos: number;
  desconto_cupom_centavos: number;
  taxa_entrega_centavos: number;
  total_centavos: number;
};

export type Pedido = {
  id: number;
  status: StatusPedido;
  unidade_id: number;
  unidade: { id: number; nome: string };
  tipo_atendimento: TipoAtendimento;
  entrega: { endereco: Omit<Endereco, "id">; previsao_entrega: string; tempo_estimado_min: number } | null;
  cupom: CupomAplicado | null;
  itens: { id: number; nome: string; quantidade: number; observacao: string | null; valor_final_centavos: number }[];
  subtotal_centavos: number;
  desconto_cupom_centavos: number;
  taxa_entrega_centavos: number;
  total_centavos: number;
  criado_em: string;
  atualizado_em: string;
  notificacoes: { status: string; titulo: string; mensagem: string; criado_em: string }[];
};

export type PedidoResumo = {
  id: number;
  status: StatusPedido;
  unidade: { id: number; nome: string };
  tipo_atendimento: TipoAtendimento;
  criado_em: string;
  atualizado_em: string;
};

// ---------------------------------------------------------------------------
// Rotas
// ---------------------------------------------------------------------------

export const api = {
  // Autenticação (infra mínima — sem UC na ERS)
  entrar: (email: string, senha: string) => requisitar<Sessao>("/auth/login", json("POST", { email, senha })),
  cadastrar: (nome: string, email: string, senha: string, aceite_termos: boolean) =>
    requisitar<Cliente>("/auth/cadastro", json("POST", { nome, email, senha, aceite_termos })),
  sair: () => requisitar<void>("/auth/logout", json("POST")),
  eu: () => requisitar<Cliente>("/clientes/me"),

  // Unidades e cardápio (públicas, RN-01)
  unidades: () => requisitar<Unidade[]>("/unidades"),
  cardapio: (unidadeId: number) => requisitar<Cardapio>(`/unidades/${unidadeId}/cardapio`),

  // Carrinho (UC29; adicionar e esvaziar são infra mínima)
  carrinho: () => requisitar<Carrinho>("/carrinho"),
  adicionarItem: (unidade_id: number, produto_id: number, quantidade: number, observacao: string | null) =>
    requisitar<Carrinho>("/carrinho/itens", json("POST", { unidade_id, produto_id, quantidade, observacao })),
  alterarItem: (itemId: number, mudanca: { quantidade?: number; observacao?: string | null }) =>
    requisitar<Carrinho>(`/carrinho/itens/${itemId}`, json("PATCH", mudanca)),
  removerItem: (itemId: number) => requisitar<Carrinho>(`/carrinho/itens/${itemId}`, json("DELETE")),
  esvaziarCarrinho: () => requisitar<Carrinho>("/carrinho", json("DELETE")),

  // Finalizar pedido (UC28) e Aplicar cupom ao pedido (UC30)
  enderecos: () => requisitar<Endereco[]>("/enderecos"),
  cupons: () => requisitar<CupomDisponivel[]>("/cupons"),
  aplicarCupom: (codigo: string) =>
    requisitar<CupomAplicado & { subtotal_centavos: number }>("/cupons/aplicar", json("POST", { codigo })),
  // Cadastrar e remover cartão (UC32)
  cartoes: () => requisitar<CartaoSalvo[]>("/cartoes"),
  cadastrarCartao: (dados: NovoCartao) => requisitar<CartaoSalvo>("/cartoes", json("POST", dados)),
  removerCartao: (id: number) => requisitar<void>(`/cartoes/${id}`, json("DELETE")),

  previa: (tipo_atendimento: TipoAtendimento, endereco_id: number | null, codigo_cupom?: string | null) =>
    requisitar<Previa>("/pedidos/previa", json("POST", { tipo_atendimento, endereco_id, codigo_cupom: codigo_cupom ?? null })),
  confirmarPedido: (
    tipo_atendimento: TipoAtendimento,
    endereco_id: number | null,
    total_centavos: number,
    codigo_cupom?: string | null,
  ) =>
    requisitar<Pedido>(
      "/pedidos",
      json("POST", { tipo_atendimento, endereco_id, total_centavos, codigo_cupom: codigo_cupom ?? null }),
    ),
  pedidos: () => requisitar<PedidoResumo[]>("/pedidos"),
  pedido: (pedidoId: number) => requisitar<Pedido>(`/pedidos/${pedidoId}`),

  // Pagamento do pedido com cartão salvo (UC28 passo 11, tela 08)
  pagarPedido: (pedidoId: number, cartao_id: number, total_centavos: number) =>
    requisitar<{ pedido: Pedido }>(`/pedidos/${pedidoId}/pagamento`, json("POST", { cartao_id, total_centavos })),
  conectarPedido: (pedidoId: number) => {
    const protocolo = window.location.protocol === "https:" ? "wss:" : "ws:";
    const token = lerToken() ?? "";
    return new WebSocket(
      `${protocolo}//${window.location.host}/api/ws/pedidos/${pedidoId}?token=${encodeURIComponent(token)}`,
    );
  },
};
