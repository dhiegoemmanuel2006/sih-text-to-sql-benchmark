"""Gera metadados enriquecidos: descricao oficial, descricao de negocio e exemplos reais."""

import json, pathlib, sqlite3

RAIZ = pathlib.Path(__file__).resolve().parent.parent
BANCO = RAIZ / "dados" / "sih_go" / "sih_go.db"
DIC = json.loads((RAIZ / "prompts" / "dicionario_colunas_sih.json").read_text(encoding="utf-8"))
SAIDA = RAIZ / "prompts" / "metadados_colunas_sih.json"

NEGOCIO = {
 "uf_zi": "Codigo IBGE de 6 digitos do municipio gestor da AIH (nao e a sigla da UF). Municipios de Goias comecam com 52.",
 "ano_cmpt": "Ano de competencia, ou seja, o ano de processamento da AIH pelo gestor. Nao e a data da internacao.",
 "mes_cmpt": "Mes de competencia, com dois digitos: '01' a '12'.",
 "munic_res": "Codigo IBGE de 6 digitos do municipio onde o paciente mora. Use este campo para perguntas sobre residencia.",
 "munic_mov": "Codigo IBGE de 6 digitos do municipio onde fica o estabelecimento que internou. Use para perguntas sobre local de atendimento.",
 "cnes": "Codigo do estabelecimento de saude no cadastro nacional (7 digitos). Liga a AIH ao hospital.",
 "n_aih": "Numero da Autorizacao de Internacao Hospitalar, identificador do registro de internacao.",
 "diag_princ": "Codigo CID-10 do diagnostico principal, com 4 caracteres (letra e 3 digitos). Liga a tabela cid10.codigo.",
 "diag_secun": "Codigo CID-10 do diagnostico secundario.",
 "cid_morte": "Codigo CID-10 da causa do obito, quando houve obito.",
 "proc_rea": "Codigo SIGTAP do procedimento efetivamente realizado, 10 digitos. Liga a tabela procedimento.codigo.",
 "proc_solic": "Codigo SIGTAP do procedimento solicitado, que pode diferir do realizado.",
 "dias_perm": "Quantidade de dias de permanencia na internacao. Zero em internacoes de mesmo dia.",
 "qt_diarias": "Quantidade de diarias cobradas na AIH.",
 "morte": "Indicador de obito: 1 quando o paciente morreu na internacao, 0 caso contrario.",
 "val_tot": "Valor total aprovado da AIH em reais. Soma servicos hospitalares, profissionais, UTI e materiais. E o valor de pagamento, nao o custo real.",
 "val_sh": "Valor dos servicos hospitalares da AIH em reais: diarias, taxas e materiais.",
 "val_sp": "Valor dos servicos profissionais da AIH em reais: honorarios medicos.",
 "val_uti": "Valor cobrado de UTI na AIH em reais.",
 "marca_uti": "Tipo de UTI utilizada. '00' significa que nao houve UTI.",
 "uti_mes_to": "Quantidade de dias de UTI no mes.",
 "idade": "Idade do paciente, na unidade indicada por cod_idade.",
 "cod_idade": "Unidade da idade. '4' significa anos e e o valor da maioria dos registros; '2', '3' e '5' sao unidades menores (dias, meses). Perguntas por faixa etaria devem filtrar cod_idade = '4'.",
 "sexo": "Sexo do paciente codificado: '1' masculino, '3' feminino, '4' ignorado.",
 "raca_cor": "Raca ou cor declarada, conforme codificacao do IBGE.",
 "complex": "Complexidade do procedimento: '02' media e '03' alta.",
 "car_int": "Carater da internacao: eletiva ou urgencia.",
 "financ": "Tipo de financiamento do procedimento.",
 "gestao": "Tipo de gestao do estabelecimento.",
 "espec": "Especialidade do leito onde o paciente ficou internado.",
 "ident": "Identificacao do tipo da AIH.",
 "nasc": "Data de nascimento do paciente no formato aaaammdd.",
 "dt_inter": "Data da internacao no formato aaaammdd.",
 "dt_saida": "Data de saida ou alta no formato aaaammdd.",
 "cid_notif": "CID de notificacao compulsoria, quando aplicavel.",
 "instru": "Grau de instrucao do paciente.",
 "ut": "nao usado",
}

con = sqlite3.connect(BANCO)
saida = {"fonte": "IT_SIHSUS_1603.pdf (DATASUS) + amostragem do banco SIH Goias 2020-2026",
         "tabelas": {}}

for tabela, cols in DIC.items():
    if not isinstance(cols, dict):
        continue
    entrada = {}
    for col, desc_oficial in cols.items():
        item = {"tipo": "text", "descricao": desc_oficial}
        if col in NEGOCIO and tabela == "internacao":
            item["negocio"] = NEGOCIO[col]
        if tabela == "internacao":
            try:
                amostras = [str(r[0]) for r in con.execute(
                    f"SELECT {col} FROM internacao WHERE {col} IS NOT NULL GROUP BY {col} "
                    f"ORDER BY count(*) DESC LIMIT 3")]
                item["exemplos"] = amostras
            except Exception:
                item["exemplos"] = []
        entrada[col] = item
    saida["tabelas"][tabela] = entrada

con.close()
SAIDA.write_text(json.dumps(saida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print("metadados:", SAIDA, f"{SAIDA.stat().st_size/1024:.0f} KB")
