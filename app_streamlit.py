import io
import re
import zipfile
import streamlit as st

st.set_page_config(
    page_title="PaperOrchestra - Preparador de Projeto de Pesquisa",
    page_icon="🎓",
    layout="wide"
)

# Inicializa estado da sessão para armazenar referências
if "referencias" not in st.session_state:
    st.session_state.referencias = []


def limpar_latex_bib(texto: str) -> str:
    if not texto:
        return ""
    texto = re.sub(r"[{}]", "", texto)
    texto = re.sub(r"\s+", " ", texto).strip()
    return texto


def parse_bibtex(conteudo: str) -> list[dict]:
    resultados = []
    entradas = re.split(r"\n(?=@\w+\s*\{)", conteudo.strip())

    for entrada in entradas:
        entrada = entrada.strip()
        if not entrada.startswith("@"):
            continue

        header_match = re.match(r"@\w+\s*\{\s*([^,]+)\s*,", entrada)
        if not header_match:
            continue
        chave = header_match.group(1).strip()

        campos = {}
        pos = header_match.end()
        while pos < len(entrada):
            campo_match = re.search(r"(\w+)\s*=\s*", entrada[pos:])
            if not campo_match:
                break
            nome_campo = campo_match.group(1).lower()
            val_start = pos + campo_match.end()

            if val_start >= len(entrada):
                break

            delimitador = entrada[val_start]
            if delimitador == "{":
                nivel = 0
                i = val_start
                while i < len(entrada):
                    if entrada[i] == "{":
                        nivel += 1
                    elif entrada[i] == "}":
                        nivel -= 1
                        if nivel == 0:
                            break
                    i += 1
                valor = entrada[val_start + 1:i]
                pos = i + 1
            elif delimitador == '"':
                i = val_start + 1
                while i < len(entrada):
                    if entrada[i] == '"' and entrada[i - 1] != "\\":
                        break
                    i += 1
                valor = entrada[val_start + 1:i]
                pos = i + 1
            else:
                fim_match = re.search(r"[,}\n]", entrada[val_start:])
                fim = val_start + fim_match.start() if fim_match else len(entrada)
                valor = entrada[val_start:fim]
                pos = fim + 1

            campos[nome_campo] = limpar_latex_bib(valor)

        autor = campos.get("author", "Autor desconhecido")
        ano = campos.get("year", "s.d.")
        titulo = campos.get("title", "Sem título")
        venue = campos.get("journal") or campos.get("booktitle") or campos.get("publisher") or ""
        volume = campos.get("volume", "")
        numero = campos.get("number", "")
        paginas = campos.get("pages", "")
        doi = campos.get("doi", "")
        abstract = campos.get("abstract", "")

        partes_ref = [f"{autor} ({ano}). {titulo}."]
        if venue:
            detalhe_pub = venue
            if volume:
                detalhe_pub += f", v. {volume}"
            if numero:
                detalhe_pub += f", n. {numero}"
            if paginas:
                detalhe_pub += f", p. {paginas}"
            partes_ref.append(detalhe_pub + ".")
        if doi:
            partes_ref.append(f"DOI: {doi}")

        resultados.append({
            "chave": chave,
            "ref": " ".join(partes_ref),
            "resumo": abstract
        })

    return resultados


