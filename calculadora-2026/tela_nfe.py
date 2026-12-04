# tela_nfe.py
# Tela do cálculo de NF-e Minimal (2026 e 2027).

import json
from decimal import Decimal

import pandas as pd
import streamlit as st

import calculo
import calculo_2027
import comum
import consulta
import descontos
import servicos
from calculo import (CONSUMIDOR_FINAL, CONTRIBUINTE, ITENS, NAO_CONTRIBUINTE, PEDIDO,
                     REPRESENTANTES)
from comum import formatar, md

OPCOES = ["Calcular", "Informar valor negociado", "Não contratar"]
MODO_PCT = "Informar o % da política"
MODO_ALVO = "Informar o valor final desejado"
MODO_COM = "Escolher a comissão desejada"
LANC_PEDIDO = "Ao pedido"
LANC_ITENS = "Diluído aos itens"
END_SIM = "Sim, entrega e faturamento neste endereço"
END_NAO = "Não, a entrega é em outro endereço"
CHAVE_COM = "cfg_comercial"

MODULOS = {
    "2026": dict(motor=calculo, arquivo="config.json", titulo="Cálculo NF-e 2026",
                 subtitulo="Regras de 2026 · lucro real"),
    "2027": dict(motor=calculo_2027, arquivo="config_2027.json", titulo="Cálculo NF-e 2027",
                 subtitulo="Reforma tributária: CBS e IBS no lugar de PIS/COFINS · lucro real"),
}


# ==================================================================
# Parâmetros (Adm)
# ==================================================================
def _editor_comum(novo, pid):
    st.subheader("Lucro e IR")
    res = novo["resultado"]
    res["margem_frete_montagem"] = st.number_input(
        "Margem líquida sobre frete e montagem (%)", value=float(res["margem_frete_montagem"]),
        step=0.5, help="0 = repassa só o custo e os impostos.", key=f"{pid}_p_margem")
    res["empresa_tem_lucro"] = st.checkbox(
        "Empresa com lucro no exercício (aplicar IRPJ/CSLL sobre a margem)",
        value=res["empresa_tem_lucro"], key=f"{pid}_p_lucro")
    res["aplicar_adicional_ir"] = st.checkbox(
        "Aplicar adicional de IR (10%)", value=res["aplicar_adicional_ir"], key=f"{pid}_p_adic")
    c1, c2, c3 = st.columns(3)
    res["irpj"] = c1.number_input("IRPJ (%)", value=float(res["irpj"]), key=f"{pid}_p_irpj")
    res["adicional_ir"] = c2.number_input("Adicional (%)", value=float(res["adicional_ir"]), key=f"{pid}_p_ad")
    res["csll"] = c3.number_input("CSLL (%)", value=float(res["csll"]), key=f"{pid}_p_csll")

    st.subheader("Frete")
    fr = novo["frete"]
    fr["pedido_minimo"] = st.number_input("Pedido mínimo Salis (R$)", value=float(fr["pedido_minimo"]), key=f"{pid}_p_min")
    fr["sp_capital_fora_horario"] = st.number_input(
        "SP Capital (%)", value=float(fr["sp_capital_fora_horario"]), key=f"{pid}_p_spc",
        help="Custo registrado para SP Capital (frete não cobrado do cliente).")
    fr["sp_interior"] = st.number_input("SP Interior (%)", value=float(fr["sp_interior"]), key=f"{pid}_p_spi")
    fr["sp_capital_sem_cobranca"] = st.checkbox(
        "Não cobrar frete e montagem em SP Capital", value=fr["sp_capital_sem_cobranca"], key=f"{pid}_p_spsem")

    st.subheader("Montagem")
    mo = novo["montagem"]
    mo["percentual"] = st.number_input("Montagem (% dos produtos)", value=float(mo["percentual"]), key=f"{pid}_p_mpct")
    mo["valor_km"] = st.number_input("Valor por km (R$)", value=float(mo["valor_km"]), key=f"{pid}_p_km")

    st.subheader("Tabela por estado (%)")
    df = pd.DataFrame.from_dict(novo["estados"], orient="index")
    df.index.name = "UF"
    df = st.data_editor(df, key=f"{pid}_p_estados", column_config={
        "icms_interestadual": "ICMS inter.", "difal": "DIFAL", "fcp": "FCP",
        "salis_capital": "Salis Capital", "salis_interior": "Salis Interior"})
    novo["estados"] = {uf: {k: (None if pd.isna(v) else float(v)) for k, v in linha.items()}
                       for uf, linha in df.iterrows()}


def parametros(ano, pid, chave_cfg):
    mod = MODULOS[ano]
    cfg = st.session_state[chave_cfg]
    with st.sidebar.expander(f"⚙️ Parâmetros · NF-e {ano}", expanded=False):
        novo = json.loads(json.dumps(cfg))
        imp = novo["impostos"]
        st.subheader("Impostos")
        if ano == "2026":
            imp["ipi"] = st.number_input("IPI (%)", value=float(imp["ipi"]), step=0.05, key=f"{pid}_p_ipi")
            imp["pis_cofins"] = st.number_input("PIS/COFINS (%)", value=float(imp["pis_cofins"]), step=0.05, key=f"{pid}_p_pc")
            imp["credito_pis_cofins_frete"] = st.checkbox(
                "Crédito de PIS/COFINS sobre o frete", value=imp["credito_pis_cofins_frete"], key=f"{pid}_p_cf")
            imp["credito_pis_cofins_montagem"] = st.checkbox(
                "Crédito de PIS/COFINS sobre a montagem", value=imp["credito_pis_cofins_montagem"], key=f"{pid}_p_cm")
            imp["pis_cofins_sobre_difal_embutido"] = st.checkbox(
                "PIS/COFINS sobre o valor embutido (DIFAL/FCP e ICMS s/ IPI)",
                value=imp.get("pis_cofins_sobre_difal_embutido", True), key=f"{pid}_p_pce")
            imp["icms_sobre_ipi_e_difal_sem_ie"] = st.checkbox(
                "Não contribuinte: ICMS sobre o IPI e o DIFAL/FCP embutido",
                value=imp.get("icms_sobre_ipi_e_difal_sem_ie", True), key=f"{pid}_p_ie")
        else:
            definida = imp.get("cbs") is not None
            cbs_ok = st.checkbox("Alíquota da CBS definida", value=definida, key=f"{pid}_p_cbsdef")
            imp["cbs"] = (st.number_input("CBS (%)", value=float(imp.get("cbs") or 8.7), step=0.05,
                                          key=f"{pid}_p_cbs") if cbs_ok else None)
            imp["ibs"] = st.number_input("IBS (%)", value=float(imp.get("ibs") or 0), step=0.05, key=f"{pid}_p_ibs")
            imp["ipi"] = st.number_input("IPI (%)", value=float(imp.get("ipi") or 0), step=0.05, key=f"{pid}_p_ipi",
                                         help="Zero em 2027, salvo produtos com incentivo na Zona Franca.")
            imp["cbs_ibs_na_base_icms"] = st.checkbox(
                "CBS/IBS na base do ICMS (entendimento de SP e PR)",
                value=imp.get("cbs_ibs_na_base_icms", True), key=f"{pid}_p_base")
            imp["credito_cbs_frete"] = st.checkbox(
                "Crédito de CBS/IBS sobre o frete", value=imp.get("credito_cbs_frete", True), key=f"{pid}_p_cf")
            imp["credito_cbs_montagem"] = st.checkbox(
                "Crédito de CBS/IBS sobre a montagem", value=imp.get("credito_cbs_montagem", True), key=f"{pid}_p_cm")
        imp["icms_sobre_ipi_ie_uso_consumo"] = st.checkbox(
            "Contribuinte consumidor final: ICMS sobre o IPI",
            value=imp.get("icms_sobre_ipi_ie_uso_consumo", False), key=f"{pid}_p_uc")
        if ano == "2027":
            novo["liberado"] = st.checkbox("Liberar este cálculo para o Comercial",
                                           value=novo.get("liberado", False), key=f"{pid}_p_lib",
                                           disabled=imp.get("cbs") is None)
            if imp.get("cbs") is None:
                novo["liberado"] = False

        _editor_comum(novo, pid)

        if st.button("Salvar parâmetros", type="primary", key=f"{pid}_p_salvar"):
            comum.salvar_parametros(chave_cfg, novo, mod["motor"].salvar_config, mod["arquivo"])
        comum.botao_backup(novo, mod["arquivo"])


