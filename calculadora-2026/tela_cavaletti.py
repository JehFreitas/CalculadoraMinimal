# tela_cavaletti.py
# Tela da Venda Assistida Cavaletti (2026 e 2027). Só capital e Grande São Paulo.

import json
import unicodedata
from decimal import Decimal

import pandas as pd
import streamlit as st

import cavaletti
import comum
import consulta
import servicos
from comum import fmt_pct, formatar, md


def _norm(txt):
    t = unicodedata.normalize("NFKD", str(txt or "")).encode("ascii", "ignore").decode().lower()
    return " ".join(t.replace("-", " ").split())


def _rotulo_cenario(c):
    return (f"RT {c['rt']:g}% · Minimal {c['minimal']:g}% / PJ {c['comissao_pj']:g}%"
            .replace(".", ","))


def parametros(ano, pid):
    cfg = st.session_state["cfg_cavaletti"]
    with st.sidebar.expander(f"⚙️ Parâmetros · Cavaletti {ano}", expanded=False):
        novo = json.loads(json.dumps(cfg))
        p = novo[ano]
        st.subheader("Preço Cavaletti (vale para 2026 e 2027)")
        c1, c2, c3 = st.columns(3)
        novo["markup"] = c1.number_input("Markup do site", value=float(novo["markup"]), step=0.01,
                                         key=f"{pid}_p_mk", help="Preço cheio do site = custo Cavaletti × markup.")
        novo["ipi"] = c2.number_input("IPI (%)", value=float(novo["ipi"]), step=0.25, key=f"{pid}_p_ipi")
        novo["desconto_maximo"] = c3.number_input("Política máx. (%)", value=float(novo["desconto_maximo"]),
                                                  step=1.0, key=f"{pid}_p_dmax")
        st.subheader("Custos internos (% da NF da Cavaletti)")
        c1, c2 = st.columns(2)
        novo["frete_interno"] = c1.number_input("Frete (%)", value=float(novo["frete_interno"]), step=0.5,
                                                key=f"{pid}_p_fr")
        novo["montagem_interna"] = c2.number_input("Montagem (%)", value=float(novo["montagem_interna"]),
                                                   step=0.5, key=f"{pid}_p_mt")

        st.subheader("Impostos da NF de serviço")
        if ano == "2026":
            p["pis_cofins"] = st.number_input("PIS/COFINS (%)", value=float(p["pis_cofins"]), step=0.05, key=f"{pid}_p_pc")
            p["pis_cofins_sobre_iss"] = st.checkbox("PIS/COFINS calculado com o ISS na base",
                                                    value=p.get("pis_cofins_sobre_iss", True), key=f"{pid}_p_pciss")
        else:
            definida = p.get("cbs") is not None
            ok = st.checkbox("Alíquota da CBS definida", value=definida, key=f"{pid}_p_cbsdef")
            p["cbs"] = st.number_input("CBS (%)", value=float(p.get("cbs") or 8.7), step=0.05,
                                       key=f"{pid}_p_cbs") if ok else None
            p["ibs"] = st.number_input("IBS (%)", value=float(p.get("ibs") or 0), step=0.05, key=f"{pid}_p_ibs")
            p["ipi_zero"] = st.checkbox("IPI zero nos produtos do fabricante", value=p.get("ipi_zero", True),
                                        key=f"{pid}_p_ipi0")
        p["iss"] = st.number_input("ISS (%)", value=float(p["iss"]), step=0.5, key=f"{pid}_p_iss")
        st.subheader("IR")
        p["empresa_tem_lucro"] = st.checkbox("Empresa com lucro no exercício (IRPJ/CSLL)",
                                             value=p.get("empresa_tem_lucro", False), key=f"{pid}_p_lucro")
        p["aplicar_adicional_ir"] = st.checkbox("Aplicar adicional de IR (10%)",
                                                value=p.get("aplicar_adicional_ir", False), key=f"{pid}_p_adic")
        c1, c2, c3 = st.columns(3)
        p["irpj"] = c1.number_input("IRPJ (%)", value=float(p["irpj"]), key=f"{pid}_p_irpj")
        p["adicional_ir"] = c2.number_input("Adicional (%)", value=float(p["adicional_ir"]), key=f"{pid}_p_ad")
        p["csll"] = c3.number_input("CSLL (%)", value=float(p["csll"]), key=f"{pid}_p_csll")
        if ano == "2027":
            p["liberado"] = st.checkbox("Liberar este cálculo para o Comercial", value=p.get("liberado", False),
                                        key=f"{pid}_p_lib", disabled=p.get("cbs") is None)
            if p.get("cbs") is None:
                p["liberado"] = False
        else:
            p["liberado"] = st.checkbox("Liberar este cálculo para o Comercial", value=p.get("liberado", False),
                                        key=f"{pid}_p_lib", help="Marque depois da validação com a diretoria.")

        st.subheader("Cenários (vale para 2026 e 2027)")
        df = pd.DataFrame(novo["cenarios"]).rename(columns={
            "rt": "RT (%)", "minimal": "Minimal (%)", "comissao_pj": "Comissão PJ (% da NF de serviço)"})
        df = st.data_editor(df, num_rows="dynamic", key=f"{pid}_p_cen", hide_index=True)
        novo["cenarios"] = [{"rt": float(a), "minimal": float(b), "comissao_pj": float(c)}
                            for a, b, c in df.dropna().itertuples(index=False)]

        if st.button("Salvar parâmetros", type="primary", key=f"{pid}_p_salvar"):
            comum.salvar_parametros("cfg_cavaletti", novo, cavaletti.salvar_config, "config_cavaletti.json")
        comum.botao_backup(novo, "config_cavaletti.json")