def parse_ris(conteudo: str) -> list[dict]:
    resultados = []
    registros = re.split(r"\nER\s*-\s*", conteudo)

    for reg in registros:
        linhas = reg.strip().splitlines()
        if not linhas:
            continue

        autores = []
        titulo = ""
        ano = ""
        venue = ""
        volume = ""
        numero = ""
        paginas_ini = ""
        paginas_fim = ""
        doi = ""
        abstract = ""
        tag_atual = None

        for linha in linhas:
            m = re.match(r"^([A-Z0-9]{2})\s*-\s*(.*)$", linha)
            if m:
                tag_atual, val = m.group(1), m.group(2).strip()
                if tag_atual in ("AU", "A1"):
                    autores.append(val)
                elif tag_atual in ("TI", "T1"):
                    titulo = val
                elif tag_atual in ("PY", "Y1", "DA"):
                    ano_m = re.search(r"\d{4}", val)
                    if ano_m:
                        ano = ano_m.group(0)
                elif tag_atual in ("JO", "JF", "T2", "BT"):
                    if not venue:
                        venue = val
                elif tag_atual == "VL":
                    volume = val
                elif tag_atual == "IS":
                    numero = val
                elif tag_atual == "SP":
                    paginas_ini = val
                elif tag_atual == "EP":
                    paginas_fim = val
                elif tag_atual == "DO":
                    doi = val
                elif tag_atual in ("AB", "N2"):
                    abstract = val
            elif tag_atual in ("AB", "N2") and linha.strip():
                abstract += " " + linha.strip()

        if not titulo and not autores:
            continue

        primeiro_sobrenome = autores[0].split(",")[0].strip() if autores else "Ref"
        primeiro_sobrenome = re.sub(r"[^a-zA-Z0-9]", "", primeiro_sobrenome)
        chave = f"{primeiro_sobrenome}{ano or 'SD'}"

        autor_str = "; ".join(autores) if autores else "Autor desconhecido"
        partes_ref = [f"{autor_str} ({ano or 's.d.'}). {titulo}."]
        if venue:
            detalhe = venue
            if volume:
                detalhe += f", v. {volume}"
            if numero:
                detalhe += f", n. {numero}"
            if paginas_ini:
                p_str = f"{paginas_ini}-{paginas_fim}" if paginas_fim else paginas_ini
                detalhe += f", p. {p_str}"
            partes_ref.append(detalhe + ".")
        if doi:
            partes_ref.append(f"DOI: {doi}")

        resultados.append({
            "chave": chave,
            "ref": " ".join(partes_ref),
            "resumo": abstract.strip()
        })

    return resultados


# Cabeçalho da página
st.title("🎓 PaperOrchestra — Preparador de Projeto de Pesquisa")
st.markdown(
    "Preencha as três etapas abaixo para estruturar os arquivos base do seu projeto "
    "(`escopo_projeto.md`, `desenho_metodologico.md` e `banco_citacoes.txt`)."
)

col_id1, col_id2 = st.columns(2)
with col_id1:
    nome_aluno = st.text_input("Seu Nome Completo:", placeholder="Ex: Maria da Silva")
with col_id2:
    nome_pasta = st.text_input("Nome do Projeto (sem espaços):", value="meu_projeto_pesquisa")

tab1, tab2, tab3, tab4 = st.tabs([
    "1️⃣ Escopo do Projeto",
    "2️⃣ Desenho Metodológico",
    "3️⃣ Banco de Citações (Mendeley)",
    "4️⃣ Revisar e Baixar (.zip)"
])

# --- ABA 1: ESCOPO ---
with tab1:
    st.subheader("Identificação e Problema de Pesquisa")
    titulo = st.text_input("Título Provisório:")
    c1, c2 = st.columns(2)
    with c1:
        edital = st.text_input("Linha de Pesquisa / Programa / Edital Alvo:")
    with c2:
        duracao = st.text_input("Duração Prevista:", placeholder="Ex: 12 meses / 24 meses")

    contexto = st.text_area(
        "Contexto Geral e Estado Atual da Literatura:",
        height=110,
        placeholder="O que já se sabe sobre o tema e qual a relevância científica/social?"
    )
    lacuna = st.text_area(
        "A Lacuna (Gap) e Pergunta Norteadora:",
        height=110,
        placeholder="O que ainda não foi respondido pelos estudos anteriores e qual é a sua pergunta central?"
    )
    hipoteses = st.text_area(
        "Hipóteses (H1, H2...):",
        height=90,
        placeholder="Ex: H1: Espera-se que..."
    )
    obj_geral = st.text_area(
        "Objetivo Geral:",
        height=70,
        placeholder="Verbo no infinitivo + o que será investigado + população + contexto"
    )
    obj_esp = st.text_area(
        "Objetivos Específicos (um por linha):",
        height=110,
        placeholder="1. Caracterizar...\n2. Avaliar...\n3. Verificar a associação..."
    )
    impactos = st.text_area(
        "Impactos Científicos, Sociais e Produtos Previstos:",
        height=90,
        placeholder="Ex: Artigos científicos, dissertação/tese, recomendações práticas..."
    )

