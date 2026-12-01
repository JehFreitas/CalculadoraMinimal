# cavaletti.py
# Venda Assistida Cavaletti (só capital e Grande São Paulo).
# A Cavaletti emite a NF de produto ao cliente, entrega na Minimal, e a Minimal monta,
# entrega e emite a NF de serviço. O orçamento no Focco leva só as cadeiras (tabela 311)
# com a política; o contrato explica a divisão entre as duas notas.
#
#   Valor dos produtos        = total da compra no site da Cavaletti (preço cheio = custo × 3,62, com IPI)
#   Total Itens (tabela 311)  = valor dos produtos ÷ (1 + IPI)
#   Total do pedido           = Total Itens × (1 − política) × (1 + IPI)
#   NF de produto (Cavaletti) = valor dos produtos ÷ 3,62  (custo, com IPI)
#   NF de serviço (Minimal)   = Total do pedido − NF de produto
#   RT do arquiteto           = Total do pedido × % RT      (RT 0/5/10 → cenário 80/20, 85/15, 90/10)
#   Impostos da NF de serviço = 2026: ISS + PIS/COFINS · 2027: ISS (CBS/IBS por fora)
#   Frete e montagem internos = NF de produto × 3% e × 3,5% (não são cobrados do cliente)
#   Comissão do PJ            = NF de serviço × % do cenário (20/15/10)
#   Comissionamento empresa   = NF de serviço − RT − impostos − frete − montagem − comissão (MC)

import json
import os
from decimal import Decimal

from calculo import PASTA, d, pct

CONFIG_PATH = os.path.join(PASTA, "config_cavaletti.json")
CENTAVO = Decimal("0.01")

PADRAO = {
    "markup": 3.62,
    "ipi": 3.25,
    "desconto_maximo": 52,
    "frete_interno": 3,
    "montagem_interna": 3.5,
    "cenarios": [
        {"rt": 0, "minimal": 80, "comissao_pj": 20},
        {"rt": 5, "minimal": 85, "comissao_pj": 15},
        {"rt": 10, "minimal": 90, "comissao_pj": 10},
    ],
    "municipios": [
        "São Paulo", "Arujá", "Barueri", "Biritiba-Mirim", "Caieiras", "Cajamar", "Carapicuíba", "Cotia",
        "Diadema", "Embu das Artes", "Embu-Guaçu", "Ferraz de Vasconcelos", "Francisco Morato",
        "Franco da Rocha", "Guararema", "Guarulhos", "Itapecerica da Serra", "Itapevi", "Itaquaquecetuba",
        "Jandira", "Juquitiba", "Mairiporã", "Mauá", "Mogi das Cruzes", "Osasco", "Pirapora do Bom Jesus",
        "Poá", "Ribeirão Pires", "Rio Grande da Serra", "Salesópolis", "Santa Isabel", "Santana de Parnaíba",
        "Santo André", "São Bernardo do Campo", "São Caetano do Sul", "São Lourenço da Serra", "Suzano",
        "Taboão da Serra", "Vargem Grande Paulista",
    ],
}


def carregar_config(path=CONFIG_PATH):
    with open(path, encoding="utf-8") as f:
        return completar(json.load(f))


def completar(cfg):
    """Preenche parâmetros novos que ainda não estejam no config salvo."""
    for chave, valor in PADRAO.items():
        cfg.setdefault(chave, json.loads(json.dumps(valor)))
    return cfg


def salvar_config(cfg, path=CONFIG_PATH):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def pronto_para_uso(cfg, ano):
    p = cfg[ano]
    if ano == "2027" and p.get("cbs") is None:
        return False, "Aguardando a alíquota de referência da CBS para 2027 (resolução do Senado)."
    if ano == "2027" and not p.get("liberado"):
        return False, "Alíquotas cadastradas, aguardando liberação pelo Adm Comercial."
    if ano == "2026" and not p.get("liberado", False):
        return False, "Cálculo em validação com a diretoria. Por enquanto, use a planilha atual da venda assistida."
    return True, ""