def parametros_comerciais(pid):
    """Condições de pagamento e limites da política (vale para 2026 e 2027)."""
    com = st.session_state[CHAVE_COM]
    with st.sidebar.expander("⚙️ Condições de pagamento e política", expanded=False):
        novo = json.loads(json.dumps(com))
        par = novo["calculo_condicao"]
        st.subheader("Cálculo da condição")
        par["custo_capital_mensal"] = st.number_input(
            "Custo do capital (% ao mês)", value=float(par["custo_capital_mensal"]), step=0.1, key=f"{pid}_c_cap")
        par["tempo_fabricacao_dias"] = st.number_input(
            "Tempo de fabricação (dias)", value=int(par["tempo_fabricacao_dias"]), step=1, key=f"{pid}_c_fab")
        par["prazo_sinal_dias"] = st.number_input(
            "Prazo do sinal / antecipado (dias)", value=int(par["prazo_sinal_dias"]), step=1, key=f"{pid}_c_sin")
        par["ponto_zero_ddf"] = st.number_input(
            "Ponto 0 (DDF)", value=int(par["ponto_zero_ddf"]), step=1, key=f"{pid}_c_p0",
            help="Condição de referência, sem desconto nem acréscimo. Hoje: (1X) 30 DDF.")
        par["arredondamento"] = st.number_input(
            "Arredondar para múltiplos de (%)", value=float(par["arredondamento"]), step=0.25, key=f"{pid}_c_arr")

        novo["divisao_servico_pct"] = st.number_input(
            "Divisão: % do pedido de serviço", value=float(novo.get("divisao_servico_pct", 40)), step=1.0,
            key=f"{pid}_c_serv", help="Parte do Valor Total que vai para o pedido de serviço. O restante fica no de produtos.")

        st.subheader("Limite da política por equipe (%)")
        lim = pd.DataFrame({"Equipe": list(novo["limites_politica"].keys()),
                            "Limite (%)": list(novo["limites_politica"].values())})
        lim = st.data_editor(lim, num_rows="dynamic", hide_index=True, key=f"{pid}_c_lim")
        novo["limites_politica"] = {str(r["Equipe"]).strip(): float(r["Limite (%)"])
                                    for _, r in lim.iterrows() if str(r["Equipe"]).strip() and not pd.isna(r["Limite (%)"])}
        novo["politica_desconta_acrescimos_aos_itens"] = st.checkbox(
            "Política da capa lançada \"Aplicável ao Pedido\" (compensar DIFAL/FCP e desconto SERVIÇO)",
            value=novo.get("politica_desconta_acrescimos_aos_itens", False), key=f"{pid}_c_desc",
            help="Testes no Focco: com a política da capa \"Aplicável ao Pedido\", ela também incide sobre o que "
                 "é lançado aos itens (DIFAL, FCP, desconto SERVIÇO) e a calculadora precisa compensar. "
                 "Com a política \"Aplicável aos Itens\" (padrão da calculadora) ou por item, não incide: deixe desmarcado.")

        st.subheader("Condições")
        st.caption("Parcelas: prazo em DDF (ou SINAL) e % da parcela, separadas por ponto e vírgula. "
                   "Ex.: SINAL:50; 30:50")
        linhas = []
        for c in novo["condicoes"]:
            pm, calc, ap = descontos.percentual_condicao(c["parcelas"], par)
            linhas.append({"Ativa": c.get("ativa", True), "Código": c["codigo"], "Descrição": c["descricao"],
                           "Parcelas": descontos.parcelas_texto(c["parcelas"]),
                           "Prazo médio": round(float(pm or 0), 1), "Calculado (%)": round(float(calc), 2),
                           "Aplicado (%)": float(ap), "No Focco (%)": c.get("percentual_erp"),
                           "Exclusiva de cliente": c.get("exclusiva_cliente", ""),
                           "Usar % do Focco": bool(c.get("usar_percentual_erp", False)),
                           "Situação": descontos.situacao_condicao(c, com)[1],
                           "Observação": c.get("obs", "")})
        st.caption("O vendedor só vê as condições com situação Disponível: ativas, não exclusivas de cliente "
                   "e com o % do Focco igual ao calculado (sem política no Focco = 0%), ou marcadas "
                   "para usar o % do Focco. "
                   "As demais ele solicita a Custos.")
        df = st.data_editor(pd.DataFrame(linhas), num_rows="dynamic", hide_index=True, key=f"{pid}_c_cond",
                            disabled=["Prazo médio", "Calculado (%)", "Aplicado (%)", "Situação"])
        novo["condicoes"] = [
            dict(codigo=int(r["Código"]), descricao=str(r["Descrição"]).strip(),
                 parcelas=descontos.parcelas_de_texto(r["Parcelas"]), ativa=bool(r["Ativa"]),
                 percentual_erp=None if pd.isna(r["No Focco (%)"]) else float(r["No Focco (%)"]),
                 exclusiva_cliente="" if pd.isna(r["Exclusiva de cliente"]) else str(r["Exclusiva de cliente"]).strip(),
                 usar_percentual_erp=bool(r["Usar % do Focco"]) if not pd.isna(r["Usar % do Focco"]) else False,
                 obs="" if pd.isna(r["Observação"]) else str(r["Observação"]))
            for _, r in df.iterrows() if not pd.isna(r["Código"]) and str(r["Descrição"]).strip()]

        if st.button("Salvar condições e política", type="primary", key=f"{pid}_c_salvar"):
            comum.salvar_parametros(CHAVE_COM, novo, descontos.salvar_config, "config_comercial.json")
        comum.botao_backup(novo, "config_comercial.json")


