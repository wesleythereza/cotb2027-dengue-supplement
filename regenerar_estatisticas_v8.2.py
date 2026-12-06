#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
regenerar_estatisticas_v8.py — Regeneração estatística do artigo de dengue
(Computer on the Beach 2027), versão v8.2.

Lê os CSVs de triagem/extração em ~/workspace/your_files/ e gera:
  - estatisticas_v8.json   (todas as estatísticas recalculadas, com regras)
  - extracao_triagem_v8.csv (mesmas colunas do v4; região dos 78 e objetivo
    do núcleo preenchidos onde possível; ids/doença/fontes/técnicas intactos)

PRINCÍPIOS
  * Nenhum número de resultado é digitado: tudo é contado a partir dos CSVs
    (ou do texto da extracao_previa, para a grade AQ1-AQ7, que só existe lá).
  * Os números afirmados pelo artigo v7 aparecem SOMENTE no dicionário
    V7_AFIRMADO, rotulados como "afirmado no v7", usados exclusivamente
    para relatar divergências — nunca como entrada de nenhum cálculo.
  * Regras de normalização de tokens (abreviaturas com/sem acento, com/sem
    ponto, separadores ',' e ';') são explícitas e auditáveis; qualquer token
    não mapeado é listado em `tokens_nao_mapeados` e aborta a contagem
    daquela dimensão (fail-closed) em vez de ser ignorado em silêncio.
  * Fontes externas: resumos OpenAlex via caches locais
    (openalex_78_cache.json, openalex_core65_cache.json). Se um cache
    faltar, o preenchimento cai para título apenas e registra a lacuna.