# --- ABA 2: MÉTODO ---
with tab2:
    st.subheader("Arquitetura Metodológica e Viabilidade")
    c_m1, c_m2 = st.columns(2)
    with c_m1:
        delineamento = st.text_input(
            "Tipo de Estudo e Diretriz Metodológica:",
            placeholder="Ex: Observacional transversal (STROBE) / Revisão Sistemática (PRISMA)"
        )
    with c_m2:
        local = st.text_input("Local e Contexto da Pesquisa:")

    amostra = st.text_area(
        "População, Cálculo Amostral e Critérios de Inclusão/Exclusão:",
        height=120
    )
    instrumentos = st.text_area(
        "Variáveis e Instrumentos de Coleta (Nome, sigla, papel no modelo, nº de itens e validade):",
        height=140
    )
    coleta_etica = st.text_area(
        "Procedimentos de Coleta e Aspectos Éticos (CEP / Resoluções / TCLE):",
        height=100
    )
    analise = st.text_area(
        "Plano de Análise de Dados (Softwares, pacotes R/Python e testes estatísticos por objetivo):",
        height=120
    )
    cronograma = st.text_area(
        "Cronograma Resumido, Infraestrutura Existente e Orçamento:",
        height=120
    )

# --- ABA 3: CITAÇÕES ---
with tab3:
    st.subheader("Importação Automática do Mendeley")
    st.info(
        "No Mendeley, selecione os artigos da sua pasta, clique em **Export** e salve como "
        "**BibTeX (.bib)** ou **RIS (.ris)**. Depois envie o arquivo abaixo."
    )

    arquivos_mendeley = st.file_uploader(
        "Envie um ou mais arquivos (.bib ou .ris):",
        type=["bib", "ris"],
        accept_multiple_files=True
    )

    if arquivos_mendeley and st.button("📥 Processar Arquivos Enviados"):
        chaves_existentes = {r["chave"] for r in st.session_state.referencias}
        total_novas = 0

        for arq in arquivos_mendeley:
            conteudo = arq.read().decode("utf-8", errors="replace")
            novas = parse_bibtex(conteudo) if arq.name.lower().endswith(".bib") else parse_ris(conteudo)

            for item in novas:
                chave_base = item["chave"]
                chave_unica = chave_base
                contador = 2
                while chave_unica in chaves_existentes:
                    chave_unica = f"{chave_base}_{contador}"
                    contador += 1
                item["chave"] = chave_unica
                chaves_existentes.add(chave_unica)
                st.session_state.referencias.append(item)
                total_novas += 1

        st.success(f"{total_novas} referência(s) importada(s) com sucesso!")

    with st.expander("➕ Adicionar referência manualmente"):
        m_chave = st.text_input("Chave da Citação (ex: Silva2024):")
        m_ref = st.text_input("Referência Completa:")
        m_resumo = st.text_area("Abstract / Dados-Chave:", height=90)
        if st.button("Adicionar à Lista"):
            if m_chave and m_ref:
                st.session_state.referencias.append({
                    "chave": m_chave.strip(),
                    "ref": m_ref.strip(),
                    "resumo": m_resumo.strip()
                })
                st.success("Referência adicionada!")
            else:
                st.warning("Preencha pelo menos a Chave e a Referência Completa.")

    st.divider()
    col_l1, col_l2 = st.columns([4, 1])
    with col_l1:
        st.markdown(f"**Referências Carregadas ({len(st.session_state.referencias)}):**")
    with col_l2:
        if st.button("🗑️ Limpar Lista"):
            st.session_state.referencias = []
            st.rerun()

    for idx, r in enumerate(st.session_state.referencias):
        status_abs = "✅ Com abstract" if r["resumo"] else "⚠️ Sem abstract"
        with st.expander(f"[{r['chave']}] ({status_abs}) — {r['ref'][:90]}..."):
            st.write(f"**Referência:** {r['ref']}")
            st.write(f"**Abstract:** {r['resumo'] or 'Não disponível'}")