# ==================================================================
# Tela
# ==================================================================
def render(ano):
    mod = MODULOS[ano]
    motor = mod["motor"]
    pid = f"nfe{ano}"
    chave_cfg = f"cfg_{pid}"
    ss = st.session_state
    if chave_cfg not in ss:
        ss[chave_cfg] = motor.carregar_config()
    cfg = ss[chave_cfg]
    if CHAVE_COM not in ss:
        ss[CHAVE_COM] = descontos.carregar_config()
    k = lambda nome: f"{pid}_{nome}"   # chaves dos campos desta tela

    if comum.adm_logado():
        parametros(ano, pid, chave_cfg)
        parametros_comerciais(pid)
        cfg = ss[chave_cfg]
    com = ss[CHAVE_COM]
    conds = {c["codigo"]: c for c in descontos.condicoes_ativas(com)}
    limites = com["limites_politica"]

    def tabela_propria(equipe):
        """Tabela de comissão própria da equipe, sem divisão de venda (ex.: Equipe PJ)."""
        cm_ = com.get("comissao") or {}
        return (cm_.get("por_equipe") or {}).get(equipe) if equipe in cm_.get("equipes", []) else None

    def pode_dividir(equipe):
        """Equipe PJ e Representantes não dividem o pedido em produto e serviço."""
        return ano == "2026" and equipe not in com.get("equipes_sem_divisao_produto_servico", [])

    def dividir_ativo():
        return bool(ss.get(k("dividir"))) and pode_dividir(ss.get(k("equipe")))

    def lim_rotulo(equipe):
        return float(limites[equipe])

    def limite_efetivo(equipe, faixas):
        """Limite de desconto.
        Equipe Interna: o RT limita o desconto (Sem RT 45%, RT 5% 40%, RT 10% 30%).
        Equipe PJ (tabela própria, sem RT): limite da equipe (52%); comissão só até a última faixa (50%)."""
        lim_eq = limites.get(equipe)
        if lim_eq is None or not faixas or tabela_propria(equipe):
            return lim_eq
        return min(float(lim_eq), float(faixas[-1][0]))

    def precisa_rt(equipe):
        """Equipe com tabela de comissão por RT (Equipe Interna): o RT é obrigatório."""
        cm_ = com.get("comissao") or {}
        return equipe in cm_.get("equipes", []) and not tabela_propria(equipe)

    def ipi_itens_atuais():
        if not ss.get(k("tem_ipi")):
            return []
        return [dict(item=x["item"], valor=x["valor"], ipi=x["pct"])
                for x in linhas_editor("ipi_editor", "IPI (%)")]

    def excecoes_atuais():
        if not ss.get(k("tem_exc")):
            return []
        return linhas_editor("exc_editor", "Desconto (%)")

    def linhas_editor(chave, col_pct):
        est = ss.get(k(chave)) or {}
        linhas = [dict(l) for l in est.get("added_rows", [])]
        for i, mud in (est.get("edited_rows") or {}).items():
            if int(i) < len(linhas):
                linhas[int(i)].update(mud)
        apagar = set(est.get("deleted_rows") or [])
        out = []
        for i, l in enumerate(linhas):
            if i in apagar:
                continue
            tv, tp = l.get("Valor de tabela (R$)"), l.get(col_pct)
            vazio = lambda t: t is None or (isinstance(t, float) and t != t) or not str(t).strip()
            if vazio(tv) and vazio(tp) and vazio(l.get("Item")):
                continue
            v = None if vazio(tv) else ler_valor(tv)
            pct_i = None if vazio(tp) else ler_pct(tp)
            out.append(dict(item=str(l.get("Item") or f"Item {i + 1}").strip(), valor=v, pct=pct_i,
                            txt_valor="" if vazio(tv) else str(tv), txt_pct="" if vazio(tp) else str(tp)))
        return out

    def ler_valor(t):
        """Valor colado ou digitado (12.345,67 · 12345.67 · R$ 1.360,00)."""
        if isinstance(t, (int, float)):
            return float(t)
        v = comum.numero_br(t)
        return v if v is not None and v >= 0 else None

    def ler_pct(t):
        """Percentual: 13,5141318 · 13.5141318 · 13,5% (ponto sozinho é decimal)."""
        if isinstance(t, (int, float)):
            return float(t)
        t = str(t).strip()
        if t.count(".") == 1 and "," not in t:
            t = t.replace(".", ",")
        v = comum.numero_br(t)
        return v if v is not None and 0 <= v <= 100 else None

    def avisos_editor(chave, col_pct):
        """Mostra embaixo da tabela o que foi entendido de cada linha e o que não foi reconhecido."""
        linhas = linhas_editor(chave, col_pct)
        ruins = [x["item"] for x in linhas if (x["txt_valor"] and x["valor"] is None)
                 or (x["txt_pct"] and x["pct"] is None)]
        if ruins:
            st.caption(":red[Valor não reconhecido em: " + ", ".join(ruins)
                       + ". Exemplos: valor 12.345,67 · percentual 13,5141318]")
        ok = [x for x in linhas if x["valor"] is not None and x["pct"] is not None]
        if ok:
            st.caption("Entendido: " + " · ".join(f"{x['item']}: {formatar(Decimal(str(x['valor'])))} a "
                                                  + comum.pct7(x["pct"]) for x in ok))

    comum.cabecalho(mod["titulo"], mod["subtitulo"])
    liberado, motivo = (True, "") if ano == "2026" else motor.pronto_para_uso(cfg)
    if not liberado:
        comum.aviso_bloqueado(motivo)
    pode_calcular = liberado or comum.adm_logado()

    # ---------------- Consulta pelo CNPJ ----------------
    def destino_km():
        """Endereço de entrega para a rota da montagem ('' se não houver consulta do CNPJ)."""
        cons = ss.get(k("consulta")) or {}
        if not (cons.get("ok") and cons.get("cnpj") == consulta.so_digitos(ss.get(k("cnpj"), ""))
                and cons.get("endereco")):
            cep = consulta.so_digitos(ss.get(k("cep_montagem"), ""))
            uf = next((sg for sg, nome in consulta.UF_NOME.items() if nome == ss.get(k("estado"))), "")
            return f"CEP {cep[:5]}-{cep[5:]}" + (f" · UF {uf}" if uf else "") if len(cep) == 8 else ""
        if ss.get(k("end_confirma")) == END_NAO:
            return (ss.get(k("end_entrega")) or "").strip()
        return cons["endereco"]

    def destino_consultado():
        """(estado, cidade) do local de entrega segundo a consulta de CNPJ, ou None."""
        cons = ss.get(k("consulta")) or {}
        if not (cons.get("ok") and cons.get("cnpj") == consulta.so_digitos(ss.get(k("cnpj"), ""))):
            return None
        conf = ss.get(k("end_confirma"))
        if conf == END_SIM:
            return cons.get("estado"), cons.get("cidade")
        if conf == END_NAO:
            ce = ss.get(k("consulta_entrega")) or {}
            if ce.get("ok") and ce.get("cnpj") == consulta.so_digitos(ss.get(k("cnpj_entrega"), "")):
                return ce.get("estado"), ce.get("cidade")
        return None

    def atualizar_km(dest, forcar=False):
        if not forcar and ss.get(k("km_dest")) == dest:
            return
        km, msg = servicos.distancia_km(st, dest)
        if km is not None:
            msg += " · ida e volta: " + f"{km:,.0f}".replace(",", ".") + " km."
        ss[k("km_dest")], ss[k("km_auto")], ss[k("km_msg")] = dest, km, msg

    def consultar_entrega():
        dados = consulta.consultar(ss.get(k("cnpj_entrega"), ""), servicos.token_cnpja(st))
        dados["cnpj"] = consulta.so_digitos(ss.get(k("cnpj_entrega"), ""))
        ss[k("consulta_entrega")] = dados
        if not dados.get("ok"):
            return
        if dados.get("endereco"):
            ss[k("end_entrega")] = dados["endereco"]
        if dados.get("estado") in cfg["estados"]:
            ss[k("estado")] = dados["estado"]
        if dados.get("cidade"):
            ss[k("cidade")] = dados["cidade"]

    def consultar_cnpj():
        dados = consulta.consultar(ss.get(k("cnpj"), ""), servicos.token_cnpja(st))
        dados["cnpj"] = consulta.so_digitos(ss.get(k("cnpj"), ""))
        ss[k("consulta")] = dados
        if not dados.get("ok"):
            return
        if dados.get("estado") in cfg["estados"]:
            ss[k("estado")] = dados["estado"]
        if dados.get("cidade"):
            ss[k("cidade")] = dados["cidade"]
        if dados.get("contribuinte_ie") is True and dados.get("cnae_alerta"):
            ss[k("contribuinte")] = None      # IE + atividade de risco: o vendedor confirma
        elif dados.get("contribuinte_ie") is not None:
            ss[k("contribuinte")] = CONTRIBUINTE if dados["contribuinte_ie"] else NAO_CONTRIBUINTE
        if not ss.get(k("cliente")) and dados.get("razao_social"):
            ss[k("cliente")] = dados["razao_social"]

    with st.container(border=True):
        st.subheader("1. Cliente")
        c1, c2 = st.columns(2)
        if k("data") not in ss:
            ss[k("data")] = comum.hoje()      # data de Brasília (o servidor está em UTC)
        c1.date_input("Data", format="DD/MM/YYYY", key=k("data"))
        c2.text_input("Vendedor", key=k("vendedor"))
        c1.text_input("Cliente", key=k("cliente"))
        c2.text_input("Orçamento", key=k("orcamento"))
        c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
        c1.text_input("CNPJ do cliente", key=k("cnpj"), placeholder="00.000.000/0000-00",
                      help="A consulta preenche UF, cidade e se o cliente é contribuinte.")
        c2.button("🔎 Consultar CNPJ", on_click=consultar_cnpj, width="stretch", key=k("btn_cnpj"))

        cons = ss.get(k("consulta"))
        if cons and cons.get("cnpj") != consulta.so_digitos(ss.get(k("cnpj"), "")):
            cons = None
        if cons:
            if not cons.get("ok"):
                st.warning(cons.get("erro", "Consulta indisponível.") + " Preencha os campos abaixo.")
            else:
                linhas = [f"**{cons['razao_social']}**",
                          f"{cons['municipio']}/{cons['uf']} · situação: {cons['situacao'] or '—'} · "
                          f"Simples Nacional: {cons['simples'] or '—'}"]
                if cons.get("cnae"):
                    c = cons["cnae"]
                    linhas.append(f"Atividade principal: {c[:4]}-{c[4]}/{c[5:]} {cons.get('cnae_texto', '')}")
                if cons.get("endereco"):
                    linhas.append(f"Endereço: {cons['endereco']}")
                if cons.get("ie_texto"):
                    linhas.append(f"Inscrição estadual: {cons['ie_texto']}")
                linhas.append(f"Consulta em {cons['data_hora']} · {cons['fonte']}")
                st.success("  \n".join(linhas))
                if cons.get("endereco"):
                    st.radio("O endereço de entrega e de faturamento é este e está correto? *",
                             [END_SIM, END_NAO], index=None, key=k("end_confirma"), horizontal=True)
                    if ss.get(k("end_confirma")) == END_NAO:
                        e1, e2 = st.columns([3, 1], vertical_alignment="bottom")
                        e1.text_input("CNPJ do local de entrega *", key=k("cnpj_entrega"),
                                      placeholder="00.000.000/0000-00")
                        e2.button("🔎 Consultar entrega", on_click=consultar_entrega, width="stretch",
                                  key=k("btn_cnpj_entrega"))
                        ce = ss.get(k("consulta_entrega")) or {}
                        if ce and ce.get("cnpj") == consulta.so_digitos(ss.get(k("cnpj_entrega"), "")):
                            if ce.get("ok"):
                                st.success(f"**{ce['razao_social']}**  \n"
                                           f"Endereço: {ce.get('endereco') or '—'}  \n"
                                           f"Situação: {ce.get('situacao') or '—'}"
                                           + (f" · Inscrição estadual: {ce['ie_texto']}" if ce.get("ie_texto") else ""))
                                if ce.get("situacao") and "ativa" not in ce["situacao"].lower():
                                    st.warning(f"CNPJ da entrega com situação {ce['situacao']}. Confirme com o ADM Comercial.")
                            else:
                                st.warning(ce.get("erro", "Consulta indisponível.") + " Informe o endereço abaixo.")
                        st.text_input("Endereço de entrega *", key=k("end_entrega"),
                                      placeholder="Rua, número, bairro, cidade/UF, CEP")
                        st.info("O estado e a cidade de destino abaixo seguem o local de entrega: "
                                "frete, montagem e DIFAL são calculados pelo destino. "
                                "Se o faturamento também for em outro endereço, fale com o ADM Comercial.")
                if cons.get("situacao") and "ativa" not in cons["situacao"].lower():
                    st.warning(f"Situação cadastral: {cons['situacao']}. Confirme com o Adm antes de seguir.")
                if cons.get("suframa"):
                    st.warning("Cliente com inscrição na SUFRAMA (Zona Franca / Área de Livre Comércio). "
                               "Os benefícios de ICMS e IPI não são tratados pela calculadora: "
                               "consulte o Adm Comercial antes de enviar a proposta.")
                if cons.get("contribuinte_ie") is True and cons.get("cnae_alerta"):
                    st.warning(f"⚠️ O cliente tem inscrição estadual, mas a atividade principal "
                               f"({cons['cnae_alerta']}) costuma ser de quem **não é contribuinte do ICMS** "
                               "na compra de móveis. Confirme com o cliente e marque abaixo. "
                               "Na dúvida, consulte o Financeiro: "
                               "marcar contribuinte por engano deixa o DIFAL fora do orçamento.  \n"
                               f"Conferir no [CCC – Cadastro Centralizado de Contribuintes]({consulta.LINK_CCC}): "
                               "IE habilitada, NF-e/NFC-e habilitadas e IE como destinatário obrigatória "
                               "indicam contribuinte.")
                elif cons.get("contribuinte_ie") is True:
                    st.info("Ter inscrição estadual não garante que o cliente é contribuinte do ICMS. "
                            "Confirme com o cliente se ele revende ou industrializa o produto e emite "
                            "NF-e de venda. Na dúvida, consulte o Financeiro.  \n"
                            f"Conferir no [CCC – Cadastro Centralizado de Contribuintes]({consulta.LINK_CCC}).")
                if cons.get("contribuinte_ie") is None:
                    st.info(f"A consulta não trouxe a inscrição estadual. Confira se o cliente é "
                            f"contribuinte no [Cadastro de Contribuintes (CCC)]({consulta.LINK_CCC}) "
                            f"ou no [Sintegra]({consulta.LINK_SINTEGRA}) e marque abaixo. "
                            f"CNPJ: {consulta.formatar_cnpj(cons['cnpj'])}")

    with st.container(border=True):
        st.subheader("2. Destino e perfil fiscal")
        c1, c2 = st.columns(2)
        c1.selectbox("Estado de destino (UF) *", list(cfg["estados"].keys()), index=None,
                     key=k("estado"), placeholder="Selecione")
        c2.radio("Cidade de destino *", ["Capital", "Interior"], index=None, key=k("cidade"), horizontal=True)
        st.radio("O cliente é: *", [CONTRIBUINTE, NAO_CONTRIBUINTE], index=None, key=k("contribuinte"),
                 horizontal=True,
                 help="Não contribuinte inclui clientes que têm IE mas não são contribuintes do ICMS.")
        if ss.get(k("contribuinte")) == CONTRIBUINTE:
            st.radio("Finalidade da compra: *", [REPRESENTANTES, CONSUMIDOR_FINAL], index=None,
                     key=k("finalidade"), horizontal=True,
                     help="Representantes: compra para revenda ou industrialização. "
                          "Consumidor final: compra para uso e consumo.")

    estado, cidade = ss.get(k("estado")), ss.get(k("cidade"))
    ref = destino_consultado()
    if ref and estado and ref[0] and estado != ref[0]:
        st.error(f"O estado de destino ({estado}) é diferente do endereço de entrega consultado ({ref[0]}). "
                 "Frete, montagem, km e DIFAL seguem o local de entrega: corrija o estado ou a resposta "
                 "sobre o endereço de entrega.")
    elif ref and cidade and ref[1] and cidade != ref[1]:
        st.warning(f"A consulta indica {ref[1]} para o endereço de entrega, mas foi marcado {cidade}. "
                   "Confirme antes de calcular.")
    sp_capital = estado == "São Paulo" and cidade == "Capital"
    sem_cobranca = sp_capital and cfg["frete"].get("sp_capital_sem_cobranca", True)

    with st.container(border=True):
        st.subheader("3. Produtos, condição e desconto")
        comum.campo_numero("Total Itens — valor de tabela, sem descontos (com ICMS embutido) *"
                           + (" — preço de 2027, sem CBS/IBS" if ano == "2027" else ""), k("total_tabela"),
                           help="Campo Total Itens da tela de Totais do orçamento, antes de condição e política. "
                                "Pode colar o valor do Focco: a calculadora acerta pontos e vírgulas.")
        st.selectbox("Condição de pagamento *", list(conds.keys()), index=None, key=k("condicao"),
                     format_func=lambda cod: descontos.rotulo_condicao(conds[cod], com),
                     placeholder="Selecione",
                     help="Só aparecem as condições cadastradas no Focco com o % conferido. "
                          "Se a condição não estiver na lista, solicite o cadastro da condição a Custos.")
        st.caption("A condição não está na lista? Solicite o cadastro da condição a Custos (custos@minimaldesign.com.br) antes de seguir.")
        c1, c2 = st.columns(2)
        c1.selectbox("Equipe do vendedor *", list(limites.keys()), index=None, key=k("equipe"),
                     placeholder="Selecione",
                     format_func=lambda eq: f"{eq} (política até {lim_rotulo(eq):g}%)".replace(".", ","))
        cm = com.get("comissao") or {}
        tem_tab = ss.get(k("equipe")) in cm.get("equipes", [])
        propria = tabela_propria(ss.get(k("equipe")))
        if tem_tab and not propria:
            c1.selectbox("RT do arquiteto *",
                         list(cm["divisoes"].keys()), index=None, key=k("divisao_venda"),
                         placeholder="Selecione",
                         help="O RT define o limite de desconto e a faixa de comissão: "
                              "Sem RT até 45% · RT 5% até 40% · RT 10% até 30%.")
        faixas = descontos.tabela_comissao(com, ss.get(k("equipe")), ss.get(k("divisao_venda")))
        modos = [MODO_PCT] + ([MODO_COM] if tem_tab else []) + [MODO_ALVO]
        if ss.get(k("modo_pol")) not in modos:
            ss[k("modo_pol")] = None
        c2.radio("Desconto da política *", modos, index=None, key=k("modo_pol"))
        limite = limite_efetivo(ss.get(k("equipe")), faixas)
        if ss.get(k("modo_pol")) == MODO_COM and not faixas:
            st.caption("Selecione o RT do arquiteto para escolher a comissão.")
        if ss.get(k("modo_pol")) == MODO_COM and faixas:
            st.selectbox("Comissão desejada *", list(range(len(faixas))), index=None, key=k("faixa"),
                         format_func=lambda i: descontos.rotulo_faixa(faixas, i), placeholder="Selecione",
                         help="A política fica no maior desconto da faixa escolhida (até o limite da equipe).")
        if ss.get(k("modo_pol")) == MODO_PCT:
            comum.campo_numero("Desconto da política (%) *", k("politica"), casas=7, maximo=100.0,
                               help="Aplicado sobre os itens já com a condição de pagamento, como no ERP.")
        elif ss.get(k("modo_pol")) == MODO_ALVO:
            comum.campo_numero("Valor total da NF desejado (R$) *", k("alvo"),
                            help="A calculadora encontra o % da política. Frete, montagem e DIFAL/FCP "
                                 "não são reduzidos para caber no valor, e o limite da equipe é respeitado.")
        st.checkbox("Alguns itens têm desconto diferente", key=k("tem_exc"),
                    help="Informe só os itens que fogem da regra. Os demais levam o desconto acima.")
        if ss.get(k("tem_exc")):
            st.caption("Valor do item = valor unitário de tabela × quantidade, sem desconto. "
                       "Os itens que não estão na lista levam o desconto padrão acima.")
            base_exc = pd.DataFrame({"Item": pd.Series(dtype="str"),
                                     "Valor de tabela (R$)": pd.Series(dtype="str"),
                                     "Desconto (%)": pd.Series(dtype="str")})
            st.data_editor(base_exc, num_rows="dynamic", hide_index=True, key=k("exc_editor"),
                           column_config={
                               "Item": st.column_config.TextColumn("Item (nº ou descrição)"),
                               "Valor de tabela (R$)": st.column_config.TextColumn(
                                   help="Ex.: 12.345,67 · pode colar do Focco"),
                               "Desconto (%)": st.column_config.TextColumn(help="Ex.: 13,5141318")})
            avisos_editor("exc_editor", "Desconto (%)")

        ipi_pad = float(cfg["impostos"].get("ipi") or 0)
        st.checkbox(f"Alguns itens têm IPI diferente de {ipi_pad:g}%".replace(".", ","), key=k("tem_ipi"),
                    help="Raro. Informe só os itens com IPI diferente; os demais usam o IPI padrão.")
        if ss.get(k("tem_ipi")):
            st.caption("Valor do item = valor unitário de tabela × quantidade, sem desconto. "
                       "Se o item também tem desconto diferente, use o mesmo nome nas duas listas.")
            base_ipi = pd.DataFrame({"Item": pd.Series(dtype="str"),
                                     "Valor de tabela (R$)": pd.Series(dtype="str"),
                                     "IPI (%)": pd.Series(dtype="str")})
            st.data_editor(base_ipi, num_rows="dynamic", hide_index=True, key=k("ipi_editor"),
                           column_config={
                               "Item": st.column_config.TextColumn("Item (nº ou descrição)"),
                               "Valor de tabela (R$)": st.column_config.TextColumn(
                                   help="Ex.: 12.345,67 · pode colar do Focco"),
                               "IPI (%)": st.column_config.TextColumn(help="Ex.: 6,5")})
            avisos_editor("ipi_editor", "IPI (%)")

    with st.container(border=True):
        st.subheader("4. Frete e montagem")
        c1, c2 = st.columns(2)
        with c1:
            st.radio("Frete *", OPCOES, index=None, key=k("frete_opcao"))
            if ss.get(k("frete_opcao")) == "Informar valor negociado":
                comum.campo_numero("Valor negociado do frete *", k("frete_negociado"), help="Custo do fornecedor confirmado com a Lia, sem impostos. A calculadora soma os impostos; ao cliente vai o valor com imposto.")
                st.file_uploader("Print da cotação do frete *", type=["png", "jpg", "jpeg"], key=k("cot_frete"),
                                 help="Imagem da cotação confirmada pela Lia. Vai no PDF da simulação.")
            if not sem_cobranca and ss.get(k("frete_opcao")) not in (None, "Não contratar"):
                st.radio("Lançamento do frete no Focco", [LANC_PEDIDO, LANC_ITENS], key=k("lanc_frete"),
                         horizontal=True,
                         help="Ao pedido: campo Valor de frete (Entrega › Transporte). Diluído aos itens: acréscimo "
                              "FRETE - DILUIDO AOS ITENS; entra no vProd e aumenta a base do frete e da montagem.")
        with c2:
            st.radio("Montagem *", OPCOES, index=None, key=k("montagem_opcao"))
            if ss.get(k("montagem_opcao")) == "Informar valor negociado":
                comum.campo_numero("Valor negociado da montagem *", k("montagem_negociada"), help="Custo do fornecedor confirmado com a Lia, sem impostos. A calculadora soma os impostos; ao cliente vai o valor com imposto.")
                st.file_uploader("Print da cotação da montagem *", type=["png", "jpg", "jpeg"], key=k("cot_montagem"),
                                 help="Imagem da cotação confirmada pela Lia. Vai no PDF da simulação.")
            if ss.get(k("montagem_opcao")) == "Calcular" and estado and cidade and not sp_capital:
                cons_ = ss.get(k("consulta")) or {}
                if not (cons_.get("ok") and cons_.get("cnpj") == consulta.so_digitos(ss.get(k("cnpj"), ""))
                        and cons_.get("endereco")):
                    st.text_input("CEP do local de montagem *", key=k("cep_montagem"),
                                  placeholder="00000-000",
                                  help="Sem CNPJ consultado, informe o CEP do local da montagem: a calculadora "
                                       "acha a distância pela rota.")
                    cep_ = consulta.so_digitos(ss.get(k("cep_montagem"), ""))
                    if cep_ and len(cep_) != 8:
                        st.caption(":red[CEP com 8 números. Exemplo: 12246-870]")
                dest = destino_km()
                if dest:
                    atualizar_km(dest)
                km_auto = ss.get(k("km_auto")) if dest and ss.get(k("km_dest")) == dest else None
                if km_auto is not None:
                    # CNPJ consultado e rota calculada: o km vem do endereço e não pode ser alterado
                    ss[k("km_ida_volta")] = km_auto
                    ss[k("km_veio_auto")] = True
                    st.number_input("Distância ida e volta (km) de Barueri-SP *", min_value=0.0, format="%.0f",
                                    key=k("km_ida_volta"), disabled=True,
                                    help="Rota de rodovia da fábrica (Av. Henrique Gonçalves Baptista, 2035 – "
                                         "Barueri) até o endereço de entrega, ida e volta.")
                    st.caption("🔒 " + ss[k("km_msg")] + " Calculado pelo endereço; não pode ser alterado.")
                else:
                    # a rota não saiu: o vendedor (ou o ADM) digita os km ida e volta; fica registrado no PDF
                    if ss.pop(k("km_veio_auto"), False):
                        ss.pop(k("km_ida_volta"), None)      # não aproveitar km calculado para outro endereço
                    if dest or comum.adm_logado():
                        st.number_input("Distância ida e volta (km) de Barueri-SP * (informar)", min_value=0.0,
                                        format="%.0f", key=k("km_ida_volta"),
                                        **({} if k("km_ida_volta") in ss else {"value": None}),
                                        help="A rota não foi calculada pelo endereço. Informe os km de rodovia da fábrica "
                                             "(Barueri) até o local da montagem, ida e volta. O valor vai identificado no PDF.")
                        if dest and ss.get(k("km_msg")):
                            st.warning(ss[k("km_msg")].replace(" Informe os km manualmente.", "").rstrip(". ")
                                       + ". Informe os km ida e volta acima ou tente calcular de novo.")
                            st.button("🔄 Tentar calcular os km de novo", key=k("btn_km"),
                                      on_click=lambda d=dest: atualizar_km(d, forcar=True))
            if not sem_cobranca and ss.get(k("montagem_opcao")) not in (None, "Não contratar"):
                st.radio("Lançamento da montagem no Focco", [LANC_PEDIDO, LANC_ITENS], key=k("lanc_montagem"),
                         horizontal=True,
                         help="Ao pedido: acréscimo MONTAGEM aplicável ao pedido. Diluída aos itens: acréscimo "
                              "MONTAGEM aplicável aos itens; entra no vProd e aumenta a base do frete e da montagem.")
        if "Informar valor negociado" in (ss.get(k("frete_opcao")), ss.get(k("montagem_opcao"))):
            st.info("Valor negociado com o fornecedor: confirme o valor com a Lia antes de informar. "
                    "Digite o custo do fornecedor; a calculadora inclui os impostos e o cliente "
                    "recebe o valor com imposto.")
        st.caption("Ao pedido: frete no campo de frete da NF e montagem em despesas acessórias · "
                   "Diluído aos itens: acréscimo em valor aplicável aos itens (soma no vProd)"
                   + (" · DIFAL/FCP: sempre embutido nos itens" if ss.get(k("contribuinte")) == NAO_CONTRIBUINTE else "")
                   + ".")
        if sem_cobranca:
            st.caption("SP Capital: frete e montagem não são cobrados do cliente.")
        if ano == "2026" and ss.get(k("equipe")) and not pode_dividir(ss.get(k("equipe"))):
            st.caption("Esta equipe não divide o pedido em produto e serviço (só Equipe Interna e Prime).")
        elif ano == "2026":
            pct_s = com.get("divisao_servico_pct", 40)
            st.checkbox(f"Dividir em pedido de produtos ({100 - pct_s:g}%) e pedido de serviço ({pct_s:g}%)",
                        key=k("dividir"),
                        help="O orçamento é montado normalmente. Depois o ADM Comercial cria o pedido de "
                             "serviço e ajusta o pedido de produtos com os valores calculados aqui.")

    # ---------------- Validação e cálculo ----------------
    def consulta_atual():
        cons = ss.get(k("consulta")) or {}
        ok = cons.get("ok") and cons.get("cnpj") == consulta.so_digitos(ss.get(k("cnpj"), ""))
        return cons if ok else {}

    def faltando():
        f = []
        if consulta_atual().get("endereco"):
            if not ss.get(k("end_confirma")):
                f.append("Confirmação do endereço de entrega e faturamento")
            elif ss.get(k("end_confirma")) == END_NAO:
                if not consulta.cnpj_valido(consulta.so_digitos(ss.get(k("cnpj_entrega"), ""))):
                    f.append("CNPJ do local de entrega")
                if not (ss.get(k("end_entrega")) or "").strip():
                    f.append("Endereço de entrega")
        if not ss.get(k("estado")):
            f.append("Estado de destino")
        else:
            ref_ = destino_consultado()
            if ref_ and ref_[0] and ss.get(k("estado")) != ref_[0]:
                f.append(f"Estado de destino igual ao do endereço de entrega ({ref_[0]})")
        if not ss.get(k("cidade")):
            f.append("Cidade de destino")
        if not ss.get(k("contribuinte")):
            f.append("Contribuinte ou não contribuinte")
        if ss.get(k("contribuinte")) == CONTRIBUINTE and not ss.get(k("finalidade")):
            f.append("Finalidade da compra")
        if not ss.get(k("total_tabela")):
            f.append("Total Itens")
        if ss.get(k("condicao")) is None:
            f.append("Condição de pagamento")
        if not ss.get(k("equipe")):
            f.append("Equipe do vendedor")
        if not ss.get(k("modo_pol")):
            f.append("Desconto da política")
        elif ss.get(k("modo_pol")) == MODO_PCT and ss.get(k("politica")) is None:
            f.append("Desconto da política (%)")
        elif ss.get(k("modo_pol")) == MODO_ALVO and not ss.get(k("alvo")):
            f.append("Valor total desejado")
        elif ss.get(k("modo_pol")) == MODO_COM and ss.get(k("faixa")) is None:
            f.append("Comissão desejada")
        cm_ = com.get("comissao") or {}
        if precisa_rt(ss.get(k("equipe"))) and not ss.get(k("divisao_venda")):
            f.append("RT do arquiteto")
        lim = limite_efetivo(ss.get(k("equipe")),
                             descontos.tabela_comissao(com, ss.get(k("equipe")), ss.get(k("divisao_venda"))))
        rt_txt = (f" · {ss.get(k('divisao_venda'))}" if precisa_rt(ss.get(k("equipe"))) and ss.get(k("divisao_venda"))
                  else f" · {ss.get(k('equipe'))}" if ss.get(k("equipe")) else "")
        exc = excecoes_atuais()
        if ss.get(k("tem_exc")):
            if not exc:
                f.append("Itens com desconto diferente (ou desmarque a opção)")
            if any(x["valor"] is None or x["pct"] is None for x in exc):
                f.append("Valor e desconto de cada item com desconto diferente")
            acima = [x for x in exc if lim is not None and x["pct"] is not None and x["pct"] > lim]
            if acima:
                f.append((f"Desconto de cada item dentro do limite ({lim:g}%{rt_txt}); acima: ".replace(".", ",")
                          + ", ".join(f"{x['item']} ({comum.pct7(x['pct'])})" for x in acima)))
            if sum((x["valor"] or 0) for x in exc) > (ss.get(k("total_tabela")) or 0) + 0.005:
                f.append("Soma dos itens com desconto diferente até o Total Itens")
        if ss.get(k("tem_ipi")):
            itens_ipi = ipi_itens_atuais()
            if not itens_ipi:
                f.append("Itens com IPI diferente (ou desmarque a opção)")
            if any(x["valor"] is None or x["ipi"] is None for x in itens_ipi):
                f.append("Valor e IPI de cada item com IPI diferente")
            if sum((x["valor"] or 0) for x in itens_ipi) > (ss.get(k("total_tabela")) or 0) + 0.005:
                f.append("Soma dos itens com IPI diferente até o Total Itens")
        if (ss.get(k("modo_pol")) == MODO_PCT and lim is not None and ss.get(k("politica")) is not None
                and ss.get(k("politica")) > lim):
            f.append(f"Desconto da política dentro do limite ({lim:g}%{rt_txt})".replace(".", ","))
        if not ss.get(k("frete_opcao")):
            f.append("Frete")
        elif ss.get(k("frete_opcao")) == "Informar valor negociado" and not ss.get(k("frete_negociado")):
            f.append("Valor negociado do frete")
        if ss.get(k("frete_opcao")) == "Informar valor negociado" and not ss.get(k("cot_frete")):
            f.append("Print da cotação do frete")
        if not ss.get(k("montagem_opcao")):
            f.append("Montagem")
        elif ss.get(k("montagem_opcao")) == "Informar valor negociado" and not ss.get(k("montagem_negociada")):
            f.append("Valor negociado da montagem")
        if ss.get(k("montagem_opcao")) == "Informar valor negociado" and not ss.get(k("cot_montagem")):
            f.append("Print da cotação da montagem")
        if ss.get(k("montagem_opcao")) == "Calcular" and not sp_capital and not ss.get(k("km_ida_volta")):
            sem_dest = not destino_km()
            f.append("CEP do local de montagem" if sem_dest and not comum.adm_logado()
                     else "Distância ida e volta (km): a rota não foi calculada")
        return f

    def entradas_atuais():
        contrib = ss.get(k("contribuinte"))
        modo = ss.get(k("modo_pol"))
        return dict(
            total_tabela=ss.get(k("total_tabela")) or 0, condicao=ss.get(k("condicao")),
            equipe=ss.get(k("equipe")), modo_pol=modo,
            politica=ss.get(k("politica")) if modo == MODO_PCT else None,
            divisao_venda=ss.get(k("divisao_venda")) if (ss.get(k("equipe")) in (com.get("comissao") or {}).get("equipes", [])
                                                          and not tabela_propria(ss.get(k("equipe")))) else None,
            faixa=ss.get(k("faixa")) if modo == MODO_COM else None,
            alvo=ss.get(k("alvo")) if modo == MODO_ALVO else None,
            excecoes=excecoes_atuais(),
            ipi_itens=ipi_itens_atuais(),
            estado=ss.get(k("estado")),
            cidade=ss.get(k("cidade")),
            horario="Fora do comercial" if sp_capital else None,   # SP Capital: custo a 4%
            contribuinte=contrib,
            finalidade=ss.get(k("finalidade")) if contrib == CONTRIBUINTE else None,
            frete_opcao=ss.get(k("frete_opcao")), montagem_opcao=ss.get(k("montagem_opcao")),
            frete_negociado=ss.get(k("frete_negociado")) or 0,
            montagem_negociada=ss.get(k("montagem_negociada")) or 0,
            km_ida_volta=(ss.get(k("km_ida_volta")) or 0) if not sp_capital else 0,
            km_manual=bool(ss.get(k("km_ida_volta"))) and not sp_capital and ss.get(k("km_auto")) is None,
            frete_aplicacao=PEDIDO,
            montagem_aplicacao=PEDIDO,
            dividir=dividir_ativo(),
            diluir_frete=ss.get(k("lanc_frete")) == LANC_ITENS and ss.get(k("frete_opcao")) not in (None, "Não contratar"),
            diluir_montagem=(ss.get(k("lanc_montagem")) == LANC_ITENS
                             and ss.get(k("montagem_opcao")) not in (None, "Não contratar")),
        )

    def meta_atual():
        end = consulta_atual().get("endereco", "")
        entrega = ""
        if end:
            if ss.get(k("end_confirma")) == END_SIM:
                entrega = "Mesmo do faturamento (confirmado)"
            else:
                ce = ss.get(k("consulta_entrega")) or {}
                cnpj_e = consulta.so_digitos(ss.get(k("cnpj_entrega"), ""))
                nome_e = ce.get("razao_social", "") if ce.get("ok") and ce.get("cnpj") == cnpj_e else ""
                entrega = (f"CNPJ {consulta.formatar_cnpj(cnpj_e)}" + (f" ({nome_e})" if nome_e else "")
                           + f" · {(ss.get(k('end_entrega')) or '').strip()}") if cnpj_e else \
                    (ss.get(k("end_entrega")) or "").strip()
        return dict(vendedor=ss.get(k("vendedor"), ""), cliente=ss.get(k("cliente"), ""),
                    orcamento=ss.get(k("orcamento"), ""), endereco=end, entrega=entrega)

    def origem_dados(e):
        cons = ss.get(k("consulta"))
        if not cons or not cons.get("ok") or cons.get("cnpj") != consulta.so_digitos(ss.get(k("cnpj"), "")):
            return "Manual", "Manual", "", ""
        local = ("Consulta" if (cons.get("estado") == e["estado"] and cons.get("cidade") == e["cidade"])
                 else "Consulta alterada pelo vendedor")
        if cons.get("contribuinte_ie") is None or (cons.get("contribuinte_ie") and cons.get("cnae_alerta")):
            contrib = "Manual"
        else:
            esperado = CONTRIBUINTE if cons["contribuinte_ie"] else NAO_CONTRIBUINTE
            contrib = "Consulta" if esperado == e["contribuinte"] else "Consulta alterada pelo vendedor"
        return local, contrib, cons["data_hora"], cons["fonte"]

    rotulo = "Calcular" if liberado else "Simular (Adm)"
    if st.button(rotulo, type="primary", key=k("calcular"), disabled=not pode_calcular):
        falta = faltando()
        if falta:
            st.error("Preencha os campos obrigatórios: " + ", ".join(falta) + ".")
            ss.pop(k("sim"), None)
        else:
            e = entradas_atuais()
            cond = conds[e["condicao"]]
            pm, calc_c, cond_pct = descontos.percentual_aplicado(cond, com)
            faixas = descontos.tabela_comissao(com, e["equipe"], e["divisao_venda"])
            lim_ef = limite_efetivo(e["equipe"], faixas)
            pol_in = e["politica"]
            if e["modo_pol"] == MODO_COM:
                pol_in = min(float(faixas[e["faixa"]][0]), float(lim_ef))
            e_calc = e
            if e["dividir"]:
                # pedido dividido: montagem e DIFAL/FCP recalculados como receita de serviço (NFS-e)
                e_calc = dict(e, divisao_params=dict(
                    pct_servico=com.get("divisao_servico_pct", 40), iss=com.get("divisao_iss_pct") or 0,
                    pis_cofins=com.get("divisao_pis_cofins_servico_pct", cfg["impostos"]["pis_cofins"])))
            pol, r, aviso_pol = descontos.resolver(
                e_calc, cfg, motor, e["total_tabela"], cond_pct, lim_ef,
                "valor_final" if e["modo_pol"] == MODO_ALVO else "percentual",
                politica=pol_in, alvo=e["alvo"],
                excecoes=[(x["valor"], x["pct"]) for x in e["excecoes"]],
                ipi_itens=[(x["item"], x["valor"], x["ipi"]) for x in e["ipi_itens"]],
                nomes_excecoes=[x["item"] for x in e["excecoes"]])
            pol_ef = descontos.politica_efetiva(e["total_tabela"], cond_pct, r["valor_produtos"])
            # Teste no Focco: a política da capa incide sobre o que é lançado aos itens;
            # a política lançada em cada item (exceções) não incide. Só compensa no 1º caso.
            pol_comp = 0 if e["excecoes"] else pol
            r.update(total_tabela=calculo.d(e["total_tabela"]), cond_pct=cond_pct, cond_prazo=pm,
                     cond_rotulo=f"{cond['codigo']} - {cond['descricao']}", politica_pct=pol,
                     limite=lim_ef, aviso_politica=aviso_pol,
                     politica_efetiva=pol_ef, erp=descontos.lancamentos_erp(r, pol_comp, com))
            if e["dividir"]:
                dv = descontos.dividir(r, com, r["ipi_pct"], pol_comp)
                prop = dv["total_produtos"] / r["total_nf"] if r["total_nf"] else 0
                if r.get("dividido"):
                    dv.update(guia_difal=r["difal"], guia_fcp=r["fcp"])     # já sobre a NF-e de produtos
                else:
                    dv.update(guia_difal=r["difal"] * prop, guia_fcp=r["fcp"] * prop)
                r["divisao"] = dv
            if faixas:
                # Comissão: % da faixa de cada item sobre o valor líquido dos produtos
                # (com condição e política; sem IPI, frete, montagem, DIFAL e FCP).
                adic = (com.get("comissao") or {}).get("adicional_divisao", 0) if e["dividir"] else 0
                cval, cpct, fora = descontos.comissao_estimada(
                    faixas, e["total_tabela"], cond_pct, pol,
                    [(x["valor"], x["pct"]) for x in e["excecoes"]], adic)
                r["comissao"] = dict(valor=cval, pct=cpct, fora=fora, adicional=adic, base=r["valor_produtos"])
            if precisa_rt(e["equipe"]) and e.get("divisao_venda"):
                # RT do arquiteto: mesma base da comissão
                rt_pct = Decimal(str(((com.get("comissao") or {}).get("rt_pct") or {}).get(e["divisao_venda"], 0)))
                r["rt"] = dict(pct=rt_pct, valor=r["valor_produtos"] * rt_pct / 100, base=r["valor_produtos"])
            cons = ss.get(k("consulta")) or {}
            mesmo = cons.get("ok") and cons.get("cnpj") == consulta.so_digitos(ss.get(k("cnpj"), ""))
            meta = dict(meta_atual(), data=ss.get(k("data")),
                        cnpj=consulta.formatar_cnpj(ss.get(k("cnpj"), "")),
                        razao_social=cons.get("razao_social", "") if mesmo else "",
                        simples=cons.get("simples", "") if mesmo else "",
                        suframa=(("Sim" if cons.get("suframa") else "Não" if cons.get("suframa") is False else "")
                                 if mesmo else ""))
            ss[k("sim")] = dict(entrada=e, meta=meta, r=r, origem=origem_dados(e), enviado=None,
                                liberado=liberado)

    if k("sim") not in ss:
        return

    # ---------------- Resultado ----------------
    sim = ss[k("sim")]
    e, meta, r = sim["entrada"], sim["meta"], sim["r"]
    desatualizado = e != entradas_atuais() or any(meta[c] != v for c, v in meta_atual().items())
    sem_ie = e["contribuinte"] == NAO_CONTRIBUINTE

    so_icms_ipi = r["difal_fcp_embutido"] and not (r["difal"] or r["fcp"])
    rot_emb = ("ICMS sobre o IPI embutido (não contribuinte: o IPI entra na base do ICMS; não há DIFAL)"
               if so_icms_ipi else "DIFAL/FCP embutido" if sem_ie else "ICMS sobre IPI embutido (consumidor final)")
    linhas_nf = [("Valor dos itens na NF (vProd)", r["valor_itens_nf"])]
    if r["difal_fcp_embutido"]:
        linhas_nf += [("  · produtos", r["valor_produtos"]),
                      (f"  · {rot_emb}", r["difal_fcp_embutido"])]
    dil_f = r.get("diluido_frete") and r["frete_nf"]
    dil_m = r.get("diluido_montagem") and r["despesas_acessorias_nf"]
    if (dil_f or dil_m) and not r["difal_fcp_embutido"]:
        linhas_nf.append(("  · produtos", r["valor_produtos"]))
    if dil_f:
        linhas_nf.append(("  · frete diluído aos itens", r["frete_nf"]))
    if dil_m:
        linhas_nf.append(("  · montagem diluída aos itens", r["despesas_acessorias_nf"]))
    if r["frete_nf"] and not dil_f:
        linhas_nf.append(("Frete (vFrete)", r["frete_nf"]))
    if r["despesas_acessorias_nf"] and not dil_m:
        linhas_nf.append(("Despesas acessórias · montagem (vOutro)", r["despesas_acessorias_nf"]))
    linhas_nf.append((("Valor do IPI" if not e.get("ipi_itens") else
                       f"Valor do IPI (média {float(r['ipi_pct']):.2f}%)".replace(".", ",")), r["ipi"]))
    if ano == "2027":
        linhas_nf += [("CBS (por fora)", r["cbs"]), ("IBS (por fora)", r["ibs"])]
    linhas_nf.append(("Valor total da NF", r["total_nf"]))

    pc = lambda v: f"{float(v):.7f}".rstrip("0").rstrip(".").replace(".", ",") + "%"
    cond_txt = ("desconto de " if r["cond_pct"] < 0 else "acréscimo de " if r["cond_pct"] > 0 else "") \
        + (pc(abs(r["cond_pct"])) if r["cond_pct"] else "sem desconto")
    valor_cond = r["total_tabela"] * r["cond_pct"] / 100
    valor_pol = r["total_tabela"] + valor_cond - r["valor_produtos"]
    excs = e.get("excecoes") or []
    rot_pol = (f"Política {pc(r['politica_pct'])}" if not excs else
               f"Política: padrão {pc(r['politica_pct'])} e {len(excs)} item(ns) com desconto diferente "
               f"(média {pc(r['politica_efetiva'])})")
    linhas_desc = [("Total Itens (tabela)", r["total_tabela"]),
                   (f"Condição {r['cond_rotulo']} ({cond_txt})", valor_cond),
                   (rot_pol, -valor_pol),
                   ("Valor dos produtos", r["valor_produtos"])]
    erp = r["erp"]
    linhas_erp = [(f"Condição de pagamento: {r['cond_rotulo']}", None),
                  (("Desconto Política: " + comum.pct7(r['politica_pct']) + " (aplicável aos itens)")
                   if not excs else
                   ("Política (700/1/3) em cada item: " + comum.pct7(r['politica_pct'])
                    + " · Desconto Política da capa: 0%"), None),
                  *[(f"   exceção: {x['item']} — Política (700/1/3) " + comum.pct7(x['pct']), None)
                    for x in excs],
                  *([("Valor de frete (Entrega › Transporte)", Decimal(0)),
                     ("Acréscimo FRETE - DILUÍDO AOS ITENS (valor, aplicável aos itens)", erp["frete"])]
                    if erp["frete_diluido"] else [("Valor de frete (Entrega › Transporte)", erp["frete"])]),
                  ("Acréscimo MONTAGEM (valor, aplicável aos itens)" if erp["montagem_diluida"]
                   else "Acréscimo MONTAGEM (valor, aplicável ao pedido)", erp["montagem"])]
    if erp["difal"] or erp["fcp"]:
        if erp["embutido_sem_guia"]:
            linhas_erp.append(("Acréscimo DIFAL (999/1/3) com o valor do ICMS sobre o IPI (valor, aplicável aos "
                               "itens) · não é DIFAL: não há guia", erp["difal"]))
        else:
            linhas_erp.append(("Acréscimo DIFAL (valor, aplicável aos itens)", erp["difal"]))
            if erp["fcp"]:
                linhas_erp.append(("Acréscimo FUNDO DE COMBATE À POBREZA (valor, aplicável aos itens)", erp["fcp"]))
    linhas_erp.append(("Valor Total esperado no ERP", r["total_nf"]))

    with st.container(border=True):
        st.subheader("Condição e desconto")
        if r.get("aviso_politica"):
            st.warning(r["aviso_politica"])
        for titulo, valor in linhas_desc:
            st.write(md(f"{titulo}: {formatar(valor)}"))
        cmr = r.get("comissao")
        if cmr:
            if cmr.get("sem_comissao"):
                st.write(md("Comissão: **sem comissão** (pedido dividido em produto x serviço)"))
            else:
                st.write(md(f"Faixa de comissão ({e['divisao_venda'] or e['equipe']}): **"
                        + f"{float(cmr['pct']):g}%".replace(".", ",") + "**"
                        + (f" (inclui {float(cmr['adicional']):g}% pela divisão)".replace(".", ",") if cmr["adicional"] else "")
                        + (" · média das faixas dos itens" if e.get("excecoes") else "")))
            if cmr["fora"]:
                st.warning("Desconto acima da tabela de comissão: "
                           + ("sem comissão." if not cmr["pct"] else "sem comissão nos itens acima da tabela."))
        rt_tela = r.get("rt") if r.get("rt") and r["rt"]["pct"] else None
        if cmr or rt_tela:
            base_txt = formatar((cmr or rt_tela)["base"])
            prev = []
            if cmr:
                prev.append(f"Comissão estimada: **{formatar(cmr['valor'])}**")
            if rt_tela:
                prev.append(f"RT do arquiteto ({float(r['rt']['pct']):g}%".replace(".", ",")
                            + f"): **{formatar(r['rt']['valor'])}**")
            st.write(md(" · ".join(prev)))
            st.caption(f"Prévia sobre o valor líquido dos produtos ({base_txt}): com condição e política, "
                       "sem IPI, frete, montagem, DIFAL e FCP.")
        st.caption(f"Prazo médio da condição: {float(r['cond_prazo']):.1f} dias · "
                   f"limite da política: {float(r['limite']):g}%".replace(".", ",")
                   + (f" ({e['equipe']}" + (f", {e['divisao_venda']})" if e.get("divisao_venda") else ")")))

    with st.container(border=True):
        st.subheader("Resumo da Nota Fiscal")
        if not sim["liberado"]:
            st.caption("🔒 Simulação do Adm: cálculo ainda não liberado para o Comercial.")
        if desatualizado:
            st.warning("Os dados do formulário mudaram depois deste cálculo. Clique em **Calcular** de novo.")
        if r["aviso"]:
            st.warning(r["aviso"])
        for titulo, valor in linhas_nf:
            st.write(md(f"{titulo}: **{formatar(valor)}**" if titulo == "Valor total da NF"
                        else f"{titulo}: {formatar(valor)}"))
        if r["sp_capital_absorvido"]:
            st.info(md(f"SP Capital: frete e montagem não são cobrados do cliente. "
                       f"Custo absorvido pela empresa: {formatar(-r['resultado_estimado'])}."))
        elif r["resultado_estimado"] < -1:
            st.error(md(f"Atenção: frete e montagem geram resultado negativo de "
                        f"{formatar(r['resultado_estimado'])}."))

    with st.container(border=True):
        st.subheader("Lançar no orçamento (ERP)")
        for titulo, valor in linhas_erp:
            st.write(md(titulo if valor is None else
                        (f"**{titulo}: {formatar(valor)}**" if titulo.startswith("Valor Total")
                         else f"{titulo}: {formatar(valor)}")))
        st.caption("O ERP arredonda item a item: o Valor Total pode diferir alguns centavos.")

    dv = r.get("divisao")
    linhas_div = []
    if dv:
        linhas_div = [(f"1. Pedido de serviço ({float(dv['pct_servico']):g}% do Valor Total) — sem ICMS, IPI, "
                       "acréscimos ou descontos", dv["servico"]),
                      ("2. Pedido de produtos: retirar o acréscimo MONTAGEM", dv["retirar_montagem"])]
        if dv["retirar_difal"]:
            linhas_div.append(("   retirar o acréscimo DIFAL", dv["retirar_difal"]))
        if dv["retirar_fcp"]:
            linhas_div.append(("   retirar o acréscimo FUNDO DE COMBATE À POBREZA", dv["retirar_fcp"]))
        linhas_div += [("   manter frete, condição de pagamento e política", None),
                       ("   incluir desconto em valor, aplicável aos itens", dv["desconto_itens"]),
                       ("   IPI do pedido de produtos", dv["ipi_produtos"]),
                       (f"   Valor Total do pedido de produtos ({100 - float(dv['pct_servico']):g}%)", dv["total_produtos"])]
        imp = descontos.impostos_divisao(r, dv, cfg, e, com)
        sm, cp, cs = imp["sem"], imp["com_produtos"], imp["com_servico"]
        iss_txt = (f"ISS ({float(imp['iss_pct']):g}%)".replace(".", ",") if imp["iss_pct"] is not None
                   else "ISS (alíquota a cadastrar — não incluído)")
        linhas_efeito = [
            ("Sem divisão (tudo na NF-e)", None),
            ("   IPI", sm["ipi"]), ("   ICMS próprio", sm["icms"]),
            *([("   Guias DIFAL + FCP", sm["guias"])] if sm["guias"] else []),
            ("   PIS/COFINS", sm["pis"]),
            ("   Total de impostos sem divisão", imp["total_sem"]),
            ("Com divisão: NF-e de produtos", None),
            ("   IPI", cp["ipi"]), ("   ICMS próprio", cp["icms"]),
            *([("   Guias DIFAL + FCP", cp["guias"])] if cp["guias"] else []),
            ("   PIS/COFINS", cp["pis"]),
            ("Com divisão: NFS-e de serviço", None),
            (f"   {iss_txt}", cs["iss"]), ("   PIS/COFINS", cs["pis"]),
            ("   Total de impostos com divisão (NF-e + NFS-e)", imp["total_com"]),
            ("Economia de impostos com a divisão" if imp["economia"] >= 0 else "Custo a mais com a divisão",
             abs(imp["economia"])),
            ("Preço ao cliente", None),
            ("   Valor Total se não fosse dividido", imp["valor_sem"]),
            ("   Valor Total com a divisão (montagem e DIFAL/FCP como serviço)", imp["valor_com"]),
            ("Redução para o cliente", imp["reducao_cliente"]),
            ("Ganho que fica com a empresa (economia − redução)", imp["ganho_empresa"]),
        ]
    if dv and not comum.adm_logado():
        with st.container(border=True):
            st.subheader("Depois da divisão (feita pelo ADM Comercial)")
            st.caption("O orçamento acima é o pedido 100%: monte assim no Focco. "
                       "Depois o ADM Comercial divide em produto e serviço.")
            st.write(md(f"Total NF-e (produtos): **{formatar(dv['total_produtos'])}**"))
            st.write(md(f"Total NFS-e (serviço): **{formatar(dv['servico'])}**"))
    elif dv:
        with st.container(border=True):
            st.subheader("Divisão em pedido de produtos e de serviço (ADM Comercial)")
            st.caption("🔐 Visível só com a Área restrita aberta. O vendedor vê o pedido 100%, sem a divisão.")
            if dv["negativo"]:
                st.warning("Os produtos e o frete, sem os acréscimos, ficam abaixo da parte de produtos: "
                           "o pedido de produtos precisaria de acréscimo, não de desconto. Confira com o ADM.")
            for titulo, valor in linhas_div:
                st.write(md(titulo.strip() if valor is None else f"{titulo.strip()}: {formatar(valor)}"))
            st.caption("Montagem, DIFAL e FCP ficam cobertos pelo pedido de serviço. "
                       + ("O desconto já considera que a política do ERP incide sobre o que é lançado aos itens."
                          if com.get("politica_desconta_acrescimos_aos_itens") else ""))
            st.markdown("**Efeito da divisão**")
            for titulo, valor in linhas_efeito:
                st.write(md(f"**{titulo}**" if valor is None else
                            (f"**{titulo}: {formatar(valor)}**" if not titulo.startswith(" ") else
                             f"{titulo}: {formatar(valor)}")))
            st.caption("Com a divisão, a montagem e o DIFAL/FCP são recalculados como serviço "
                       f"(ISS {com.get('divisao_iss_pct') or 0:g}% + PIS/COFINS) e o DIFAL/FCP cobre só as guias da "
                       "NF-e de produtos: essa parte reduz o preço ao cliente. A economia de IPI e ICMS fica com a "
                       "empresa. IRPJ/CSLL (lucro real) incidem sobre o lucro e não estão no quadro. "
                       "PIS/COFINS sem IPI e sem ICMS na base."
                       + (f" Código de serviço da NFS-e: {com.get('divisao_codigo_servico')}." if com.get('divisao_codigo_servico') else ""))

    if desatualizado:
        return

    versao = f"NF-e {ano}"
    cab = [("Data:", meta["data"].strftime("%d/%m/%Y") if meta["data"] else ""),
           ("Vendedor:", meta["vendedor"]), ("Cliente:", meta["cliente"]),
           ("CNPJ:", meta["cnpj"]), ("Orçamento:", meta["orcamento"]),
           *([("Endereço:", meta["endereco"]), ("Entrega:", meta["entrega"])] if meta.get("endereco") else []),
           ("Destino:", f"{e['estado']} · {e['cidade']}"),
           ("Perfil fiscal:", e["contribuinte"] + (f" · {e['finalidade']}" if e["finalidade"] else "")),
           ("Condição:", f"{r['cond_rotulo']} ({cond_txt})"),
           ("Política:", comum.pct7(r['politica_pct']) + f" · {e['equipe']}"
                         + (f" · valor desejado {formatar(e['alvo'])}" if e.get("alvo") else "")
                         + (" · pela comissão escolhida" if e.get("modo_pol") == MODO_COM else "")),
           *([("Comissão:", "sem comissão (pedido dividido em produto x serviço)"
                            if r["comissao"].get("sem_comissao") else
                            f"faixa de {float(r['comissao']['pct']):g}%".replace(".", ",")
                            + f" · {e['divisao_venda'] or e['equipe']}"
                            + (f" (inclui {float(r['comissao']['adicional']):g}% pela divisão)".replace(".", ",")
                               if r["comissao"]["adicional"] else "")
                            + f" · estimada {formatar(r['comissao']['valor'])}")] if r.get("comissao") else []),
           *([("RT do arquiteto:", f"{float(r['rt']['pct']):g}%".replace(".", ",")
                                   + f" · {formatar(r['rt']['valor'])} sobre {formatar(r['rt']['base'])}")]
             if r.get("rt") and r["rt"]["pct"] else []),
           *([("Itens com desconto diferente:", " · ".join(
               f"{x['item']}: {formatar(x['valor'])} a " + comum.pct7(x['pct'])
               for x in e["excecoes"]))] if e.get("excecoes") else []),
           *([("Itens com IPI diferente:", " · ".join(
               f"{x['item']}: {formatar(x['valor'])} com IPI " + f"{float(x['ipi']):.2f}%".replace(".", ",")
               for x in e["ipi_itens"]))] if e.get("ipi_itens") else []),
           ("Frete:", e["frete_opcao"]),
           *([("Lançamento no Focco:", " · ".join(
               x for x, s in (("frete diluído aos itens", e.get("diluir_frete")),
                              ("montagem diluída aos itens", e.get("diluir_montagem"))) if s))]
             if (e.get("diluir_frete") or e.get("diluir_montagem")) else []),
           ("Montagem:", e["montagem_opcao"])]
    if e["km_ida_volta"]:
        cab.append(("Distância:", f"{e['km_ida_volta']:.0f} km"
                    + (" (informada na simulação: rota não calculada)" if e.get("km_manual") else "")))

    def quadros_focco():
        """Quadros da 2ª página do PDF, no formato das telas do Focco."""
        lanc = []
        cond_val = r["total_tabela"] * r["cond_pct"] / 100
        if not excs:
            lanc.append(("Desconto", "Desconto Politica (800/2/3)", r["politica_pct"], "Percentual",
                         "Aplicável aos Itens"))
        if erp["difal"]:
            lanc.append(("Acréscimo", "DIFAL (999/1/3) – ICMS sobre IPI" if erp["embutido_sem_guia"]
                         else "DIFAL (999/1/3)", erp["difal"], "Valor", "Aplicável aos Itens"))
        if erp["fcp"]:
            lanc.append(("Acréscimo", "FUNDO DE COMBATE A POBREZA (999/1/3)", erp["fcp"], "Valor",
                         "Aplicável aos Itens"))
        if erp["frete_diluido"] and erp["frete"]:
            lanc.append(("Acréscimo", "FRETE - DILUIDO AOS ITENS (999/1/3)", erp["frete"], "Valor",
                         "Aplicável aos Itens"))
        if erp["montagem"]:
            lanc.append(("Acréscimo", "MONTAGEM (999/1/3)", erp["montagem"], "Valor",
                         "Aplicável aos Itens" if erp["montagem_diluida"] else "Aplicável ao Pedido"))
        notas_l = [f"Condição de pagamento {r['cond_rotulo']} ({cond_txt}): informe no campo próprio "
                   "da condição de pagamento, não neste quadro."]
        if not lanc:
            notas_l.append("Nenhum desconto ou acréscimo a lançar.")
        notas_l.append(("Frete diluído aos itens: Valor de frete da Entrega fica em 0. "
                        if erp["frete_diluido"] else "Não lançar \"Frete - diluído aos itens\". ")
                       + "O desconto SERVIÇO, quando houver divisão, "
                       "é lançado pelo ADM Comercial.")
        pol_itens = []
        if excs:
            pol_itens = [(x["item"], x["pct"]) for x in excs] + [("Demais itens", r["politica_pct"])]
            notas_l.append("Política lançada em cada item (700/1/3). Desconto Politica da capa: 0%.")
        descontos_t = (-cond_val if cond_val < 0 else 0) + valor_pol
        frete_campo = Decimal(0) if erp["frete_diluido"] else erp["frete"]
        acresc_t = ((cond_val if cond_val > 0 else 0) + erp["montagem"] + erp["difal"] + erp["fcp"]
                    + (erp["frete"] if erp["frete_diluido"] else 0))
        totais = [("Total Itens", r["total_tabela"]), ("Total Descontos", descontos_t),
                  ("Total Acréscimos", acresc_t), ("Total Frete", frete_campo), ("Total IPI", r["ipi"])]
        if ano == "2027":
            totais += [("Total CBS", r["cbs"]), ("Total IBS", r["ibs"])]
        totais.append(("Valor Total", r["total_nf"]))
        return dict(lancamentos=lanc, notas_lancamentos=notas_l, politica_itens=pol_itens, totais=totais,
                    entrega=[("Valor de frete", frete_campo), ("Valor de seguro", 0)],
                    notas_totais=["O Focco arredonda item a item: o Valor Total pode diferir alguns centavos. "
                                  "Total ICMS e Total DIFAL do Focco não entram na conferência."])

    def cotacoes():
        """Prints das cotações de frete/montagem negociados: [(título, bytes)]."""
        out = []
        for opcao, chave, titulo, valor in (
                ("frete_opcao", "cot_frete", "Cotação do frete", e.get("frete_negociado")),
                ("montagem_opcao", "cot_montagem", "Cotação da montagem", e.get("montagem_negociada"))):
            arq = ss.get(k(chave))
            if e.get(opcao) == "Informar valor negociado" and arq is not None:
                out.append((f"{titulo} · custo informado {formatar(calculo.d(valor))} · {arq.name}", arq.getvalue()))
        return out

    def pdf(admin):
        blocos = [("Condição e desconto", linhas_desc),
                  ("Resumo da Nota Fiscal (NFe)", linhas_nf)]
        notas = []
        finais = []
        if dv and not admin:
            blocos.append(("Depois da divisão (feita pelo ADM Comercial)",
                           [("Total NF-e (produtos)", dv["total_produtos"]),
                            ("Total NFS-e (serviço)", dv["servico"])]))
        if admin and dv:
            finais.append(("Divisão em pedido de produtos e de serviço",
                           [(t.strip(), v) for t, v in linhas_div if v is not None]))
            finais.append(("Efeito da divisão", linhas_efeito))
        if admin:
            if sem_ie:
                if dv:
                    finais.append(("Guias (sobre o pedido de produtos)",
                                   [("Guia DIFAL", dv["guia_difal"]), ("Guia FCP", dv["guia_fcp"])]))
                else:
                    finais.append(("Guias", [("Guia DIFAL", r["difal"]), ("Guia FCP", r["fcp"])]))
            finais.append(("Custos e conferência", [
                ("A pagar à transportadora", r["frete_custo"]),
                ("A pagar à montadora", r["montagem_custo"]),
                ("  · parte percentual", r["montagem_pct"]),
                ("  · deslocamento", r["montagem_km"]),
                ("Resultado frete/montagem (antes do IR)", r["resultado_estimado"]),
            ]))
            if r["difal_fcp_embutido"]:
                linhas = [("Embutido nos itens", r["difal_fcp_embutido"])]
                if ano == "2026":
                    linhas += [("ICMS sobre IPI e embutido", r["icms_extra"]),
                               ("PIS/COFINS sobre o embutido", r["pis_cofins_extra"])]
                linhas.append(("Sobra do embutido (deve ser zero)", r["sobra_difal"]))
                finais.append(("Valor embutido", linhas))
            loc, contrib, dh, fonte = sim["origem"]
            notas = [f"Origem UF/cidade: {loc} · Origem contribuinte: {contrib}"
                     + (f" · Consulta {dh} ({fonte})" if dh else ""),
                     f"Cálculo resolvido em {r['iteracoes']} rodada(s)."]
        return comum.gerar_pdf(versao + (" · Adm Comercial" if admin else ""), cab, blocos, notas,
                               senha=comum.senha_adm() if admin else None, focco=quadros_focco(),
                               blocos_finais=finais, imagens=cotacoes())

    base = comum.nome_base(meta)
    st.download_button("📄 Baixar PDF do Resultado", data=pdf(False), file_name=f"{base}.pdf",
                       mime="application/pdf", key=k("pdf"))

    if not sim["liberado"]:
        return

    def montar_envio(quando):
        loc, contrib, dh, fonte = sim["origem"]
        n = comum.n
        linha = [
            quando, versao, meta["data"].strftime("%d/%m/%Y") if meta["data"] else "",
            meta["vendedor"], meta["cliente"], meta["cnpj"], meta["razao_social"],
            meta["orcamento"], "", loc, contrib, dh, fonte, meta["simples"], meta["suframa"],
            e["estado"], e["cidade"], e["contribuinte"], e["finalidade"] or "-",
            e["frete_aplicacao"] if e["frete_opcao"] != "Não contratar" else "-",
            n(r["valor_produtos"]), n(r["frete_custo"]), n(r["montagem_custo"]),
            n(r["frete_final"]), n(r["montagem_final"]), n(r["difal_fcp_embutido"]),
            n(r["despesas_acessorias_nf"]), n(r["difal"]), n(r["fcp"]), n(r["ipi"]),
            n(r.get("cbs", 0)), n(r.get("ibs", 0)), n(r["valor_itens_nf"]), n(r["total_nf"]),
            n(r["resultado_estimado"]),
            n(r["total_tabela"]), r["cond_rotulo"], n(r["cond_pct"]), e["equipe"],
            {MODO_ALVO: "Valor final", MODO_COM: "Comissão"}.get(e["modo_pol"], "Percentual"),
            round(float(r["politica_pct"]), 7), n(e["alvo"]) if e.get("alvo") else "",
            "Sim" if dv else "Não", n(dv["servico"]) if dv else "", n(dv["desconto_itens"]) if dv else "",
            n(dv["total_produtos"]) if dv else "",
            "; ".join(f"{x['item']}: {x['valor']:.2f} a {x['pct']:.7f}%" for x in e.get("excecoes") or []),
            e.get("divisao_venda") or "", n(r["comissao"]["pct"]) if r.get("comissao") else "",
            n(r["rt"]["pct"]) if r.get("rt") else "",
            n(r["valor_produtos"]),
            n(r["rt"]["valor"]) if r.get("rt") else "",
            n(r["comissao"]["valor"]) if r.get("comissao") else "",
        ]
        pdf_adm = pdf(True)
        assunto = f"Simulação {versao} · {meta['orcamento']} · {meta['cliente']} · {meta['vendedor']}"
        corpo = (f"<p>Simulação enviada pela Calculadora Comercial ({versao}) em {quando}.</p>"
                 + (f"<p>Endereço: {meta['endereco']}<br>Entrega: {meta['entrega']}</p>"
                    if meta.get("endereco") else "")
                 + "<table cellpadding='4'>"
                 + "".join(f"<tr><td>{t.strip()}</td><td><b>{formatar(v)}</b></td></tr>" for t, v in linhas_nf)
                 + f"<tr><td>A pagar à transportadora</td><td>{formatar(r['frete_custo'])}</td></tr>"
                 f"<tr><td>A pagar à montadora</td><td>{formatar(r['montagem_custo'])}</td></tr>"
                 "</table>"
                 + ("<p><b>Divisão em pedido de produtos e de serviço solicitada.</b></p><table cellpadding='4'>"
                    + "".join(f"<tr><td>{t.strip()}</td><td><b>{formatar(v)}</b></td></tr>"
                              for t, v in linhas_div if v is not None) + "</table>" if dv else "")
                 + "<p>O PDF do Adm Comercial é protegido por senha.</p>")
        anexos = [(f"ADM_{base}.pdf", pdf_adm), (f"{base}.pdf", pdf(False))]
        for chave in ("cot_frete", "cot_montagem"):
            arq = ss.get(k(chave))
            if arq is not None and e.get("frete_opcao" if chave == "cot_frete" else "montagem_opcao") == "Informar valor negociado":
                anexos.append((f"{chave.replace('cot_', 'Cotacao_')}_{arq.name}", arq.getvalue()))
        return linha, assunto, corpo, anexos, pdf_adm

    comum.bloco_envio(sim, meta, "nfe", montar_envio, base)