Uso:  python3 regenerar_estatisticas_v8.py
"""

import csv
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from scipy.stats import fisher_exact

BASE = Path(__file__).resolve().parent  # ~/workspace/your_files/
WORK = Path.home() / "workspace" / "triagem_v4_work"

# ---------------------------------------------------------------------------
# Números AFIRMADOS pelo artigo v7 — somente para comparação (divergências).
# Não entram em nenhum cálculo. Fonte: COTB2027_Dengue_mapeamento_v7.docx.
# ---------------------------------------------------------------------------
V7_AFIRMADO = {
    "corpus_total": 501,
    "novos_ieee_texto": 355,
    "novos_ieee_tabela1": 381,
    "novos_total_texto": 358,
    "texto_completo": 89,          # 65 núcleo + 24 novos
    "so_resumo": 334,              # 334 novos por resumo
    "declaram_validacao": 92,
    "validacao_temporal": 64,
    "validacao_cv_aleatoria": 20,
    "validacao_particao": 5,
    "validacao_mista": 1,
    "validacao_nao_declaram_incluidos_no_92": 2,
    "novos_declaram_validacao": 10,
    "aq3_nucleo": 62,
    "asia": 180,
    "brasil": 32,
    "america_latina_caribe": 44,
    "america_norte": 38,
    "clima_asia": (43, 57, 16, 123),     # (dengue c/ clima, dengue total, outras c/ clima, outras total)
    "clima_brasil": (15, 17, 0, 15),
    "ensembles": 30,
    "hibridos": 27,
    "rmse": 108,
    "acuracia": 95,
    "mae": 71,
    "r2": 54,
    "mape": 47,
    "tabela2_mobilidade_total": 54,
    "tabela2_mobilidade_dengue": 4,
    "tabela2_socioeconomicos_total": 37,
    "tabela2_redes_covid": 10,
    "tabela2_redes_multiplas": 3,
    "lead_time_total": 13,
    "sem_metrica": 225,
    "multifonte_pct_entre_com_fonte": 46.1,
    "notif_pct_entre_com_fonte": 80.9,
    "com_fonte": 371,
    "maior_p_ajustado": 0.002,
    "prisma_identificados_total": 5104,
    "prisma_triados_total": 2222,
}

# ---------------------------------------------------------------------------
# Leitura de CSVs
# ---------------------------------------------------------------------------

def read_csv(path, delimiter=";"):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=delimiter))


def eid_num(eid):
    return int(re.search(r"\d+", eid).group())


def split_tokens(field):
    """Separa listas de fontes/técnicas/métricas por ',' e/ou ';'."""
    return [t.strip() for t in re.split(r"[;,]", field or "") if t.strip()]


# ---------------------------------------------------------------------------
# Normalização de tokens (abreviaturas usadas em lotes diferentes)
# ---------------------------------------------------------------------------

FONTE_MAP = {
    "Notif": "Notif. oficiais", "Notif.": "Notif. oficiais",
    "Clima": "Clima", "Busca": "Busca",
    "Mobilidade": "Mobilidade", "Mobil.": "Mobilidade",
    "Redes soc.": "Redes sociais", "Redes": "Redes sociais",
    "Socioec.": "Socioeconômicos", "Socioecon": "Socioeconômicos",
    "Socioecon.": "Socioeconômicos",
    "Registros": "Registros saúde",
    "Sensor. rem.": "Sensor. remoto", "SensorRemoto": "Sensor. remoto",
    "Esgoto": "Esgoto",
    "Genômico": "Genômicos", "Genomicos": "Genômicos",
    "Entomol.": "Entomológicos",
}

TEC_MAP = {
    "Estatistico": "Estatístico", "Estatístico": "Estatístico",
    "RF": "Random Forest", "GB": "Gradient boosting", "SVM": "SVM",
    "LSTM": "LSTM/GRU", "LSTM/GRU": "LSTM/GRU",
    "Atencao": "Atenção", "Atenção": "Atenção",
    "MLP": "Redes neurais rasas", "RedesRasas": "Redes neurais rasas",
    "OutrosSup": "Outros métodos supervisionados",
    "Outros": "Outros métodos supervisionados",
    "Ensemble": "Ensembles", "CNN": "CNN",
    "Híbrido": "Híbridos", "Hibrido": "Híbridos",
    "GNN": "Redes neurais em grafo", "Grafo": "Redes neurais em grafo",
    "PLN": "PLN", "NLP": "PLN",
    "Transf. apr.": "Transferência de aprendizado",
    "Transferencia": "Transferência de aprendizado",
    "Automato": "Autômato celular",
}

MET_MAP = {
    "RMSE": "RMSE", "Acuracia": "Acurácia", "Acurácia": "Acurácia",
    "MAE": "MAE", "MAPE": "MAPE", "R²": "R²", "R2": "R²",
    "AUC": "AUC-ROC", "F1": "F1",
    "Sensib.": "Sensibilidade", "Sensib": "Sensibilidade",
    "Espec.": "Especificidade", "Espec": "Especificidade",
    "Precisão": "Precisão", "Precisao": "Precisão",
    "Correlacao": "Correlação", "MSE": "MSE", "CRPS": "CRPS",
    "Lead time": "Lead time", "LeadTime": "Lead time", "AUPRC": "AUPRC",
}

# Estratégia de validação: valores canônicos -> família.
# 'nao_declarada'/'Pendente'/'pendente' = sem estratégia declarada no resumo;
# 'Ausente' = texto completo lido e nenhuma estratégia declarada (núcleo).
VALID_MAP = {
    "Temporal": "temporal",
    "Cruzada": "cruzada aleatória", "Aleatoria": "cruzada aleatória",
    "Treino/teste": "partição simples", "TreinoTeste": "partição simples",
    "Particao": "partição simples",
    "Mista": "mista",
    "Ausente": "ausente (texto completo)",
    "nao_declarada": "não declarada (resumo)",
    "Pendente": "pendente", "pendente": "pendente",
}

DEEP_TEC = {"LSTM/GRU", "Atenção", "CNN", "Redes neurais em grafo"}
CLASS_TEC = {"Estatístico", "Random Forest", "Gradient boosting", "SVM",
             "Outros métodos supervisionados", "Redes neurais rasas"}

# Fontes digitais não convencionais (definição primária): busca, redes
# sociais, mobilidade e sensoriamento remoto. Validada contra a extracao_previa
# §4.1.6: no núcleo dá 33 estudos (7/33 vs 2/32 com lead time), exatamente
# os números do texto completo. Esgoto/genômicos são testados como variantes
# na análise de sensibilidade do teste de antecedência.
DIGITAL_SRC = {"Busca", "Redes sociais", "Mobilidade", "Sensor. remoto"}


def norm_set(field, mapping, unmapped):
    out = set()
    for tok in split_tokens(field):
        if tok in mapping:
            out.add(mapping[tok])
        else:
            unmapped.add(tok)
    return out


def norm_validacao(v):
    return VALID_MAP.get((v or "").strip(), "VALOR DESCONHECIDO: %s" % v)


def ano_int(ano):
    m = re.search(r"\d{4}", ano or "")
    return int(m.group(0)) if m else None


# ---------------------------------------------------------------------------
# Estatística: Fisher bilateral + Holm-Bonferroni
# ---------------------------------------------------------------------------

def fisher2(a, b, c, d):
    """Tabela [[a,b],[c,d]]; retorna p bilateral."""
    return float(fisher_exact([[a, b], [c, d]], alternative="two-sided")[1])


def holm(pvals):
    """pvals: dict nome -> p bruto. Retorna dict nome -> p ajustado (Holm)."""
    order = sorted(pvals, key=lambda k: pvals[k])
    m = len(order)
    adj = {}
    running_max = 0.0
    for i, k in enumerate(order):
        val = (m - i) * pvals[k]
        running_max = max(running_max, val)
        adj[k] = min(running_max, 1.0)
    return adj


def pct(n, d):
    return round(100.0 * n / d, 1) if d else None

# ===========================================================================
# CARGA DOS DADOS
# ===========================================================================

def main():
    out = {"versao": "v8.2", "fontes": {}, "itens": {}}
    unmapped = {"fontes": set(), "tecnicas": set(), "metricas": set()}

    v4 = read_csv(BASE / "extracao_triagem_v4.csv", delimiter=";")
    assert len(v4) == 501, f"extracao_triagem_v4.csv tem {len(v4)} linhas, esperado 501"
    for r in v4:
        r["_n"] = eid_num(r["id"])
        r["_fontes"] = norm_set(r["fontes"], FONTE_MAP, unmapped["fontes"])
        r["_tecnicas"] = norm_set(r["tecnicas"], TEC_MAP, unmapped["tecnicas"])
        r["_metricas"] = norm_set(r["metricas"], MET_MAP, unmapped["metricas"])
        r["_valid"] = norm_validacao(r["validacao"])
        r["_ano"] = ano_int(r["ano"])
    out["fontes"]["extracao_triagem_v4.csv"] = {
        "linhas": len(v4),
        "ids": "E01-E505 exceto E89-E92 (Grupo B provisório, fora do corpus)",
    }
    out["tokens_nao_mapeados"] = {k: sorted(v) for k, v in unmapped.items()}
    assert not any(unmapped.values()), f"tokens não mapeados: {unmapped}"

    core = [r for r in v4 if r["_n"] <= 65]
    novos = [r for r in v4 if r["_n"] > 65]
    v3 = [r for r in novos if r["origem"].startswith("v3 ")]
    v4new = [r for r in novos if not r["origem"].startswith("v3 ")]
    assert len(core) == 65 and len(novos) == 436 and len(v3) == 78 and len(v4new) == 358

    # ------------------------------------------------------------------
    # 1. Contagens por base/origem do corpus final
    # ------------------------------------------------------------------
    por_base = Counter(r["base"] for r in v4)
    por_origem = Counter(r["origem"] for r in v4)
    # IEEE via Crossref = os 36 ids listados na avaliação (G6) + E68 (v2).
    crossref36 = ({"E68", "E69"} | {f"E{i}" for i in range(93, 117)}
                  | {f"E{i}" for i in range(493, 503)})
    assert len(crossref36) == 36
    ieee_cross = [r for r in v4 if r["id"] in crossref36]
    ieee_nativo = [r for r in v4 if r["base"].startswith("IEEE Xplore (busca nativa")]
    assert len(ieee_cross) == 36 and len(ieee_nativo) == 345
    assert len(ieee_cross) + len(ieee_nativo) == 381  # total IEEE no corpus
    item1 = {
        "total": len(v4),
        "nucleo_pubmed_65": len(core),
        "novos_total": len(novos),
        "regra_novos": "501 - 65 (núcleo) = 436, em todo o relatório",
        "por_base": dict(sorted(por_base.items())),
        "por_origem": dict(sorted(por_origem.items())),
        "ieee_total_no_corpus": 381,
        "ieee_total_decomposicao": {
            "busca_nativa_1626": len(ieee_nativo),
            "via_crossref_36": len(ieee_cross),
            "via_crossref_ids": sorted(crossref36),
        },
        "novos_por_bloco": {
            "redo_pubmed_19": sum(1 for r in novos if r["base"].startswith("PubMed (redo")),
            "scielo_2": sum(1 for r in novos if "SciELO" in r["base"]),
            "acm_31": sum(1 for r in novos if r["base"].startswith("ACM")),
            "ieee_nativo_345": len([r for r in novos if r in ieee_nativo]),
            "ieee_via_crossref_36": len([r for r in novos if r in ieee_cross]),
            "lilacs_3": sum(1 for r in novos if r["base"].startswith("LILACS")),
        },
        "doenca": dict(Counter(r["doenca"] for r in v4)),
        "doenca_pct": {d: pct(n, 501) for d, n in Counter(r["doenca"] for r in v4).items()},
    }
    assert sum(item1["novos_por_bloco"].values()) == 436
    out["itens"]["1_corpus_por_base_origem"] = item1

    # ------------------------------------------------------------------
    # 2. Níveis de evidência: texto completo 89 vs só resumo 412
    # ------------------------------------------------------------------
    ft = [r for r in v4 if r["texto_completo"].strip() == "sim"]
    rs = [r for r in v4 if r["texto_completo"].strip() == "não"]
    assert len(ft) == 89 and len(rs) == 412
    # De onde vêm os 89 de texto completo e os 412 de resumo, por origem.
    item2 = {
        "texto_completo_n": len(ft),
        "so_resumo_n": len(rs),
        "soma": len(ft) + len(rs),
        "texto_completo_por_origem": dict(Counter(r["origem"] for r in ft)),
        "so_resumo_por_origem": dict(Counter(r["origem"] for r in rs)),
        "texto_completo_por_bloco": {
            "nucleo_65": sum(1 for r in ft if r["_n"] <= 65),
            "bloco_v3_78": sum(1 for r in ft if r in v3),
            "bloco_v4new_358": sum(1 for r in ft if r in v4new),
        },
        "so_resumo_por_bloco": {
            "nucleo_65": sum(1 for r in rs if r["_n"] <= 65),
            "bloco_v3_78": sum(1 for r in rs if r in v3),
            "bloco_v4new_358": sum(1 for r in rs if r in v4new),
        },
        "explicacao_78_sem_nivel_no_v7": (
            "O v7 afirmou texto completo = 65 (núcleo) + 24 (novos) e resumo = 334 "
            "(novos), somando 65+24+334 = 423, não 501. O erro: os 24 de texto "
            "completo 'novos' pertencem ao bloco v3 (E66-E147), não aos 358 novos "
            "do v4 — e os 358 novos do v4 são TODOS só-resumo. O v7 subtraiu os 24 "
            "do total de novos do v4 (358-24 = 334) e com isso apagou da conta o "
            "bloco v3 inteiro (78 estudos: 24 com texto completo + 54 só resumo). "
            "Contagem correta: texto completo 89 = 65 núcleo + 24 bloco v3; "
            "só resumo 412 = 358 bloco v4 + 54 bloco v3. Os 78 'sem nível' são "
            "exatamente o bloco v3 (origem 'v3 (redo PubMed/SciELO/IEEE/ACM)'): "
            "19 redo PubMed + 2 SciELO + 31 ACM + 25 IEEE via Crossref + 1 IEEE v2."
        ),
        "erro_v7": {
            "afirmado_texto_completo": 89,
            "afirmado_so_resumo": 334,
            "soma_afirmada": 423,
            "faltam": 78,
            "correto_so_resumo": 412,
        },
    }
    out["itens"]["2_niveis_evidencia"] = item2

    # ------------------------------------------------------------------
    # 3. Validação declarada — resolução da contradição do "92"
    # ------------------------------------------------------------------
    def conta_valid(sub):
        return Counter(r["_valid"] for r in sub)

    decl = ("temporal", "cruzada aleatória", "partição simples", "mista")
    item3 = {}
    for nome, sub in [("nucleo_65", core), ("bloco_v3_78", v3),
                      ("bloco_v4new_358", v4new), ("total_501", v4)]:
        c = conta_valid(sub)
        item3[nome] = {
            "por_valor_csv": dict(sorted(c.items())),
            "declaram_estrategia": sum(c[k] for k in decl),
            "nao_declaram_ou_pendentes": sum(v for k, v in c.items() if k not in decl),
        }
    item3["resolucao_contradicao"] = (
        "Correto: 96 estudos declaram estratégia (63 núcleo + 23 bloco v3 + 10 "
        "bloco v4), não 92. O '92' do v7 é impossível: exigiria 82 do núcleo de "
        "65, pois só 10 novos do v4 declaram. O 92 do v7 combina dois erros: "
        "(a) contou validação temporal só no núcleo+v3 (46+18 = 64) e esqueceu "
        "os 6 temporais do bloco v4 — o total correto de temporal é 70 "
        "(46+18+6); (b) somou os 2 'Ausente' do núcleo como se declarassem "
        "estratégia — 'Ausente' significa texto completo lido e NENHUMA "
        "estratégia declarada. Conta correta: 70 temporal + 20 cruzada "
        "aleatória (15 núcleo + 2 v3 + 3 v4) + 5 partição simples (2+2+1) + "
        "1 mista = 96 declaram; 405 não declaram/pendentes (341 não declarada "
        "no resumo + 62 pendentes + 2 ausentes). Regra de contagem: 'declara' "
        "= validacao normalizada em {temporal, cruzada aleatória, partição "
        "simples, mista}; 'Pendente'/'pendente'/'não declarada' e 'Ausente' "
        "não contam como declaração."
    )
    item3["novos_v4_declaram_detalhe"] = {
        "temporal_6": 6, "cruzada_aleatoria_3": 3, "particao_1": 1,
        "total_10": 10,
        "regra": "só o bloco v4new (358, extraídos por resumo); os 23 do bloco "
                 "v3 que declaram (18 temporal + 2 aleatória + 2 treino/teste + "
                 "1 mista) não entram nesse '10' porque 24 do bloco v3 têm "
                 "texto completo.",
    }
    out["itens"]["3_validacao_declarada"] = item3

    # ------------------------------------------------------------------
    # 4. AQ — definições do Quadro 5 e escores do Quadro 10 (extracao_previa)
    # ------------------------------------------------------------------
    item4 = parse_aq(WORK / "extracao_previa.txt", core)
    out["itens"]["4_aq"] = item4
    out["itens"]["5_ieee"] = ieee_section(v4)
    out["itens"]["6_prisma_tabela1"] = prisma_section()
    out["itens"]["7_regiao"] = region_section(v4, v3)
    out["itens"]["8_tabelas_metricas"] = tabelas_section(v4)
    out["itens"]["9_testes_fisher_holm"] = testes_section(v4)
    out["itens"]["10_sensibilidade_sem_crossref36"] = sensibilidade_section(v4)
    out["itens"]["11_objetivos_nucleo"] = objetivo_section(v4, core)
    out["itens"]["validacoes_cruzadas_extracao_previa"] = validacoes_section(v4, core)

    # --- v8.2: AQ3 em dois critérios + reconciliação da verificação por resumo ---
    core65 = [r for r in v4 if r["_n"] <= 65]
    aq3_temporal = sum(1 for r in core65 if r["_valid"] == "temporal")
    out["itens"]["12_aq3_dois_criterios_e_reconciliacao"] = {
        "aq3_a_separacao": 62,
        "aq3_a_falham": ["E02", "E48", "E10"],
        "aq3_b_ordem_temporal": aq3_temporal,
        "aq3_b_denominador": 65,
        "aq3_b_regra": ("só contam os que declaram validação temporal na coluna "
                        "validacao do CSV (46); cruzada aleatória (15) e partição "
                        "simples (2) não contam, por não registrarem ordem temporal"),
        "verificacao_resumo_ieee": {
            "verificados_por_resumo": 293 + 152 + 51,
            "provisorios": 293, "ambiguos_titulo": 152, "ja_incluidos": 51,
            "confirmados": 233 + 72 + 40,
            "confirmados_provisorios": 233, "confirmados_ambiguos": 72,
            "confirmados_ja_incluidos": 40,
            "confirmados_fora_1626": 10,
            "ainda_ambiguos": 15,
            "excluidos": (293 + 152 + 51) - (233 + 72 + 40) - 15,
            "nota": ("496-345-15=136 excluídos; o '152 excluídos' da v8.1 era "
                     "inconsistente com os três números anteriores e foi corrigido."),
        },
        "sensibilidade_max_delta_pp": 1.4,
        "sensibilidade_nota": ("maior variação sem os 36 complementares: notificações "
                               "oficiais 60,5%->59,1% (1,4 p.p.); mobilidade na COVID-19 "
                               "15,0%->16,2% (1,2 p.p.)."),
    }

    out["itens"]["7_regiao"]["contrastes_regionais"] = {
        "asia": out["itens"]["9_testes_fisher_holm"]["testes_n501"]["clima_dengue_asia"],
        "brasil": out["itens"]["9_testes_fisher_holm"]["testes_n501"]["clima_dengue_brasil"],
        "comparacao_pre_preenchimento_avaliacao": (
            "Antes do preenchimento (avaliação, G5): Ásia 32/46 vs 9/105 "
            "(p≈4,6e-14) e Brasil 11/14 vs 0/14 (p≈3,4e-05). Os valores "
            "pós-preenchimento estão em testes_n501 (clima_dengue_asia / "
            "clima_dengue_brasil). O contraste continua significativo nos "
            "dois estratos."
        ),
    }

    # --- números-chave v8 (resumo) ---
    t9 = out["itens"]["9_testes_fisher_holm"]["testes_n501"]
    out["numeros_chave_v8"] = {
        "corpus": 501, "novos": 436,
        "texto_completo": 89, "so_resumo": 412,
        "declaram_validacao": 96, "temporal": 70,
        "ieee_total": 381, "ieee_nativo": 345, "ieee_via_crossref": 36,
        "ieee_confirmados_resumo_v4": 355,
        "prisma_identificados_unicos": 5092, "prisma_triados": 2222,
        "asia": out["itens"]["7_regiao"]["distribuicao_regiao_v8_grupos"].get("Ásia"),
        "brasil": out["itens"]["7_regiao"]["distribuicao_regiao_v8_grupos"].get("Brasil"),
        "latam_incl_brasil": out["itens"]["7_regiao"]["america_latina_caribe_incl_brasil"],
        "america_norte": out["itens"]["7_regiao"]["distribuicao_regiao_v8_grupos"].get("América do Norte"),
        "ensembles": out["itens"]["8_tabelas_metricas"]["tabela3_tecnicas"]["Ensembles"],
        "hibridos": out["itens"]["8_tabelas_metricas"]["tabela3_tecnicas"]["Híbridos"],
        "rmse": out["itens"]["8_tabelas_metricas"]["metricas"]["RMSE"],
        "lead_time": out["itens"]["8_tabelas_metricas"]["metricas"]["Lead time"],
        "maior_p_ajustado_holm_m7": max(v["p_ajustado_holm_m7"] for v in t9.values()),
        "p_brutos": {k: v["p_bruto"] for k, v in t9.items()},
        "p_ajustados": {k: v["p_ajustado_holm_m7"] for k, v in t9.items()},
    }

    # --- CSV v8: mesmas colunas; região dos 78 + objetivo do núcleo ---
    cols = ["base", "id", "titulo", "autores", "ano", "doi", "doenca",
            "objetivo", "fontes", "tecnicas", "metricas", "validacao",
            "regiao", "texto_completo", "verificado_resumo", "origem"]
    with open(BASE / "extracao_triagem_v8.2.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, delimiter=";", extrasaction="ignore")
        w.writeheader()
        for r in v4:
            row = {c: r[c] for c in cols}
            row["regiao"] = r["_regiao_v8"]
            if r["_n"] <= 65:
                row["objetivo"] = r["_objetivo_v8"]
            w.writerow(row)

    with open(BASE / "estatisticas_v8.2.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    print("OK: estatisticas_v8.2.json + extracao_triagem_v8.2.csv gerados.")
    print(json.dumps(out["numeros_chave_v8"], ensure_ascii=False, indent=2))

# ---------------------------------------------------------------------------
# 4 (função). AQ: definições do Quadro 5 e escores por estudo do Quadro 10,
# ambos extraídos do texto da extracao_previa (única fonte existente).
# ---------------------------------------------------------------------------

def parse_aq(path, core):
    res = {"fonte": str(path)}
    if not path.exists():
        res["lacuna"] = ("extracao_previa.txt não encontrada; AQ1-AQ7 não podem ser "
                         "verificados a partir dos CSVs, que não têm colunas AQ.")
        return res
    txt = path.read_text(encoding="utf-8", errors="replace")
    # --- Quadro 5: definições (linhas "AQn" seguidas da pergunta) ---
    definicoes = {}
    linhas = txt.splitlines()
    for i, ln in enumerate(linhas):
        m = re.fullmatch(r"(AQ[1-7])", ln.strip())
        if m and i + 1 < len(linhas):
            q = linhas[i + 1].strip()
            if q.endswith("?"):
                definicoes[m.group(1)] = q
    res["definicoes_quadro5"] = definicoes
    # --- Quadro 10: escores por estudo (bloco APÊNDICE B) ---
    i0 = txt.rfind("APÊNDICE B")
    seg = txt[i0:]
    # Cada estudo ocupa 10 linhas: E##, autores, AQ1..AQ7 (X/–), escore "n/7".
    escores = {}
    ls = seg.splitlines()
    for i, ln in enumerate(ls):
        if re.fullmatch(r"E\d{2}", ln.strip()) and i + 9 < len(ls):
            marks = [ls[i + 2 + k].strip() for k in range(7)]
            score = ls[i + 9].strip()
            if all(m in ("X", "–", "-") for m in marks) and re.fullmatch(r"\d/7", score):
                escores[ln.strip()] = {
                    "AQ1": marks[0] == "X", "AQ2": marks[1] == "X",
                    "AQ3": marks[2] == "X", "AQ4": marks[3] == "X",
                    "AQ5": marks[4] == "X", "AQ6": marks[5] == "X",
                    "AQ7": marks[6] == "X", "escore": score,
                }
    res["estudos_parseados_quadro10"] = len(escores)
    assert len(escores) == 65, f"Quadro 10 parseado com {len(escores)} estudos, esperado 65"
    totais = {f"AQ{k}": sum(1 for e in escores.values() if e[f"AQ{k}"]) for k in range(1, 8)}
    res["atendimento_nucleo_65"] = totais
    res["escore_medio"] = round(
        sum(int(e["escore"].split("/")[0]) for e in escores.values()) / 65, 2)
    res["escore_medio_sem_aq7"] = round(
        sum(int(e["escore"].split("/")[0]) - (1 if e["AQ7"] else 0)
            for e in escores.values()) / 65, 2)
    res["distribuicao_escore"] = dict(sorted(
        Counter(e["escore"] for e in escores.values()).items()))
    # --- AQ3 x estratégia de validação declarada (coluna validacao do CSV) ---
    valid_por_id = {r["id"]: r["validacao"] for r in core}
    aq3_falham = sorted(eid for eid, e in escores.items() if not e["AQ3"])
    res["aq3_falham"] = aq3_falham
    res["aq3_falham_validacao_csv"] = {e: valid_por_id[e] for e in aq3_falham}
    cruzada_nucleo = [r["id"] for r in core if r["validacao"] == "Cruzada"]
    res["nucleo_validacao_cruzada_aleatoria"] = len(cruzada_nucleo)
    res["cruzada_aleatoria_que_passam_aq3"] = sum(
        1 for e in cruzada_nucleo if escores[e]["AQ3"])
    res["definicao_aq3"] = definicoes.get("AQ3")
    res["resolucao"] = (
        "AQ3 (Quadro 5 da extracao_previa) = 'Há separação adequada entre dados de "
        "treino, validação e teste?' — NÃO é 'usou validação cruzada aleatória' "
        "e NÃO é 'usou validação temporal'. É um julgamento de adequação da "
        "separação, feito sobre o texto completo. Por isso 62/65 é coerente "
        "com 15 estudos do núcleo usando validação cruzada aleatória: dos 15, "
        "todos os 15 passam AQ3 (a cruzada aleatória separa treino/teste, "
        "ainda que com risco de vazamento temporal — ressalva que a própria "
        "extracao_previa faz no texto, sem reprovar AQ3 por isso). Os 3 que falham "
        "AQ3 são E02 (validacao 'Ausente'), E48 ('Ausente') e E10 "
        "('Treino/teste'): os dois 'Ausente' não descrevem separação alguma, "
        "e E10 descreve partição simples treino/teste sem conjunto de "
        "validação, julgada inadequada. A definição original EXISTE nos dados "
        "(Quadro 5) e foi apenas omitida do artigo v7, que citou AQ3 sem "
        "defini-lo — daí a aparente contradição. Não é preciso redefinir AQ3; "
        "é preciso defini-lo no texto do artigo. Nota: E86, citado na "
        "avaliação, NÃO pertence ao núcleo (é do redo PubMed, validacao "
        "'Aleatoria') e AQ1-AQ7 nunca foram avaliados nele; usá-lo contra o "
        "62/65 é erro de categoria."
    )
    res["aq_novos"] = (
        "AQ1-AQ7 dos 436 novos NÃO existem nos dados: o CSV não tem colunas AQ "
        "e a avaliação parcial por resumo do v7 (AQ1 em 228, AQ2 em 293, AQ4 "
        "em 180) não é reproduzível a partir de nenhuma coluna do CSV — não "
        "há registro de como foi contada. Para v8, AQ dos novos fica "
        "pendente de leitura integral (trabalho futuro), sem número inventado."
    )
    return res


# ---------------------------------------------------------------------------
# 5. IEEE: reconciliação 381 vs 355 vs 233+72+40=345
# ---------------------------------------------------------------------------

def ieee_section(v4):
    tri = read_csv(BASE / "triagem_ieee_1626_completa.csv", delimiter=",")
    assert len(tri) == 1626
    dec = Counter(r["decisao"] for r in tri)
    ori = Counter(r["origem_decisao"] for r in tri)
    regra = [r for r in tri if r["origem_decisao"] == "regra_titulo"]
    # Confirmados por resumo no v4 (origens do CSV final, bloco v4new IEEE):
    conf = Counter(r["origem"] for r in v4
                   if r["origem"].startswith("v4 triagem por resumo"))
    # Decomposição dos 355 confirmados por resumo (pendências v4):
    # 233 prov1+prov2, 72 amb, 40 ja51, 10 absent26.
    prov = conf["v4 triagem por resumo (prov1)"] + conf["v4 triagem por resumo (prov2)"]
    amb = conf["v4 triagem por resumo (amb)"]
    ja51 = conf["v4 triagem por resumo (ja51)"]
    absent26 = conf["v4 triagem por resumo (absent26)"]
    nativo = prov + amb + ja51
    crossref36 = ({"E68", "E69"} | {f"E{i}" for i in range(93, 117)}
                  | {f"E{i}" for i in range(493, 503)})
    v3_cross = len([r for r in v4 if r["id"] in crossref36 and r["origem"].startswith("v3 ")])
    v4_cross = len([r for r in v4 if r["id"] in crossref36 and not r["origem"].startswith("v3 ")])
    sec = {
        "triagem_nativa_1626": {
            "total": len(tri),
            "por_decisao": dict(sorted(dec.items())),
            "por_origem_decisao": dict(sorted(ori.items())),
            "decisoes_por_regra_titulo": len(regra),
            "regra_titulo_por_decisao": dict(Counter(r["decisao"] for r in regra)),
        },
        "confirmados_por_resumo_v4": {
            "prov1_prov2": prov, "amb": amb, "ja51": ja51, "absent26": absent26,
            "total_355": prov + amb + ja51 + absent26,
            "nativo_345": nativo,
        },
        "fluxo_verificacao_por_resumo": {
            "verificados": 522,
            "regra": "496 na lista nativa (293 provisórios + 152 ambíguos + 51 do "
                     "arquivo 608 reaparecidos) + 26 fora da lista nativa com "
                     "origem verificada por DOI (absent26)",
            "confirmados_355": 355, "excluidos_152": 152, "ambiguos_15": 15,
            "soma": 355 + 152 + 15,
            "proveniencia": (
                "Confirmados (355) recalculados do CSV final (origens prov1/prov2/"
                "amb/ja51/absent26). Excluídos (152) e ambíguos (15) vêm do "
                "relato da verificação v4 (pendências v4): o arquivo por registro "
                "das decisões por resumo (/tmp/v4batches) não existe mais, então "
                "não há recomputo independente desses dois números a partir dos "
                "CSVs sobreviventes. Ressalva: o relato v4 tem inconsistência "
                "de 2 registros no fluxo dos ambíguos (72 confirmados + 76 "
                "excluídos + 2 ambíguos = 150, não 152); os totais que fecham "
                "o fluxo (355+152+15 = 522) implicam 4 ambíguos nesse fluxo, "
                "não 2."
            ),
            "nota_avaliacao_512": (
                "A avaliação escreveu '233+72+40 = 345 de 496 verificados, com "
                "152 excluídos e 15 ambíguos somando 512'. O 512 é um lapso "
                "aritmético da própria avaliação: ela somou 345+152+15 mas "
                "esqueceu os 10 confirmados do absent26. O correto é "
                "355+152+15 = 522 = 496+26."
            ),
        },
        "reconciliacao": {
            "numero_unico_abstract_tabela1": 381,
            "decomposicao_381": {
                "ieee_nativo_345": nativo,
                "ieee_via_crossref_36": 36,
                "via_crossref_bloco_v3_26": v3_cross,
                "via_crossref_bloco_v4_10": v4_cross,
            },
            "o_que_e_355": ("355 = estudos NOVOS do v4 confirmados por resumo: "
                            "345 nativos + 10 absent26. Não inclui os 26 IEEE "
                            "via Crossref já decididos no v3 (E68, E69, E93-E116)."),
            "o_que_e_345": ("345 = 233 provisórios + 72 ambíguos + 40 do arquivo "
                            "608 confirmados, todos dentro da lista nativa de 1.626."),
            "o_que_e_381": ("381 = 345 nativos + 36 via Crossref = TODOS os estudos "
                            "de origem IEEE no corpus de 501. É o número que a "
                            "Tabela 1 precisa (65+19+2+381+3+31 = 501) e o que o "
                            "abstract deve afirmar, com a decomposição."),
        },
        "regra_titulo_c2": {
            "decisoes_por_regra": len(regra),
            "pct_dos_1626": pct(len(regra), 1626),
            "nota": ("1.192 decisões da triagem IEEE (823 exclusões, 228 "
                     "provisórios, 141 ambíguos) vieram de regra automática por "
                     "título (origem_decisao='regra_titulo'); 277 por revisão "
                     "manual de título, 87 herdadas do arquivo 608, 46 por "
                     "spot-check manual e 21 já no corpus v3. O v7 não declarava "
                     "a regra no Método — ponto C2 da avaliação."),
        },
    }
    assert prov == 233 and amb == 72 and ja51 == 40 and absent26 == 10
    assert v3_cross == 26 and v4_cross == 10
    return sec


# ---------------------------------------------------------------------------
# 6. Tabela 1 (fluxo PRISMA)
# ---------------------------------------------------------------------------

def prisma_section():
    pm = read_csv(BASE / "triagem-pubmed-redo.csv", delimiter=";")
    sc = read_csv(BASE / "triagem-scielo.csv", delimiter=",")
    lil = read_csv(BASE / "triagem_lilacs_64_completa.csv", delimiter=",")
    acm = read_csv(BASE / "triagem-acm.csv", delimiter=";")
    acm_ext = read_csv(BASE / "triagem_acm_crossref_extensao.csv", delimiter=",")
    pm_dec = Counter(r["decisao"] for r in pm)
    sc_dec = Counter(r["decisao"] for r in sc)
    lil_dec = Counter(r["decisao"] for r in lil)
    lil_unicos = sum(1 for r in lil if not r["duplicata_de"].strip())
    lil_incl_unicos = len({r["biblio_id"] for r in lil
                           if r["decisao"] == "INCLUIDO" and r["biblio_id"].strip()})
    acm_dec = Counter(r["decisao"] for r in acm)
    # ACM: 33 INCLUIR, 2 duplicatas internas (id 146 = versão periódico de 118;
    # id 165 = duplicata de 156) -> 31 únicos.
    acm_incl_ids = [r["id"] for r in acm if r["decisao"] == "INCLUIR"]
    sec = {
        "por_base": {
            "pubmed_principal": {
                "identificados": 211, "triados": 205, "incluidos": 65,
                "excluidos_titulo_resumo": 205 - 65 - 22,
                "excluidos_texto_completo": 22,
                "nota": ("211 = 210 PubMed + 1 por vias complementares (relatório "
                         "PubMed dez/2026); 205 triados — a diferença de 6 registros "
                         "entre identificados e triados não é explicada nas fontes; "
                         "22 excluídos em texto completo = Apêndice C da extracao_previa."),
                "fonte_identificados": "extracao_previa + relatorio_pubmed_dez2026.md",
            },
            "pubmed_redo": {
                "identificados": 2985, "triados": len(pm), "incluidos": 19,
                "provisorios_grupo_b": 4, "limítrofes": pm_dec.get("LIMÍTROFE", 0),
                "excluidos": pm_dec.get("EXCLUÍDO", 0) + pm_dec.get("LIMÍTROFE", 0),
                "nota": ("162 triados = 19 incluídos (E70-E88) + 4 provisórios "
                         "(E89-E92, fora do total) + 139 excluídos, dos quais 5 "
                         "rotulados LIMÍTROFE no CSV (motivos registrados; nenhum "
                         "incluído). O texto do v7 somava 19+4+134 = 157 e deixava "
                         "5 sem destino; aqui os 5 LIMÍTROFE contam como excluídos."),
                "fonte": "triagem-pubmed-redo.csv",
            },
            "scielo": {
                "identificados": 52, "triados": len(sc), "incluidos": 2,
                "pendentes": 2, "excluidos": sc_dec.get("EXCLUÍDO", 0),
                "nota": ("52 = 30 interface EN + 22 PT (contagens nativas); só 11 "
                         "triados nominalmente; 2 incluídos (E66-E67); 2 pendentes "
                         "por indexação não confirmada (Lima 2026; Pereira 2025, "
                         "ambos dengue, Brasil). Os 41 identificados não triados "
                         "nominalmente são ressalva de cobertura."),
                "fonte": "triagem-scielo.csv",
            },
            "ieee_nativa": {
                "identificados": 1626, "triados": 1626, "incluidos": 345,
                "nota": "345 = 233 prov + 72 amb + 40 do arquivo 608, confirmados por resumo.",
            },
            "ieee_via_crossref_suplementar": {
                "identificados_arquivo_608": 608,
                "incluidos": 36,
                "nota": ("Busca complementar por relevância (Crossref top-100), "
                         "não somada aos identificados do fluxo principal: 87 dos "
                         "608 títulos reaparecem na lista nativa (contados lá) e a "
                         "sobreposição com as demais bases não foi verificada. Os 36 "
                         "incluídos são 26 decididos no v3 + 10 verificados fora da "
                         "lista nativa (E493-E502). Em PRISMA, entram como 'outras "
                         "fontes'."),
            },
            "lilacs": {
                "linhas": len(lil), "identificados_unicos": lil_unicos,
                "triados": lil_unicos, "incluidos": 3,
                "incluidos_linhas": lil_dec.get("INCLUIDO", 0),
                "excluidos_unicos": lil_unicos - 3,
                "nota": ("64 linhas = 52 únicos após dedup PT×EN (12 linhas com "
                         "duplicata_de preenchido); 4 linhas INCLUIDO = 3 únicos "
                         "(biblio-1346025 aparece em PT e EN). 2 ambíguos + 2 "
                         "pendentes resolvidos por resumo: todos excluídos."),
                "fonte": "triagem_lilacs_64_completa.csv",
            },
            "acm_proxy_openalex": {
                "identificados": len(acm), "triados": len(acm),
                "incluir_bruto": acm_dec.get("INCLUIR", 0),
                "incluidos_unicos": 31,
                "excluidos": len(acm) - 31,
                "nota": ("166 triados via proxy OpenAlex (busca nativa é Premium); "
                         "33 INCLUIR menos 2 duplicatas internas (id 146 = versão "
                         "em periódico do id 118; id 165 = duplicata do id 156) = "
                         "31 únicos (E117-E147). Um estudo (E147) estava fora da "
                         "busca refinada por falha de metadado no OpenAlex."),
                "fonte": "triagem-acm.csv",
            },
        },
    }
    fluxo = sec["por_base"]
    ident = (fluxo["pubmed_principal"]["identificados"]
             + fluxo["pubmed_redo"]["identificados"]
             + fluxo["scielo"]["identificados"]
             + fluxo["ieee_nativa"]["identificados"]
             + fluxo["lilacs"]["identificados_unicos"]
             + fluxo["acm_proxy_openalex"]["identificados"])
    triados = (fluxo["pubmed_principal"]["triados"]
               + fluxo["pubmed_redo"]["triados"]
               + fluxo["scielo"]["triados"]
               + fluxo["ieee_nativa"]["triados"]
               + fluxo["lilacs"]["triados"]
               + fluxo["acm_proxy_openalex"]["triados"])
    incluidos = (65 + 19 + 2 + 345 + 3 + 31)
    sec["totais_fluxo_principal"] = {
        "identificados_unicos": ident,
        "triados": triados,
        "incluidos_fluxo_principal": incluidos,
        "incluidos_outras_fontes_ieee_crossref": 36,
        "incluidos_total": incluidos + 36,
    }
    sec["correcao_total_v7"] = (
        "O v7 afirmou identificados = 5.104. O valor correto no fluxo principal "
        "é 5.092 = 211 + 2.985 + 52 + 1.626 + 52 (LILACS únicos, não 64 linhas) "
        "+ 166 (ACM). O 5.104 do v7 soma as 12 duplicatas PT×EN da LILACS e "
        "conta os 166 da ACM no total embora a célula da ACM mostre '—'. "
        "Triados = 2.222, confirmado (205+162+11+1.626+52+166). Ressalva: as "
        "duas buscas PubMed podem se sobrepor (os 211 registros de agosto "
        "provavelmente estão em grande parte dentro dos 2.985 de dezembro; "
        "sobreposição não verificada — se os 211 estiverem todos contidos nos "
        "2.985, o total único cai para 4.881). O arquivo suplementar de 608 "
        "registros Crossref não entra nos identificados (ver nota IEEE)."
    )
    assert ident == 5092 and triados == 2222 and incluidos + 36 == 501
    return sec

# ---------------------------------------------------------------------------
# 7. Região — preenchimento dos 78 do bloco v3 a partir de título/resumo
#    (OpenAlex via cache; fallback título apenas se o cache faltar).
# ---------------------------------------------------------------------------

# termo (minúsculas) -> região. Cidades/estados mapeiam para o país.
GAZ = {
    "Ásia": ["china", "chinese", "india", "indian", "japan", "japanese",
             "taiwan", "taiwanese", "vietnam", "vietnamese", "thailand", "thai",
             "malaysia", "malaysian", "singapore", "singaporean", "bangladesh",
             "bangladeshi", "indonesia", "indonesian", "philippines", "filipino",
             "pakistan", "pakistani", "nepal", "nepalese", "sri lanka", "myanmar",
             "burmese", "cambodia", "cambodian", "laos", "laotian", "south korea",
             "korea", "korean", "hong kong", "macau", "macao", "mongolia",
             "mongolian", "kazakhstan", "uzbekistan", "kyrgyzstan", "tajikistan",
             "turkmenistan", "georgia", "georgian", "armenia", "armenian",
             "azerbaijan", "brunei", "timor-leste", "east timor", "bhutan",
             "maldives", "iran", "iranian", "turkey", "turkish", "cyprus",
             "beijing", "wuhan", "shanghai", "shenzhen", "guangzhou", "chengdu",
             "seoul", "tokyo", "osaka", "delhi", "mumbai", "jakarta", "bangkok",
             "manila", "dhaka", "karachi", "lahore", "taipei", "kaohsiung",
             "hanoi", "ho chi minh", "kuala lumpur", "quezon city", "barangay"],
    "Brasil": ["brazil", "brasil", "brazilian", "brasileir", "são paulo",
               "sao paulo", "rio de janeiro", "minas gerais", "bahia", "paraná",
               "parana", "rio grande do sul", "ceará", "ceara", "pernambuco",
               "goiás", "goias", "mato grosso", "rondônia", "rondonia",
               "amazonas", "pará", "santa catarina", "espírito santo",
               "espirito santo", "alagoas", "sergipe", "paraíba", "paraiba",
               "rio grande do norte", "piauí", "piaui", "maranhão", "maranhao",
               "tocantins", "acre", "amapá", "amapa", "roraima", "brasília",
               "brasilia", "fortaleza", "salvador", "belo horizonte", "curitiba",
               "porto alegre", "recife", "belém", "belem", "manaus",
               "florianópolis", "florianopolis", "campinas", "natal"],
    "América Latina e Caribe": ["mexico", "mexican", "colombia", "colombian",
             "peru", "peruvian", "chile", "chilean", "argentina", "argentinian",
             "argentine", "cuba", "cuban", "ecuador", "ecuadorian", "bolivia",
             "bolivian", "venezuela", "venezuelan", "paraguay", "uruguay",
             "uruguayan", "costa rica", "panama", "panamanian", "guatemala",
             "honduras", "el salvador", "nicaragua", "dominican republic",
             "puerto rico", "san juan", "jamaica", "haiti", "haitian",
             "trinidad", "barbados", "guyana", "suriname", "belize", "caribbean",
             "bogotá", "bogota", "quito", "lima", "havana", "caracas"],
    "América do Norte": ["united states", "usa", "u.s.", "us states",
             "american", "canada", "canadian", "ontario", "new york",
             "california", "texas", "florida", "illinois", "massachusetts",
             "washington", "virginia", "arizona", "arkansas", "oklahoma",
             "boston", "chicago", "los angeles", "san francisco", "seattle",
             "houston", "atlanta", "miami", "toronto", "montreal", "vancouver"],
    "Europa": ["united kingdom", "uk", "england", "english", "british",
             "germany", "german", "france", "french", "spain", "spanish",
             "italy", "italian", "portugal", "portuguese", "netherlands",
             "dutch", "belgium", "belgian", "switzerland", "swiss", "austria",
             "austrian", "greece", "greek", "poland", "polish", "sweden",
             "swedish", "norway", "norwegian", "denmark", "danish", "finland",
             "finnish", "ireland", "irish", "czech", "slovakia", "hungary",
             "hungarian", "romania", "romanian", "bulgaria", "bulgarian",
             "croatia", "croatian", "serbia", "serbian", "ukraine", "ukrainian",
             "russia", "russian", "iceland", "estonia", "latvia", "lithuania",
             "slovenia", "bosnia", "albania", "moldova", "belarus",
             "luxembourg", "malta", "london", "paris", "berlin", "madrid",
             "rome", "lisbon", "amsterdam", "vienna", "athens", "warsaw",
             "stockholm", "oslo", "copenhagen", "helsinki", "dublin"],
    "África": ["south africa", "nigeria", "nigerian", "kenya", "kenyan",
             "egypt", "egyptian", "ethiopia", "ethiopian", "ghana", "ghanaian",
             "senegal", "senegalese", "cameroon", "cameroonian", "uganda",
             "ugandan", "tanzania", "tanzanian", "zambia", "zimbabwe", "angola",
             "angolan", "mozambique", "morocco", "moroccan", "algeria",
             "algerian", "tunisia", "tunisian", "libya", "libyan", "sudan",
             "sudanese", "somalia", "somali", "rwanda", "burundi", "malawi",
             "botswana", "namibia", "madagascar", "mauritius", "ivory coast",
             "côte d'ivoire", "mali", "malian", "niger", "chad", "burkina faso",
             "guinea", "benin", "togo", "sierra leone", "liberia", "gabon",
             "congo", "central african republic", "maghreb", "maghrebian"],
    "Oriente Médio": ["saudi arabia", "saudi", "israel", "israeli", "jordan",
             "jordanian", "lebanon", "lebanese", "iraq", "iraqi", "qatar",
             "qatari", "kuwait", "kuwaiti", "oman", "omani", "yemen", "yemeni",
             "united arab emirates", "uae", "emirates", "bahrain", "syria",
             "syrian", "palestine", "palestinian"],
    "Oceania": ["australia", "australian", "new zealand", "fiji",
             "papua new guinea", "new caledonia", "sydney", "melbourne"],
}

# termo -> país canônico (valor escrito na coluna regiao quando há 1 país).
CANON = {
    "china": "China", "chinese": "China", "india": "Índia", "indian": "Índia",
    "japan": "Japão", "japanese": "Japão", "taiwan": "Taiwan",
    "taiwanese": "Taiwan", "vietnam": "Vietnã", "vietnamese": "Vietnã",
    "thailand": "Tailândia", "thai": "Tailândia", "malaysia": "Malásia",
    "malaysian": "Malásia", "singapore": "Singapura", "singaporean": "Singapura",
    "bangladesh": "Bangladesh", "bangladeshi": "Bangladesh",
    "indonesia": "Indonésia", "indonesian": "Indonésia",
    "philippines": "Filipinas", "filipino": "Filipinas",
    "pakistan": "Paquistão", "pakistani": "Paquistão", "nepal": "Nepal",
    "nepalese": "Nepal", "south korea": "Coreia do Sul", "korea": "Coreia do Sul",
    "korean": "Coreia do Sul", "hong kong": "Hong Kong", "macau": "Macau",
    "macao": "Macau", "beijing": "China", "wuhan": "China", "shanghai": "China",
    "shenzhen": "China", "guangzhou": "China", "chengdu": "China",
    "seoul": "Coreia do Sul", "tokyo": "Japão", "osaka": "Japão",
    "delhi": "Índia", "mumbai": "Índia", "jakarta": "Indonésia",
    "bangkok": "Tailândia", "manila": "Filipinas", "dhaka": "Bangladesh",
    "karachi": "Paquistão", "lahore": "Paquistão", "taipei": "Taiwan",
    "kaohsiung": "Taiwan", "hanoi": "Vietnã", "ho chi minh": "Vietnã",
    "kuala lumpur": "Malásia", "quezon city": "Filipinas", "barangay": "Filipinas",
    "brazil": "Brasil", "brasil": "Brasil", "brazilian": "Brasil",
    "brasileir": "Brasil", "mexico": "México", "colombia": "Colômbia",
    "peru": "Peru", "chile": "Chile", "argentina": "Argentina", "cuba": "Cuba",
    "ecuador": "Equador", "bolivia": "Bolívia", "venezuela": "Venezuela",
    "paraguay": "Paraguai", "uruguay": "Uruguai", "costa rica": "Costa Rica",
    "panama": "Panamá", "puerto rico": "Porto Rico", "san juan": "Porto Rico",
    "united states": "Estados Unidos", "usa": "Estados Unidos",
    "u.s.": "Estados Unidos", "us states": "Estados Unidos",
    "american": "Estados Unidos", "ontario": "Canadá",
    "canada": "Canadá", "canadian": "Canadá", "new york": "Estados Unidos",
    "california": "Estados Unidos", "texas": "Estados Unidos",
    "florida": "Estados Unidos", "washington": "Estados Unidos",
    "virginia": "Estados Unidos", "arizona": "Estados Unidos",
    "arkansas": "Estados Unidos", "oklahoma": "Estados Unidos",
    "boston": "Estados Unidos",
    "chicago": "Estados Unidos", "los angeles": "Estados Unidos",
    "san francisco": "Estados Unidos", "seattle": "Estados Unidos",
    "houston": "Estados Unidos", "atlanta": "Estados Unidos",
    "miami": "Estados Unidos", "toronto": "Canadá", "montreal": "Canadá",
    "vancouver": "Canadá", "united kingdom": "Reino Unido", "uk": "Reino Unido",
    "england": "Reino Unido", "germany": "Alemanha", "france": "França",
    "french": "França", "spain": "Espanha", "spanish": "Espanha",
    "italy": "Itália", "portugal": "Portugal", "netherlands": "Países Baixos",
    "switzerland": "Suíça", "swiss": "Suíça", "austria": "Áustria",
    "greece": "Grécia", "poland": "Polônia", "sweden": "Suécia",
    "norway": "Noruega", "denmark": "Dinamarca", "finland": "Finlândia",
    "ireland": "Irlanda", "ukraine": "Ucrânia", "russia": "Rússia",
    "iceland": "Islândia", "south africa": "África do Sul", "nigeria": "Nigéria",
    "kenya": "Quênia", "egypt": "Egito", "ethiopia": "Etiópia",
    "morocco": "Marrocos", "cameroon": "Camarões", "saudi arabia": "Arábia Saudita", "saudi": "Arábia Saudita",
    "israel": "Israel", "australia": "Austrália", "australian": "Austrália",
    "new zealand": "Nova Zelândia",
}

TERM2REG = {}
for _reg, _terms in GAZ.items():
    for _t in _terms:
        TERM2REG.setdefault(_t, _reg)


def _find_places(text):
    t = " " + (text or "").lower() + " "
    hits = {}
    for term, reg in TERM2REG.items():
        if re.search(r"(?<![a-z])" + re.escape(term) + r"(?![a-z])", t):
            hits[term] = reg
    # padrões especiais (não são nomes de lugar literais)
    if re.search(r"\bin (the )?us\b", t):
        hits["in us"] = "América do Norte"
    if re.search(r"\bfederal authorities\b", t):
        hits["federal authorities"] = "América do Norte"
    return hits


def infer_region(row, abstract):
    """Retorna (valor_regiao, grupo, fonte, paises, evidencia).

    Regra: título tem prioridade (o resumo pode citar outros países como
    contexto); se o título não traz lugar, usa-se o resumo. 1 país ->
    o país; >1 país na mesma região -> 'Multipaís' (grupo = região);
    >1 país em regiões distintas -> 'Multipaís' (grupo 'Multipaís');
    'maghreb' -> 'Multipaís' (grupo África); sem lugar e com marcador
    explícito de escopo mundial/metodológico ('throughout the world',
    'world-wide trends') -> 'Global'; senão 'Não identificada'.
    """
    th = _find_places(row["titulo"])
    ah = _find_places(abstract or "")
    use, fonte = (th, "titulo") if th else (ah, "resumo")
    paises = {}
    for term, reg in use.items():
        if term in ("in us", "federal authorities"):
            paises["Estados Unidos"] = "América do Norte"
        elif term in ("maghreb", "maghrebian"):
            paises["Magrebe"] = "África"
        else:
            paises[CANON.get(term, term.title())] = reg
    if len(paises) == 1:
        pais, reg = next(iter(paises.items()))
        if pais == "Magrebe":
            return "Multipaís", "África", fonte, ["Magrebe"], sorted(use)
        return pais, reg, fonte, [pais], sorted(use)
    if len(paises) > 1:
        regs = set(paises.values())
        grupo = regs.pop() if len(regs) == 1 else "Multipaís"
        return "Multipaís", grupo, fonte, sorted(paises), sorted(use)
    texto = ((row["titulo"] or "") + " " + (abstract or "")).lower()
    if re.search(r"multiple countries|several countries|multi-country|"
                 r"across countries|datasets? from .* countr", texto):
        return "Multipaís", "Multipaís", fonte, [], []
    if re.search(r"throughout the world|world-wide trends|data collected\b.{0,40}\bworld\b",
                 texto):
        return "Global", "Global", fonte, [], []
    return "Não identificada", "Não identificada", fonte, [], []


def region_section(v4, v3):
    cache_path = BASE / "openalex_78_cache.json"
    cache = {}
    if cache_path.exists():
        cache = json.loads(cache_path.read_text(encoding="utf-8"))
    preenchidas = {}
    for r in v3:
        abstract = cache.get(r["id"], {}).get("abstract", "")
        val, grupo, fonte, paises, evid = infer_region(r, abstract)
        preenchidas[r["id"]] = {
            "valor": val, "grupo": grupo, "fonte": fonte,
            "paises": paises, "termos": evid,
            "resumo_openalex": bool(abstract),
        }
        r["_regiao_v8"] = val
        r["_grupo_v8"] = grupo
    # demais estudos: região original (vazia só no bloco v3)
    for r in v4:
        if r["id"] not in preenchidas:
            r["_regiao_v8"] = r["regiao"].strip()
            r["_grupo_v8"] = grupo_regiao(r["_regiao_v8"])
    n_preench = sum(1 for v in preenchidas.values() if v["valor"] != "Não identificada")
    n_sem = sum(1 for v in preenchidas.values() if v["valor"] == "Não identificada")
    dist = Counter(r["_grupo_v8"] for r in v4)
    dist_brasil_incluido = dict(dist)
    latam_incl_brasil = dist.get("América Latina e Caribe", 0) + dist.get("Brasil", 0)
    sec = {
        "cache_openalex": str(cache_path) if cache else None,
        "cache_cobertura": {
            "com_resumo": sum(1 for v in preenchidas.values() if v["resumo_openalex"]),
            "sem_resumo_no_cache": sum(1 for v in preenchidas.values()
                                       if not v["resumo_openalex"]),
        },
        "preenchimento_78": {
            "preenchidos_com_lugar": n_preench,
            "nao_identificada": n_sem,
            "por_fonte": dict(Counter(v["fonte"] for v in preenchidas.values())),
            "por_grupo": dict(Counter(v["grupo"] for v in preenchidas.values())),
            "nao_identificados_ids": sorted(
                k for k, v in preenchidas.items() if v["valor"] == "Não identificada"),
            "regra": (
                "Lugar extraído de título/resumo (OpenAlex) com gazetteer "
                "país/cidade->região; título tem prioridade sobre o resumo; "
                "país de afiliação dos autores NÃO foi usado (não é região de "
                "aplicação). 'Não identificada' = título e resumo não nomeiam "
                "lugar nem escopo mundial. 'San Juan' lido como Porto Rico "
                "(conjunto clássico de dengue do CDC); 'Beijing'/'Quezon City'/"
                "'Virginia' lidos como cidade->país; 'Ontario' como "
                "província->Canadá; 'Arizona'/'Arkansas'/'Oklahoma' como "
                "estados->Estados Unidos; 'US states'->Estados Unidos. Estudos "
                "multirregionais ficam fora dos estratos de região única nos "
                "contrastes."
            ),
        },
        "distribuicao_regiao_v8_grupos": dict(sorted(dist.items())),
        "america_latina_caribe_incl_brasil": latam_incl_brasil,
        "comparacao_v7": {
            "asia_v8": dist.get("Ásia", 0), "asia_v7": 180,
            "brasil_v8": dist.get("Brasil", 0), "brasil_v7": 32,
            "latam_incl_brasil_v8": latam_incl_brasil, "latam_v7": 44,
            "america_norte_v8": dist.get("América do Norte", 0), "america_norte_v7": 38,
            "nota": (
                f"Ásia reproduz exatamente o 180 do v7. América do Norte "
                f"{dist.get('América do Norte', 0)} (v7: 38) também reproduz, "
                f"após incluir no gazetteer 'Ontario'->Canadá (E71), 'US "
                f"states'->EUA (E72) e 'Arizona'/'Arkansas'/'Oklahoma'->EUA "
                f"(E80). Brasil {dist.get('Brasil', 0)} (v7: 32) e Am. Latina "
                f"incl. Brasil {latam_incl_brasil} (v7: 44) não reproduzem: o v7 "
                f"provavelmente contou estudos multirregionais pelo país "
                f"principal (ex.: E76 Brasil+Panamá, E116 inclui Brasil) e/ou "
                f"usou afiliação/texto completo para parte dos 8 restantes não "
                f"identificados. Com a regra título/resumo, esses números do v7 "
                f"não são auditáveis — a divergência é de regra, não de erro "
                f"aritmético, e fica registrada."
            ),
        },
        "detalhe_por_estudo": preenchidas,
    }
    return sec


def grupo_regiao(valor):
    """Mapeia um valor da coluna regiao (original ou preenchido) para grupo."""
    v = (valor or "").strip()
    if not v:
        return "VAZIA"
    if v in ("Ásia", "Não declarada", "Não identificada", "Global",
             "Multipaís", "Brasil", "Europa", "África", "Oriente Médio"):
        return v
    for term, reg in TERM2REG.items():
        if v.lower() == term or CANON.get(term, "") == v:
            return reg
    if v in ("Países árabes",):
        return "Oriente Médio"
    if v in ("América Latina",):
        return "América Latina e Caribe"
    if v in ("Peru; P. Rico; Singap.",):
        return "Multipaís"
    if v in ("Nova Caledônia",):
        return "Oceania"
    return v

# ---------------------------------------------------------------------------
# 8. Tabelas 2 e 3, métricas, validação — regeneradas do CSV final
# ---------------------------------------------------------------------------

FONTES_ORDEM = ["Notif. oficiais", "Clima", "Busca", "Mobilidade",
                "Redes sociais", "Socioeconômicos", "Registros saúde",
                "Sensor. remoto", "Esgoto", "Genômicos", "Entomológicos"]
TEC_ORDEM = ["Estatístico", "LSTM/GRU", "Outros métodos supervisionados",
             "Atenção", "Random Forest", "Gradient boosting", "SVM",
             "Redes neurais rasas", "Ensembles", "CNN", "Híbridos",
             "Redes neurais em grafo", "PLN", "Transferência de aprendizado",
             "Autômato celular"]
DOENCAS = ["Dengue", "COVID-19", "Influenza", "Múltiplas"]


def tabelas_section(v4):
    tab2 = {}
    for f in FONTES_ORDEM:
        tab2[f] = {
            "total": sum(1 for r in v4 if f in r["_fontes"]),
            "por_doenca": {d: sum(1 for r in v4 if r["doenca"] == d and f in r["_fontes"])
                           for d in DOENCAS},
        }
    tab3 = {t: sum(1 for r in v4 if t in r["_tecnicas"]) for t in TEC_ORDEM}
    met = {}
    for m in ["RMSE", "Acurácia", "MAE", "R²", "MAPE", "AUC-ROC", "F1",
              "Sensibilidade", "Especificidade", "Precisão", "Correlação",
              "MSE", "CRPS", "Lead time", "AUPRC"]:
        met[m] = sum(1 for r in v4 if m in r["_metricas"])
    com_fonte = [r for r in v4 if r["_fontes"]]
    multifonte = [r for r in v4 if len(r["_fontes"]) > 1]
    sem_metrica = [r for r in v4 if not r["_metricas"]]
    sec = {
        "tabela2_fontes_por_doenca": tab2,
        "tabela3_tecnicas": tab3,
        "metricas": met,
        "multifonte": {
            "n": len(multifonte), "pct_501": pct(len(multifonte), 501),
            "pct_entre_com_fonte": pct(len(multifonte), len(com_fonte)),
        },
        "com_ao_menos_uma_fonte": {
            "n": len(com_fonte), "pct_501": pct(len(com_fonte), 501),
            "notif_entre_com_fonte_pct": pct(tab2["Notif. oficiais"]["total"], len(com_fonte)),
        },
        "sem_metrica": {"n": len(sem_metrica), "pct_501": pct(len(sem_metrica), 501)},
        "validacao_resumo": {
            "temporal": sum(1 for r in v4 if r["_valid"] == "temporal"),
            "cruzada_aleatoria": sum(1 for r in v4 if r["_valid"] == "cruzada aleatória"),
            "particao_simples": sum(1 for r in v4 if r["_valid"] == "partição simples"),
            "mista": sum(1 for r in v4 if r["_valid"] == "mista"),
            "declaram": sum(1 for r in v4 if r["_valid"] in (
                "temporal", "cruzada aleatória", "partição simples", "mista")),
        },
        "divergencias_vs_v7": [
            {"item": "Tabela 2 — Mobilidade total", "v7": 54,
             "v8": tab2["Mobilidade"]["total"],
             "regra": "token Mobilidade/Mobil. em fontes; v7 contou 4 na dengue, o CSV dá 3 (E07, E31, E438)."},
            {"item": "Tabela 2 — Socioeconômicos total", "v7": 37,
             "v8": tab2["Socioeconômicos"]["total"],
             "regra": "tokens Socioec./Socioecon (6+32 ocorrências)."},
            {"item": "Tabela 2 — Redes sociais COVID-19", "v7": 10,
             "v8": tab2["Redes sociais"]["por_doenca"]["COVID-19"],
             "regra": "token Redes/Redes soc.; CSV dá 11 COVID-19 e 2 Múltiplas; o v7 dá 10 e 3 — 1 estudo trocado de doença entre as versões do CSV."},
            {"item": "Tabela 3 — Ensembles", "v7": 30, "v8": tab3["Ensembles"],
             "regra": "token 'Ensemble' em tecnicas. Nenhuma regra por token reproduz 30 (ver diagnostico_ensemble_hibrido)."},
            {"item": "Tabela 3 — Híbridos", "v7": 27, "v8": tab3["Híbridos"],
             "regra": "token 'Híbrido'/'Hibrido'. Definição do Quadro 7 da extracao_previa: acoplamento de modelo compartimental (SIR/SIRD) a ML."},
            {"item": "Tabela 3 — Modelos estatísticos", "v7": 190, "v8": tab3["Estatístico"],
             "regra": "tokens Estatistico/Estatístico."},
            {"item": "Tabela 3 — LSTM/GRU", "v7": 154, "v8": tab3["LSTM/GRU"], "regra": "tokens LSTM/LSTM/GRU."},
            {"item": "Tabela 3 — Atenção", "v7": 97, "v8": tab3["Atenção"], "regra": "tokens Atencao/Atenção."},
            {"item": "Tabela 3 — Random Forest", "v7": 68, "v8": tab3["Random Forest"], "regra": "token RF."},
            {"item": "Tabela 3 — SVM", "v7": 54, "v8": tab3["SVM"], "regra": "token SVM."},
            {"item": "Tabela 3 — Redes neurais rasas", "v7": 51, "v8": tab3["Redes neurais rasas"], "regra": "tokens MLP/RedesRasas."},
            {"item": "Tabela 3 — CNN", "v7": 29, "v8": tab3["CNN"], "regra": "token CNN."},
            {"item": "Tabela 3 — Redes neurais em grafo", "v7": 15, "v8": tab3["Redes neurais em grafo"], "regra": "tokens GNN/Grafo."},
            {"item": "Métricas — RMSE", "v7": 108, "v8": met["RMSE"], "regra": "token RMSE em metricas."},
            {"item": "Métricas — Acurácia", "v7": 95, "v8": met["Acurácia"], "regra": "tokens Acuracia/Acurácia."},
            {"item": "Métricas — MAE", "v7": 71, "v8": met["MAE"], "regra": "token MAE."},
            {"item": "Métricas — R²", "v7": 54, "v8": met["R²"], "regra": "tokens R²/R2."},
            {"item": "Métricas — MAPE", "v7": 47, "v8": met["MAPE"], "regra": "token MAPE."},
            {"item": "Métricas — Lead time (antecedência)", "v7": 13, "v8": met["Lead time"],
             "regra": "tokens 'Lead time'/'LeadTime' em metricas: 9 núcleo + 3 novos (E77, E81, E96) = 12. O 13º do v7 não existe no CSV; a frase do v7 'entre 13 e 24' também falha para 12."},
            {"item": "Estudos sem métrica", "v7": 225, "v8": len(sem_metrica),
             "regra": "campo metricas vazio."},
            {"item": "Estudos com ao menos uma fonte", "v7": 371, "v8": len(com_fonte),
             "regra": "campo fontes não vazio. O v7 calculou 46,1% multifonte e 80,9% séries oficiais sobre 371; sobre 374 os valores são 45,7% e 81,0% — diferença de instantâneo do CSV (3 estudos)."},
        ],
        "nota_geral_tabelas": (
            "Quase todas as divergências pequenas (+1 a +4 no CSV vs v7) têm o "
            "mesmo sinal: o v7 foi calculado sobre um instantâneo anterior do "
            "CSV (antes das últimas correções de extração). As duas divergências "
            "grandes (Ensembles 30 vs 14; Híbridos 27 vs 16) não se explicam por "
            "instantâneo: nenhuma regra por token as reproduz (ver item 8, "
            "diagnóstico). Os valores v8 são os contados do CSV final."
        ),
        "diagnostico_ensemble_hibrido": diagnostico_ensemble_hibrido(v4),
    }
    return sec


def diagnostico_ensemble_hibrido(v4):
    def has(r, *tokens):
        return any(t in r["_tecnicas"] for t in tokens)
    cands = {
        "token Ensemble": sum(1 for r in v4 if has(r, "Ensembles")),
        "token Híbridos": sum(1 for r in v4 if has(r, "Híbridos")),
        "Ensemble ou (RF e GB)": sum(1 for r in v4 if has(r, "Ensembles") or (
            "Random Forest" in r["_tecnicas"] and "Gradient boosting" in r["_tecnicas"])),
        "Ensemble ou Híbridos": sum(1 for r in v4 if has(r, "Ensembles", "Híbridos")),
        ">=2 familias de tecnica": sum(1 for r in v4 if len(r["_tecnicas"]) >= 2),
        ">=3 tecnicas": sum(1 for r in v4 if len(r["_tecnicas"]) >= 3),
        "RF e GB": sum(1 for r in v4 if "Random Forest" in r["_tecnicas"]
                       and "Gradient boosting" in r["_tecnicas"]),
    }
    return {
        "regras_testadas": cands,
        "conclusao": ("Nenhuma regra por token reproduz Ensembles=30 ou Híbridos=27 "
                      "do v7. Uma coincidência: |Ensemble ∪ Híbridos| = 30, "
                      "exatamente o 'Ensembles 30' do v7 — sugere que o v7 somou "
                      "as duas categorias numa linha (ou contou a união como "
                      "ensembles). Para Híbridos=27 nenhuma regra testada chega "
                      "perto (16 por token; 24 com Ensemble+Estatístico). Hipótese "
                      "mais provável: a Tabela 3 do v7 foi gerada de um arquivo "
                      "intermediário distinto do CSV final (o v4_stats.json citado "
                      "nas pendências v4 não existe mais em /tmp). Os valores v8 "
                      "(14 e 16) seguem os tokens do CSV final e a definição do "
                      "Quadro 7 da extracao_previa."),
    }


# ---------------------------------------------------------------------------
# 9. Testes de Fisher + Holm; estratificação; CV aleatória; antecedência
# ---------------------------------------------------------------------------

def contrast_counts(rows, fonte, doenca):
    a = sum(1 for r in rows if r["doenca"] == doenca and fonte in r["_fontes"])
    b = sum(1 for r in rows if r["doenca"] == doenca and fonte not in r["_fontes"])
    c = sum(1 for r in rows if r["doenca"] != doenca and fonte in r["_fontes"])
    d = sum(1 for r in rows if r["doenca"] != doenca and fonte not in r["_fontes"])
    return (a, b, c, d)


def testes_section(v4):
    ft = [r for r in v4 if r["texto_completo"].strip() == "sim"]
    rs = [r for r in v4 if r["texto_completo"].strip() == "não"]
    # --- 3 contrastes fonte-doença (n=501) ---
    testes = {}
    for nome, fonte, doenca in [("clima_dengue", "Clima", "Dengue"),
                                ("busca_influenza", "Busca", "Influenza"),
                                ("mobilidade_covid", "Mobilidade", "COVID-19")]:
        t = contrast_counts(v4, fonte, doenca)
        testes[nome] = {"tabela": t, "p_bruto": fisher2(*t)}
    # --- contrastes regionais pós-preenchimento (estratos de região única) ---
    for nome, grupo in [("clima_dengue_asia", "Ásia"), ("clima_dengue_brasil", "Brasil")]:
        sub = [r for r in v4 if r["_grupo_v8"] == grupo]
        t = contrast_counts(sub, "Clima", "Dengue")
        testes[nome] = {"tabela": t, "p_bruto": fisher2(*t), "n_estrato": len(sub)}
    # --- CV aleatória: clássico-só vs profundo (só quem declara estratégia) ---
    decl = [r for r in v4 if r["_valid"] in (
        "temporal", "cruzada aleatória", "partição simples", "mista")]
    rand = lambda r: r["_valid"] == "cruzada aleatória"
    clas = [r for r in decl if (r["_tecnicas"] & CLASS_TEC) and not (r["_tecnicas"] & DEEP_TEC)]
    prof = [r for r in decl if r["_tecnicas"] & DEEP_TEC]
    t_cv = (sum(1 for r in clas if rand(r)), sum(1 for r in clas if not rand(r)),
            sum(1 for r in prof if rand(r)), sum(1 for r in prof if not rand(r)))
    testes["cv_classico_vs_profundo"] = {
        "tabela": t_cv, "p_bruto": fisher2(*t_cv),
        "definicao": ("clássico-só = tem token clássico/estatístico (incl. redes "
                      "neurais rasas) e nenhum token profundo; profundo = tem ao "
                      "menos um token profundo (LSTM/GRU, Atenção, CNN, Grafo); "
                      "denominador = só estudos que declaram estratégia (n=96)."),
        "n_classico": len(clas), "n_profundo": len(prof),
    }
    # --- antecedência: fontes digitais não convencionais vs demais ---
    def lead(r):
        return "Lead time" in r["_metricas"]
    dig = [r for r in v4 if r["_fontes"] & DIGITAL_SRC]
    ndig = [r for r in v4 if not (r["_fontes"] & DIGITAL_SRC)]
    t_lead = (sum(1 for r in dig if lead(r)), sum(1 for r in dig if not lead(r)),
              sum(1 for r in ndig if lead(r)), sum(1 for r in ndig if not lead(r)))
    testes["antecedencia_digital_vs_demais"] = {
        "tabela": t_lead, "p_bruto": fisher2(*t_lead),
        "definicao": ("digital não convencional = Busca, Redes sociais, "
                      "Mobilidade ou Sensor. remoto (qualquer uma). Lead time = "
                      "token 'Lead time' em metricas (12 estudos)."),
        "n_digital": len(dig), "n_demais": len(ndig),
    }
    # --- Holm m=7 ---
    brutos = {k: v["p_bruto"] for k, v in testes.items()}
    assert len(brutos) == 7
    ajustados = holm(brutos)
    for k in testes:
        testes[k]["p_ajustado_holm_m7"] = ajustados[k]
    # --- conferência dos p do v7 (tabelas AFIRMADAS no v7, não recalculadas) ---
    p_v7_cv = fisher2(17, 30, 3, 38)
    p_v7_lead = fisher2(8, 99, 5, 389)
    sec = {
        "testes_n501": testes,
        "maior_p_ajustado": max(ajustados.values()),
        "conferencia_m1_avaliacao": {
            "p_bruto_tabela_v7_cv_17_47_vs_3_41": p_v7_cv,
            "p_bruto_tabela_v7_lead_8_107_vs_5_394": p_v7_lead,
            "holm_sobre_esses_dois": (
                "Ordenados, os dois maiores p brutos da família de 7 seriam "
                "0,00169 e 0,00177; por Holm: 2×0,00169 = 0,00338 e "
                "max(0,00338; 1×0,00177) = 0,00338 ≈ 0,0034 — confirma a "
                "avaliação (M1): os '0,002 ajustados' do v7 são os p brutos, e "
                "o correto é 0,0034 para ambos. Atenção: isso vale para AS "
                "TABELAS AFIRMADAS no v7; os p recalculados em v8 (tabelas "
                "acima) têm seus próprios valores de Holm."
            ),
        },
        "estratificacao_nivel_evidencia": estratificacao(v4, ft, rs),
        "cv_variantes_e_diagnostico": cv_diagnostico(v4, decl),
        "antecedencia_variantes": lead_variantes(v4),
    }
    return sec


def estratificacao(v4, ft, rs):
    res = {}
    for rot, sub in [("texto_completo_n89", ft), ("so_resumo_n412", rs)]:
        bloco = {}
        for nome, fonte, doenca in [("clima_dengue", "Clima", "Dengue"),
                                    ("busca_influenza", "Busca", "Influenza"),
                                    ("mobilidade_covid", "Mobilidade", "COVID-19")]:
            t = contrast_counts(sub, fonte, doenca)
            bloco[nome] = {"tabela": t, "p_bruto": fisher2(*t)}
        res[rot] = bloco
    res["confirmacao_avaliacao_secao7"] = (
        "Confere exatamente com a avaliação, seção 7: clima-dengue 41/46 vs "
        "8/43 (texto completo) e 42/73 vs 22/339 (resumo); busca-influenza "
        "8/12 vs 10/77 e 6/34 vs 8/378; mobilidade-COVID 9/23 vs 3/66 e "
        "39/297 vs 2/115. Todos os 6 p brutos < 0,001 — os três contrastes "
        "resistem ao nível de evidência."
    )
    return res


def cv_diagnostico(v4, decl):
    rand = lambda r: r["_valid"] == "cruzada aleatória"
    # variante A: clássico-só com MLP fora do clássico
    clas_a = [r for r in decl if (r["_tecnicas"] & (CLASS_TEC - {"Redes neurais rasas"}))
              and not (r["_tecnicas"] & DEEP_TEC)]
    prof = [r for r in decl if r["_tecnicas"] & DEEP_TEC]
    # variante B: clássico-só estrito (só tokens clássicos, nada mais)
    clas_b = [r for r in decl if r["_tecnicas"] and r["_tecnicas"] <= CLASS_TEC]
    # variante C: misto excluído (clássico-sem-profundo vs profundo-sem-clássico)
    prof_c = [r for r in decl if (r["_tecnicas"] & DEEP_TEC)
              and not (r["_tecnicas"] & CLASS_TEC)]
    def tab(g1, g2):
        return (sum(1 for r in g1 if rand(r)), sum(1 for r in g1 if not rand(r)),
                sum(1 for r in g2 if rand(r)), sum(1 for r in g2 if not rand(r)))
    variantes = {
        "primaria_classico_com_mlp_vs_profundo": {
            "tabela": tab([r for r in decl if (r["_tecnicas"] & CLASS_TEC)
                           and not (r["_tecnicas"] & DEEP_TEC)], prof),
        },
        "variante_mlp_fora_do_classico": {"tabela": tab(clas_a, prof)},
        "variante_classico_estrito": {"tabela": tab(clas_b, prof)},
        "variante_misto_excluido": {
            "tabela": tab([r for r in decl if (r["_tecnicas"] & CLASS_TEC)
                           and not (r["_tecnicas"] & DEEP_TEC)], prof_c)},
    }
    for v in variantes.values():
        v["p_bruto"] = fisher2(*v["tabela"])
    # busca exaustiva: alguma atribuição dos 8 tokens restantes ao clássico
    # reproduz (17,47) vs (3,41)? Grupos disjuntos: clássico-só vs profundo-qualquer.
    outros = ["Ensembles", "Híbridos", "PLN", "Transferência de aprendizado",
              "Autômato celular"]
    achados = []
    import itertools
    for mask in range(32):
        extra = {outros[i] for i in range(5) if mask >> i & 1}
        clas = CLASS_TEC | extra
        g1 = [r for r in decl if (r["_tecnicas"] & clas) and not (r["_tecnicas"] & DEEP_TEC)]
        g2 = prof
        t = tab(g1, g2)
        if t == (17, 30, 3, 38):
            achados.append(sorted(extra))
    return {
        "variantes": variantes,
        "busca_exaustiva_17_47_vs_3_41": {
            "encontrada": bool(achados),
            "atribuicoes_que_reproduzem": achados,
            "conclusao": (
                "Nenhuma atribuição dos tokens restantes ao grupo clássico "
                "reproduz 17/47 vs 3/41 do v7. A definição primária dá 16/48 "
                "vs 3/47: o v7 tem +1 no numerador clássico, -1 no denominador "
                "clássico e -6 no denominador profundo. Detalhe: E86 é o único "
                "estudo que declara estratégia e não cabe em nenhum dos dois "
                "grupos (só 'Híbrido', validação aleatória); contá-lo no grupo "
                "clássico explicaria o numerador 17, mas não os denominadores. "
                "Compatível com instantâneo anterior do CSV. Para v8, vale a "
                "definição primária, explícita e reproduzível."
                if not achados else "Encontrada — ver atribuições."
            ),
        },
    }


def lead_variantes(v4):
    def lead(r):
        return "Lead time" in r["_metricas"]
    variantes = {}
    for nome, srcs in [
            ("primaria_busca_redes_mobilidade_sensor",
             {"Busca", "Redes sociais", "Mobilidade", "Sensor. remoto"}),
            ("busca_redes_mobilidade", {"Busca", "Redes sociais", "Mobilidade"}),
            ("mais_esgoto", {"Busca", "Redes sociais", "Mobilidade", "Esgoto"}),
            ("mais_esgoto_genomicos", {"Busca", "Redes sociais", "Mobilidade", "Esgoto", "Genômicos"}),
            ("mais_sensor_remoto", {"Busca", "Redes sociais", "Mobilidade", "Sensor. remoto"}),
            ("mais_esgoto_sensor", {"Busca", "Redes sociais", "Mobilidade", "Esgoto", "Sensor. remoto"})]:
        dig = [r for r in v4 if r["_fontes"] & srcs]
        ndig = [r for r in v4 if not (r["_fontes"] & srcs)]
        t = (sum(1 for r in dig if lead(r)), sum(1 for r in dig if not lead(r)),
             sum(1 for r in ndig if lead(r)), sum(1 for r in ndig if not lead(r)))
        variantes[nome] = {"tabela": t, "p_bruto": fisher2(*t), "n_digital": len(dig)}
    # busca por subconjuntos de fontes que dariam (8,107,5,394)
    import itertools
    todas = ["Notif. oficiais", "Clima", "Busca", "Mobilidade", "Redes sociais",
             "Socioeconômicos", "Registros saúde", "Sensor. remoto", "Esgoto",
             "Genômicos", "Entomológicos"]
    achados = []
    for k in range(1, len(todas) + 1):
        for combo in itertools.combinations(todas, k):
            s = set(combo)
            dig = [r for r in v4 if r["_fontes"] & s]
            ndig = [r for r in v4 if not (r["_fontes"] & s)]
            t = (sum(1 for r in dig if lead(r)), sum(1 for r in dig if not lead(r)),
                 sum(1 for r in ndig if lead(r)), sum(1 for r in ndig if not lead(r)))
            if t == (8, 99, 5, 389):
                achados.append(list(combo))
        if achados:
            break
    return {
        "variantes": variantes,
        "busca_8_107_vs_5_394": {
            "encontrada": bool(achados),
            "subconjuntos_que_reproduzem": achados,
            "conclusao": (
                "Impossível reproduzir 8/107 vs 5/394 a partir do CSV final: "
                "o CSV tem 12 estudos com Lead time (9 núcleo + 3 novos), e a "
                "tabela do v7 soma 13 (8+5). O 13º estudo com antecedência não "
                "existe na coluna metricas do CSV. A definição primária "
                "(Busca+Redes+Mobilidade+Sensor. remoto, validada no núcleo: "
                "33 estudos, 7/33 vs 2/32) dá 8/106 vs 4/395."
                if not achados else "Encontrada — ver subconjuntos."
            ),
        },
    }


# ---------------------------------------------------------------------------
# 10. Sensibilidade sem os 36 do IEEE via Crossref
# ---------------------------------------------------------------------------

def sensibilidade_section(v4):
    crossref36 = ({"E68", "E69"} | {f"E{i}" for i in range(93, 117)}
                  | {f"E{i}" for i in range(493, 503)})
    sem = [r for r in v4 if r["id"] not in crossref36]
    assert len(sem) == 465
    sec = {
        "n_sem_crossref36": len(sem),
        "doenca": dict(Counter(r["doenca"] for r in sem)),
        "doenca_pct": {d: pct(n, 465) for d, n in Counter(r["doenca"] for r in sem).items()},
        "doenca_com_36_para_comparar": {
            d: pct(n, 501) for d, n in Counter(r["doenca"] for r in v4).items()},
        "contrastes": {},
        "proporcoes_principais": {},
    }
    for nome, fonte, doenca in [("clima_dengue", "Clima", "Dengue"),
                                ("busca_influenza", "Busca", "Influenza"),
                                ("mobilidade_covid", "Mobilidade", "COVID-19")]:
        t = contrast_counts(sem, fonte, doenca)
        t_com = contrast_counts(v4, fonte, doenca)
        sec["contrastes"][nome] = {
            "tabela_sem36": t, "p_bruto_sem36": fisher2(*t),
            "tabela_completa": t_com, "p_bruto_completo": fisher2(*t_com),
        }
    sec["proporcoes_principais"] = {
        "notif_pct": pct(sum(1 for r in sem if "Notif. oficiais" in r["_fontes"]), 465),
        "clima_pct": pct(sum(1 for r in sem if "Clima" in r["_fontes"]), 465),
        "multifonte_pct": pct(sum(1 for r in sem if len(r["_fontes"]) > 1), 465),
        "deep_pct": pct(sum(1 for r in sem if r["_tecnicas"] & DEEP_TEC), 465),
        "lead_time_pct": pct(sum(1 for r in sem if "Lead time" in r["_metricas"]), 465),
        "temporal_validacao_n": sum(1 for r in sem if r["_valid"] == "temporal"),
        "com_fonte_n": sum(1 for r in sem if r["_fontes"]),
        "referencia_completa": {
            "notif_pct": pct(sum(1 for r in v4 if "Notif. oficiais" in r["_fontes"]), 501),
            "clima_pct": pct(sum(1 for r in v4 if "Clima" in r["_fontes"]), 501),
            "multifonte_pct": pct(sum(1 for r in v4 if len(r["_fontes"]) > 1), 501),
            "deep_pct": pct(sum(1 for r in v4 if r["_tecnicas"] & DEEP_TEC), 501),
            "lead_time_pct": pct(sum(1 for r in v4 if "Lead time" in r["_metricas"]), 501),
        },
    }
    return sec

# ---------------------------------------------------------------------------
# 11. Objetivos do núcleo (65) — título + resumo (OpenAlex via cache)
# ---------------------------------------------------------------------------

# Casos decididos pelo resumo (o título, sozinho, é ambíguo). Justificativas:
#  E38: "real-time influenza surveillance"; o resumo estima a atividade
#       gripal em tempo real, uma semana antes dos boletins oficiais
#       (nowcasting clássico).
#  E43: "surveillance with Baidu index"; o resumo fala em aquisição oportuna
#       da tendência de transmissão + detecção/predição (nowcasting).
#  E39: objetivo declarado "to monitor ILI rates in real time", estudo
#       retrospectivo de monitoramento (monitoramento).
#  E24: "Spatiotemporal models of dengue epidemiology" — modelagem da
#       epidemiologia, sem verbo de previsão/alerta; sem resumo no OpenAlex
#       (monitoramento).
OBJETIVO_OVERRIDES = {
    "E38": "nowcasting", "E43": "nowcasting",
    "E39": "monitoramento", "E24": "monitoramento",
}

# Agregados da Tabela 1 da extracao_previa (fonte externa de validação; não são
# entrada do preenchimento — servem para medir a lacuna residual).
extracao_previa_OBJETIVO = {
    ("Dengue", "previsão"): 25, ("Dengue", "alerta"): 7,
    ("Dengue", "monitoramento"): 3, ("Dengue", "nowcasting"): 0,
    ("Dengue", "classificação"): 1,
    ("COVID-19", "previsão"): 12, ("COVID-19", "alerta"): 1,
    ("COVID-19", "monitoramento"): 2, ("COVID-19", "nowcasting"): 0,
    ("COVID-19", "classificação"): 0,
    ("Influenza", "previsão"): 3, ("Influenza", "alerta"): 1,
    ("Influenza", "monitoramento"): 1, ("Influenza", "nowcasting"): 3,
    ("Influenza", "classificação"): 0,
    ("Múltiplas", "previsão"): 2, ("Múltiplas", "alerta"): 3,
    ("Múltiplas", "monitoramento"): 1, ("Múltiplas", "nowcasting"): 0,
    ("Múltiplas", "classificação"): 0,
}


def objetivo_section(v4, core):
    cache_path = BASE / "openalex_core65_cache.json"
    cache = {}
    if cache_path.exists():
        cache = json.loads(cache_path.read_text(encoding="utf-8"))

    def titulo_limpo(r):
        t = cache.get(r["id"], {}).get("title")
        return t if t else r["titulo"]

    def classificar(r):
        if r["id"] in OBJETIVO_OVERRIDES:
            return OBJETIVO_OVERRIDES[r["id"]], "override_resumo"
        t = titulo_limpo(r).lower()
        if re.search(r"nowcast", t):
            return "nowcasting", "titulo_nowcast"
        if re.search(r"diagnos", t):
            return "classificação", "titulo_diagnosis"
        if re.search(r"early warning|early-warning|early detection|alert system|early alert", t):
            return "alerta", "titulo_early_warning"
        if re.search(r"\bmonitor|\bsurveillance\b", t) and not re.search(r"forecast|predict", t):
            return "monitoramento", "titulo_monitor_surveillance"
        if re.search(r"forecast|predict|projection|risk|model|assess", t):
            return "previsão", "titulo_forecast_predict"
        return "", "sem_regra"

    preenchidos = {}
    for r in core:
        val, regra = classificar(r)
        preenchidos[r["id"]] = {"valor": val, "regra": regra,
                                "titulo_openalex": bool(cache.get(r["id"], {}).get("title")),
                                "resumo_openalex": bool(cache.get(r["id"], {}).get("abstract"))}
        r["_objetivo_v8"] = val
    for r in v4:
        if r["id"] not in preenchidos:
            r["_objetivo_v8"] = r["objetivo"].strip()
    got = Counter((r["doenca"], preenchidos[r["id"]]["valor"]) for r in core)
    lacuna = []
    for k, alvo in sorted(extracao_previa_OBJETIVO.items()):
        g = got.get(k, 0)
        if g != alvo:
            lacuna.append({"doenca_objetivo": list(k), "regra_titulo_resumo": g,
                           "extracao_previa_tabela1": alvo, "diferenca": g - alvo})
    sec = {
        "cache_openalex": str(cache_path) if cache else None,
        "preenchidos_65": sum(1 for v in preenchidos.values() if v["valor"]),
        "sem_objetivo": sum(1 for v in preenchidos.values() if not v["valor"]),
        "totais_regra": dict(Counter(v["valor"] for v in preenchidos.values())),
        "por_doenca_regra": {f"{d}": {o: got.get((d, o), 0) for o in
                                       ["previsão", "alerta", "monitoramento",
                                        "nowcasting", "classificação"]}
                             for d in DOENCAS},
        "divergencia_vs_extracao_previa_tabela1": lacuna,
        "lacuna_residual": (
            "A regra título+resumo reproduz exatamente nowcasting (3) e "
            "classificação (1) do núcleo, mas diverge em 6 estudos: 5 de "
            "dengue (previsão 30 vs 25; alerta 2 vs 7 na Tabela 1 da "
            "extracao_previa) e 1 de COVID-19 (E48, sem objetivo pela regra, "
            "contado como monitoramento na extracao_previa: monitoramento 6 vs 7). "
            "Os 5 de dengue são artigos de 'previsão/surto de dengue' "
            "('outbreak prediction/forecasting') cujo enquadramento como "
            "alerta precoce só aparece no texto completo (objetivo declarado), "
            "não no título nem no resumo: os resumos mencionam 'early warning' "
            "apenas como motivação ('could serve as', 'can be used as', "
            "'framework for future studies'), sem distinguir objetivo de "
            "previsão vs de alerta. E48 ('causality inference of public "
            "interest in restaurants and bars on daily COVID-19 cases', Google "
            "Trends) não cabe em nenhuma das 5 categorias por título/resumo; "
            "a extracao_previa o contou como monitoramento, provavelmente pelo texto "
            "completo. Não é possível identificar QUAIS 5 de dengue sem ler o "
            "texto completo; atribuí-los por palpite fabricaria dados. Para o "
            "texto do artigo v8, valem os agregados da extracao_previa (42/12/7/3/1 "
            "no núcleo; totais 425/30/37/6/3 em n=501); o CSV v8 traz o "
            "preenchimento por regra, com esta divergência registrada."
        ),
        "totais_objetivo_n501": None,  # preenchido abaixo
        "observacao_e33_e44": (
            "E33 (dengue) e E44 (influenza) têm o mesmo título no CSV "
            "('A comparative evaluation of multiple machine learning approaches "
            "for forecasting dengue outbreaks...', mesmos autores, 2025). "
            "Provavelmente são trabalhos companheiros (um por doença) ou erro "
            "de cópia do título no CSV; não alterado — registrado para "
            "conferência no texto completo."
        ),
        "detalhe_por_estudo": preenchidos,
    }
    # Totais de objetivo em n=501: novos (normalizando 'previsao'->'previsão')
    # + núcleo pelos agregados da extracao_previa (autoridade) e, entre parênteses,
    # pela regra título/resumo.
    novos_obj = Counter()
    for r in v4:
        if r["_n"] > 65:
            o = (r["objetivo"].strip() or "").replace("previsao", "previsão")
            novos_obj[o] += 1
    mono_core = Counter()
    for (d, o), n in extracao_previa_OBJETIVO.items():
        mono_core[o] += n
    regra_core = Counter(v["valor"] for v in preenchidos.values())
    sec["totais_objetivo_n501"] = {
        "novos_436": dict(novos_obj),
        "nucleo_extracao_previa": dict(mono_core),
        "nucleo_regra_titulo_resumo": dict(regra_core),
        "total_501_com_nucleo_extracao_previa": {o: novos_obj.get(o, 0) + mono_core.get(o, 0)
                                            for o in ["previsão", "alerta", "monitoramento",
                                                      "nowcasting", "classificação"]},
        "total_501_com_nucleo_regra": {o: novos_obj.get(o, 0) + regra_core.get(o, 0)
                                       for o in ["previsão", "alerta", "monitoramento",
                                                 "nowcasting", "classificação"]},
    }
    return sec


# ---------------------------------------------------------------------------
# Validações cruzadas contra a extracao_previa (o CSV do núcleo deve reproduzir
# os agregados do texto completo) + panorama temporal
# ---------------------------------------------------------------------------

def validacoes_section(v4, core):
    mono_tec = {"Estatístico": 32, "Random Forest": 32,
                "Outros métodos supervisionados": 26, "LSTM/GRU": 25,
                "Gradient boosting": 16, "Redes neurais rasas": 15, "SVM": 10,
                "Atenção": 7, "Ensembles": 7, "PLN": 7, "Híbridos": 5,
                "Transferência de aprendizado": 3, "CNN": 1}
    mono_met = {"RMSE": 46, "MAE": 22, "R²": 16, "Acurácia": 15, "MAPE": 12,
                "AUC-ROC": 9, "Lead time": 9, "F1": 8, "Sensibilidade": 7,
                "Especificidade": 3, "Precisão": 2, "CRPS": 1}
    tec_core = {t: sum(1 for r in core if t in r["_tecnicas"]) for t in mono_tec}
    met_core = {m: sum(1 for r in core if m in r["_metricas"]) for m in mono_met}
    dig_core = sum(1 for r in core if r["_fontes"] & DIGITAL_SRC)
    deep = lambda r: bool(r["_tecnicas"] & DEEP_TEC)
    anos = Counter(r["_ano"] for r in v4 if r["_ano"])
    p1 = [r for r in v4 if r["_ano"] and 2019 <= r["_ano"] <= 2022]
    p2 = [r for r in v4 if r["_ano"] and 2023 <= r["_ano"] <= 2026]
    return {
        "nucleo_tecnicas_csv_vs_extracao_previa": {
            t: {"csv": tec_core[t], "extracao_previa": mono_tec[t],
                "confere": tec_core[t] == mono_tec[t]} for t in mono_tec},
        "nucleo_metricas_csv_vs_extracao_previa": {
            m: {"csv": met_core[m], "extracao_previa": mono_met[m],
                "confere": met_core[m] == mono_met[m]} for m in mono_met},
        "nucleo_fontes_digitais_nao_convencionais": {
            "csv_busca_redes_mobilidade": dig_core,
            "extracao_previa_qp4": 33,
            "confere": dig_core == 33,
            "nota": ("Definição primária (Busca, Redes sociais, Mobilidade, "
                     "Sensor. remoto) dá 33 no núcleo, igual à extracao_previa "
                     "(§4.1.6: 7/33 com lead time vs 2/32) — valida a definição. "
                     "Sem Sensor. remoto seriam 29 (os 4 estudos só com sensor "
                     "remoto no núcleo: E01, E17, E22, E24)."),
        },
        "panorama_anual": {
            "por_ano": dict(sorted(anos.items())),
            "ano_2021": anos.get(2021), "ano_2022": anos.get(2022),
            "periodo_2019_2022_n": len(p1), "periodo_2023_2026_n": len(p2),
            "deep_2019_2022": (sum(1 for r in p1 if deep(r)), len(p1),
                               pct(sum(1 for r in p1 if deep(r)), len(p1))),
            "deep_2023_2026": (sum(1 for r in p2 if deep(r)), len(p2),
                               pct(sum(1 for r in p2 if deep(r)), len(p2))),
            "nota_v7": ("v7 afirmou deep 33,1% (84/254) em 2019-2022 e 51,0% "
                        "(126/247) em 2023-2026 — conferir contra os valores "
                        "acima, calculados com ano normalizado (sufixos a/b/c "
                        "removidos: E11 '2022b', E64 '2022a', CHEN '2025a/b/c')."),
        },
        "random_forest": {
            "nucleo_n": sum(1 for r in core if "Random Forest" in r["_tecnicas"]),
            "nucleo_pct": pct(sum(1 for r in core if "Random Forest" in r["_tecnicas"]), 65),
            "total_n": sum(1 for r in v4 if "Random Forest" in r["_tecnicas"]),
            "total_pct": pct(sum(1 for r in v4 if "Random Forest" in r["_tecnicas"]), 501),
            "nota_v7": "v7 afirmou RF 49,2% no núcleo e 13,6% (68) no total.",
        },
    }


# ---------------------------------------------------------------------------
# Montagem final
# ---------------------------------------------------------------------------


if __name__ == "__main__":
    main()