def cenario(cfg, rt):
    """Cenário (divisão Minimal/PJ) do % de RT escolhido, ou None."""
    for c in cfg["cenarios"]:
        if abs(d(c["rt"]) - d(rt)) < Decimal("0.0000001"):
            return c
    return None


def calcular(e, cfg, ano):
    """
    e["valor_produtos"]: total da compra no site da Cavaletti (R$, com IPI)
    e["politica"]: desconto da política (%) · e["rt"]: RT do arquiteto (%), um dos cenários
    """
    p = cfg[ano]
    site = d(e.get("valor_produtos"))
    desc = pct(e.get("politica"))
    ipi_site = pct(cfg["ipi"])
    ipi = Decimal(0) if ano == "2027" and p.get("ipi_zero", True) else ipi_site
    cen = cenario(cfg, e.get("rt")) or {"rt": e.get("rt"), "minimal": 0, "comissao_pj": 0}

    total_itens = site / (1 + ipi_site)
    itens_liquido = total_itens * (1 - desc)
    ipi_itens = itens_liquido * ipi
    total = (itens_liquido + ipi_itens).quantize(CENTAVO)
    nf_produto = (total_itens * (1 + ipi) / d(cfg["markup"])).quantize(CENTAVO)
    ipi_nf = nf_produto - nf_produto / (1 + ipi)
    nf_servico = total - nf_produto
    pct_venda_assistida = (nf_servico / itens_liquido / (1 + ipi)) if itens_liquido else Decimal(0)

    rt_pct = pct(cen["rt"])
    rt = total * rt_pct

    iss = nf_servico * pct(p["iss"])
    if ano == "2026":
        base_pc = nf_servico if p.get("pis_cofins_sobre_iss", True) else nf_servico - iss
        pis_cofins = base_pc * pct(p["pis_cofins"])
        cbs = ibs = Decimal(0)
    else:
        pis_cofins = Decimal(0)
        base_cbs = nf_servico - iss          # ISS fora da base da CBS/IBS na transição
        cbs = base_cbs * pct(p.get("cbs") or 0)
        ibs = base_cbs * pct(p.get("ibs") or 0)
    impostos = iss + pis_cofins

    frete = nf_produto * pct(cfg["frete_interno"])
    montagem = nf_produto * pct(cfg["montagem_interna"])
    comissao_pct = pct(cen["comissao_pj"])
    comissao = nf_servico * comissao_pct
    empresa = nf_servico - rt - impostos - frete - montagem - comissao
    if p.get("empresa_tem_lucro"):
        aliq_ir = pct(p["irpj"]) + pct(p["csll"]) + (pct(p["adicional_ir"]) if p.get("aplicar_adicional_ir") else 0)
    else:
        aliq_ir = Decimal(0)
    ir = max(empresa, Decimal(0)) * aliq_ir

    nf_servico_total = nf_servico + cbs + ibs
    total_cliente = nf_produto + nf_servico_total
    return dict(
        valor_produtos=site, politica=desc, total_itens=total_itens, itens_liquido=itens_liquido,
        ipi_itens=ipi_itens, total=total, nf_produto=nf_produto, ipi_nf=ipi_nf,
        nf_servico=nf_servico, nf_servico_total=nf_servico_total, total_cliente=total_cliente,
        share_produto=(nf_produto / total) if total else Decimal(0),
        share_servico=(nf_servico / total) if total else Decimal(0),
        pct_venda_assistida=pct_venda_assistida,
        cenario=cen, rt_pct=rt_pct, rt=rt,
        iss=iss, pis_cofins=pis_cofins, cbs=cbs, ibs=ibs, impostos=impostos,
        frete=frete, montagem=montagem, comissao_pct=comissao_pct, comissao=comissao,
        empresa=empresa, ir=ir, resultado_empresa=empresa - ir,
        empresa_sobre_pedido=(empresa / total) if total else Decimal(0),
        comissao_sobre_pedido=(comissao / total) if total else Decimal(0),
        politica_acima=desc > pct(cfg["desconto_maximo"]) + Decimal("0.0000001"),
        servico_negativo=nf_servico <= 0,
    )