def render(ano):
    pid = f"cav{ano}"
    ss = st.session_state
    if "cfg_cavaletti" not in ss:
        ss["cfg_cavaletti"] = cavaletti.carregar_config()
    cavaletti.completar(ss["cfg_cavaletti"])
    k = lambda nome: f"{pid}_{nome}"

    if comum.adm_logado():
        parametros(ano, pid)
    cfg = ss["cfg_cavaletti"]
    municipios = cfg["municipios"]

    comum.cabecalho(f"Venda Assistida Cavaletti {ano}",
                    "NF de produto emitida pela Cavaletti · NF de serviço emitida pela Minimal · "
                    "só capital e Grande São Paulo"
                    + (" · CBS/IBS no lugar de PIS/COFINS" if ano == "2027" else ""))
    liberado, motivo = cavaletti.pronto_para_uso(cfg, ano)
    if not liberado:
        comum.aviso_bloqueado(motivo)
    pode_calcular = liberado or comum.adm_logado()

    def consultar_cnpj():
        dados = consulta.consultar(ss.get(k("cnpj"), ""), servicos.token_cnpja(st))
        ss[k("consulta")] = dados
        if dados.get("ok"):
            if not ss.get(k("cliente")):
                ss[k("cliente")] = dados.get("razao_social", "")
            if not ss.get(k("municipio")) and dados.get("uf") == "SP":
                achado = [m for m in municipios if _norm(m) == _norm(dados.get("municipio"))]
                if achado:
                    ss[k("municipio")] = achado[0]

    with st.container(border=True):
        st.subheader("1. Cliente")
        c1, c2 = st.columns(2)
        if k("data") not in ss:
            ss[k("data")] = comum.hoje()      # data de Brasília (o servidor está em UTC)
        c1.date_input("Data", format="DD/MM/YYYY", key=k("data"))
        c2.text_input("Vendedor", key=k("vendedor"))
        c1.text_input("Cliente", key=k("cliente"))
        c2.text_input("Orçamento", key=k("orcamento"))
        c1, c2, c3 = st.columns([2, 1, 2], vertical_alignment="bottom")
        c1.text_input("CNPJ do cliente (opcional)", key=k("cnpj"), placeholder="00.000.000/0000-00")
        c2.button("🔎 Consultar", on_click=consultar_cnpj, width="stretch", key=k("btn_cnpj"))
        c3.text_input("Arquiteto (RT), se houver", key=k("arquiteto"))
        cons = ss.get(k("consulta"))
        if cons:
            if cons.get("ok"):
                st.caption(f"{cons['razao_social']} · {cons['municipio']}/{cons['uf']} · "
                           f"consulta em {cons['data_hora']}")
            else:
                st.caption(cons.get("erro", ""))
        st.selectbox("Município de entrega *", municipios, index=None, key=k("municipio"),
                     placeholder="Selecione",
                     help="A venda assistida só vale para entrega na capital e na Grande São Paulo.")

    with st.container(border=True):
        st.subheader("2. Produtos (site Cavaletti)")
        comum.campo_numero("Valor dos produtos — total da compra no site Cavaletti (com IPI) *", k("valor"),
                           help="Campo TOTAL DA COMPRA do carrinho no site da Cavaletti (preço cheio, já com o "
                                "markup e o IPI). Pode colar o valor: a calculadora acerta pontos e vírgulas.")

    with st.container(border=True):
        st.subheader("3. Desconto e RT")
        c1, c2 = st.columns(2)
        with c1:
            comum.campo_numero(f"Desconto da política (%) * — até {cfg['desconto_maximo']:g}%".replace(".", ","),
                               k("politica"), casas=7, maximo=100.0)
        opcoes = [c["rt"] for c in cfg["cenarios"]]
        c2.selectbox("RT do arquiteto *", opcoes, index=None, key=k("rt"), placeholder="Selecione",
                     format_func=lambda rt: _rotulo_cenario(cavaletti.cenario(cfg, rt)))

    def entradas_atuais():
        return dict(valor_produtos=ss.get(k("valor")), politica=ss.get(k("politica")), rt=ss.get(k("rt")),
                    municipio=ss.get(k("municipio")))

    def meta_atual():
        return dict(vendedor=ss.get(k("vendedor"), ""), cliente=ss.get(k("cliente"), ""),
                    orcamento=ss.get(k("orcamento"), ""), arquiteto=ss.get(k("arquiteto"), ""))

    rotulo = "Calcular" if liberado else "Simular (Adm)"
    if st.button(rotulo, type="primary", key=k("calcular"), disabled=not pode_calcular):
        e = entradas_atuais()
        falta = []
        if not e["municipio"]:
            falta.append("município de entrega")
        if not e["valor_produtos"]:
            falta.append("valor dos produtos")
        if e["politica"] is None:
            falta.append("desconto da política")
        if e["rt"] is None:
            falta.append("RT do arquiteto")
        if falta:
            st.error("Preencha: " + ", ".join(falta) + ".")
            ss.pop(k("sim"), None)
        else:
            r = cavaletti.calcular(e, cfg, ano)
            if r["politica_acima"]:
                st.error(f"Política de {comum.pct7(e['politica'])} acima do limite de "
                         f"{cfg['desconto_maximo']:g}%. Desconto maior só com a Diretoria.")
                ss.pop(k("sim"), None)
            elif r["servico_negativo"]:
                st.error("Com esse desconto o valor do pedido não cobre a NF da Cavaletti: não sobra NF de serviço.")
                ss.pop(k("sim"), None)
            else:
                ss[k("sim")] = dict(entrada=e, meta=dict(meta_atual(), data=ss.get(k("data")),
                                                         cnpj=consulta.formatar_cnpj(ss.get(k("cnpj"), ""))),
                                    r=r, enviado=None, liberado=liberado)

    if k("sim") not in ss:
        return

    sim = ss[k("sim")]
    e, meta, r = sim["entrada"], sim["meta"], sim["r"]
    desatualizado = e != entradas_atuais() or any(meta[c] != v for c, v in meta_atual().items())
    cen = r["cenario"]

    linhas_focco = [
        ("Total Itens (tabela 311 · Cavaletti, sem IPI)", r["total_itens"]),
        ("Política (aplicável aos itens)", comum.pct7(e["politica"])),
        ("Valor dos itens", r["itens_liquido"]),
        ("IPI", r["ipi_itens"]),
        ("Valor total do orçamento", r["total"]),
    ]
    linhas_pedido = [
        ("Valor dos produtos (site Cavaletti)", r["valor_produtos"]),
        ("Valor total do pedido", r["total"]),
        (f"NF de produto · Cavaletti ({fmt_pct(r['share_produto'])})", r["nf_produto"]),
        ("  · IPI incluído", r["ipi_nf"]),
        (f"NF de serviço · Minimal ({fmt_pct(r['share_servico'])})", r["nf_servico"]),
    ]
    if ano == "2027":
        linhas_pedido += [("  · CBS (por fora)", r["cbs"]), ("  · IBS (por fora)", r["ibs"]),
                          ("  · total da NF de serviço", r["nf_servico_total"]),
                          ("Total para o cliente", r["total_cliente"])]
    linhas_servico = [(f"RT do arquiteto ({fmt_pct(r['rt_pct'])} do pedido)", r["rt"]),
                      (f"ISS ({cfg[ano]['iss']:g}%)".replace(".", ","), r["iss"])]
    if ano == "2026":
        linhas_servico.append((f"PIS/COFINS ({cfg[ano]['pis_cofins']:g}%)".replace(".", ","), r["pis_cofins"]))
    linhas_servico += [
        (f"Frete interno ({cfg['frete_interno']:g}% da NF Cavaletti)".replace(".", ","), r["frete"]),
        (f"Montagem interna ({cfg['montagem_interna']:g}% da NF Cavaletti)".replace(".", ","), r["montagem"]),
        (f"Comissão do PJ ({fmt_pct(r['comissao_pct'])} da NF de serviço)", r["comissao"]),
        ("Comissionamento empresa (MC Minimal)", r["empresa"]),
    ]
    if r["ir"]:
        linhas_servico += [("IRPJ/CSLL estimado", r["ir"]), ("Resultado da empresa", r["resultado_empresa"])]

    with st.container(border=True):
        st.subheader("Resumo do pedido")
        if not sim["liberado"]:
            st.caption("🔒 Simulação do Adm: cálculo ainda não liberado para o Comercial.")
        if desatualizado:
            st.warning("Os dados do formulário mudaram depois deste cálculo. Clique em **Calcular** de novo.")
        st.markdown("**Lançar no orçamento do Focco** (só as cadeiras, sem frete, montagem ou DIFAL)")
        for t, v in linhas_focco:
            txt = v if isinstance(v, str) else formatar(v)
            st.write(md(f"{t}: **{txt}**" if t.startswith("Valor total") else f"{t}: {txt}"))
        st.markdown("**Pedido: divisão entre as notas (cláusula do contrato)**")
        for t, v in linhas_pedido:
            st.write(md(f"{t}: **{formatar(v)}**" if t == "Valor total do pedido" else f"{t}: {formatar(v)}"))
        st.markdown("**NF de serviço: RT, impostos e comissão**")
        for t, v in linhas_servico:
            st.write(md(f"{t}: **{formatar(v)}**" if t.startswith("Comissionamento") else f"{t}: {formatar(v)}"))
        st.caption(md(f"Cenário {_rotulo_cenario(cen)} · comissão do PJ = {fmt_pct(r['comissao_sobre_pedido'])} "
                      f"do pedido · comissionamento empresa = {fmt_pct(r['empresa_sobre_pedido'])} do pedido."))
        if ano == "2027":
            st.caption("A NF de produto da Cavaletti em 2027 também terá CBS/IBS próprios, destacados "
                       "pelo fabricante, que não estão neste total.")

    if desatualizado:
        return

    versao = f"Venda Assistida Cavaletti {ano}"
    cab = [("Data:", meta["data"].strftime("%d/%m/%Y") if meta["data"] else ""),
           ("Vendedor:", meta["vendedor"]), ("Cliente:", meta["cliente"]), ("CNPJ:", meta["cnpj"]),
           ("Orçamento:", meta["orcamento"]), ("Arquiteto (RT):", meta["arquiteto"] or "-"),
           ("Entrega:", f"{e['municipio']}/SP"), ("Cenário:", _rotulo_cenario(cen))]

    def pdf(admin):
        blocos = [("Lançar no orçamento do Focco", linhas_focco),
                  ("Pedido: divisão entre as notas", linhas_pedido)]
        if admin:
            blocos.append(("NF de serviço: RT, impostos e comissão", linhas_servico))
        else:
            blocos.append(("RT", [(f"RT do arquiteto ({fmt_pct(r['rt_pct'])})", r["rt"])]))
        return comum.gerar_pdf(versao + (" · Adm Comercial" if admin else ""), cab, blocos,
                               senha=comum.senha_adm() if admin else None)

    base = comum.nome_base(meta)
    st.download_button("📄 Baixar PDF do Resultado", data=pdf(False), file_name=f"{base}.pdf",
                       mime="application/pdf", key=k("pdf"))
    if not sim["liberado"]:
        return

    def montar_envio(quando):
        n = comum.n
        linha = [quando, versao, meta["data"].strftime("%d/%m/%Y") if meta["data"] else "",
                 meta["vendedor"], meta["cliente"], meta["cnpj"], meta["orcamento"], "",
                 meta["arquiteto"], e["municipio"], n(r["valor_produtos"]), float(e["politica"]),
                 n(r["total_itens"]), n(r["share_produto"] * 100), n(r["share_servico"] * 100),
                 n(r["nf_produto"]), n(r["ipi_nf"]), n(r["nf_servico"]), n(r["cbs"]), n(r["ibs"]),
                 n(r["total_cliente"]), n(r["rt_pct"] * 100), n(r["rt"]), n(r["iss"]), n(r["pis_cofins"]),
                 n(r["frete"]), n(r["montagem"]), n(r["comissao_pct"] * 100), n(r["comissao"]), n(r["empresa"])]
        pdf_adm = pdf(True)
        assunto = f"Simulação {versao} · {meta['orcamento']} · {meta['cliente']} · {meta['vendedor']}"
        corpo = (f"<p>Simulação enviada pela Calculadora Comercial ({versao}) em {quando}.</p>"
                 "<table cellpadding='4'>"
                 + "".join(f"<tr><td>{t.strip()}</td><td><b>{v if isinstance(v, str) else formatar(v)}</b></td></tr>"
                           for t, v in linhas_focco + linhas_pedido + linhas_servico)
                 + "</table><p>O PDF do Adm Comercial é protegido por senha.</p>")
        return linha, assunto, corpo, [(f"ADM_{base}.pdf", pdf_adm), (f"{base}.pdf", pdf(False))], pdf_adm

    comum.bloco_envio(sim, meta, "va", montar_envio, base)