# --- ABA 4: GERAR E BAIXAR ---
with tab4:
    st.subheader("Conferência e Download dos Arquivos")

    escopo_md = f"""# Escopo do Projeto de Pesquisa

## 1. Identificação Preliminar
- **Pesquisador(a) / Discente:** {nome_aluno.strip()}
- **Título Provisório:** {titulo.strip()}
- **Linha de Pesquisa / Edital Alvo:** {edital.strip()}
- **Duração Prevista:** {duracao.strip()}

## 2. Problema de Pesquisa e Lacuna
- **Contexto e Estado Atual:** {contexto.strip()}
- **Lacuna (Gap) e Pergunta Norteadora:** {lacuna.strip()}

## 3. Hipóteses
{hipoteses.strip()}

## 4. Objetivos
- **Objetivo Geral:** {obj_geral.strip()}
- **Objetivos Específicos:**
{obj_esp.strip()}

## 5. Impactos e Resultados Esperados
{impactos.strip()}
"""

    metodo_md = f"""# Desenho Metodológico e Viabilidade

## 1. Delineamento e Local do Estudo
- **Tipo de Estudo e Diretriz:** {delineamento.strip()}
- **Local e Contexto:** {local.strip()}

## 2. População, Amostra e Elegibilidade
{amostra.strip()}

## 3. Variáveis e Instrumentos de Coleta
{instrumentos.strip()}

## 4. Procedimentos de Coleta e Aspectos Éticos
{coleta_etica.strip()}

## 5. Plano de Análise de Dados
{analise.strip()}

## 6. Cronograma, Infraestrutura e Orçamento
{cronograma.strip()}
"""

    citacoes_txt = ""
    for idx, item in enumerate(st.session_state.referencias, 1):
        resumo_texto = item["resumo"] if item["resumo"] else "[Abstract não disponível no arquivo exportado]"
        citacoes_txt += f"""=== REFERÊNCIA {idx} ===
Chave: {item['chave']}
Referência Completa: {item['ref']}
Resumo / Dados-Chave Extraídos: {resumo_texto}

"""

    pasta_limpa = re.sub(r"[^a-zA-Z0-9_-]", "_", nome_pasta.strip() or "projeto_pesquisa")

    # Cria o ZIP em memória
    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{pasta_limpa}/escopo_projeto.md", escopo_md)
        zf.writestr(f"{pasta_limpa}/desenho_metodologico.md", metodo_md)
        zf.writestr(f"{pasta_limpa}/banco_citacoes.txt", citacoes_txt)

    st.download_button(
        label="📦 Baixar Pacote Completo do Projeto (.zip)",
        data=zip_buffer.getvalue(),
        file_name=f"{pasta_limpa}.zip",
        mime="application/zip",
        type="primary"
    )

    with st.expander("Pré-visualizar arquivos gerados"):
        st.markdown("### `escopo_projeto.md`")
        st.code(escopo_md, language="markdown")
        st.markdown("### `desenho_metodologico.md`")
        st.code(metodo_md, language="markdown")
        st.markdown("### `banco_citacoes.txt`")
        st.code(citacoes_txt or "Nenhuma referência adicionada ainda.", language="text")