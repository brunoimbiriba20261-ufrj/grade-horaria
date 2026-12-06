"""Tela do gerador de grade horária. Rodar com:  streamlit run app.py

O Streamlit roda este arquivo inteiro, de cima para baixo, toda vez que o usuário
clica em alguma coisa. Por isso o que precisa "sobreviver" entre um clique e outro
(a grade gerada, por exemplo) fica guardado em st.session_state, um dicionário
que o próprio Streamlit mantém.
"""
import random

import pandas as pd
import plotly.express as px
import streamlit as st

from grade import (COLUNAS_INDISP, COLUNAS_SALAS, COLUNAS_TURMAS, DIAS_PADRAO, FAIXAS_PADRAO, Alocacao,
                   BuscaExata, Problema, SimulatedAnnealing, carregar_indisponiveis, carregar_salas,
                   carregar_turmas, checar_viabilidade, exemplo_indisponiveis, exemplo_salas,
                   exemplo_turmas, grade_para_dataframe, instancia_aleatoria, pares_comparados,
                   verificar_grade)

st.set_page_config(page_title="Grade Horária Sem Conflitos", page_icon="📅", layout="wide")


# =====================================================================
# Funções de apoio da tela
# =====================================================================
def trocar_dados(turmas, salas, indisp):
    """Troca as tabelas de dados e apaga a grade antiga (ela não vale para os dados novos)."""
    estado["turmas_base"] = turmas
    estado["salas_base"] = salas
    estado["indisp_base"] = indisp
    # Mudar a versão muda a "key" dos editores, e isso faz o Streamlit recriá-los com os dados novos.
    estado["versao_dados"] = estado["versao_dados"] + 1
    estado["resultado"] = None
    estado["manual"] = None


def sem_repetir(lista):
    """Devolve a lista sem itens repetidos, em ordem alfabética."""
    resposta = []
    for item in lista:
        if item not in resposta:
            resposta.append(item)
    resposta.sort()
    return resposta


def escolher_visao(problema, chave):
    """Caixas para escolher que parte da grade ver. Devolve (modo, alvo).

    'chave' diferencia as caixas de cada aba (o Streamlit não aceita duas caixas iguais).
    """
    c1, c2 = st.columns([1, 2])
    modo = c1.selectbox("Ver a grade", ["de um curso", "de um professor", "de uma sala", "tudo"],
                        key="modo_" + chave)
    alvo = None
    if modo == "de um curso":
        grupos = []
        for t in problema.turmas:
            grupos.append(t.grupo)
        alvo = c2.selectbox("Curso", sem_repetir(grupos), key="alvo_curso_" + chave)
    elif modo == "de um professor":
        professores = []
        for t in problema.turmas:
            professores.append(t.professor)
        alvo = c2.selectbox("Professor", sem_repetir(professores), key="alvo_prof_" + chave)
    elif modo == "de uma sala":
        nomes = []
        for s in problema.salas:
            nomes.append(s.nome)
        alvo = c2.selectbox("Sala", nomes, key="alvo_sala_" + chave)
    return modo, alvo


def aparece_no_filtro(a, modo, alvo):
    """Diz se a alocação 'a' deve aparecer na visão escolhida."""
    if modo == "de um curso":
        return a.turma.grupo == alvo
    if modo == "de um professor":
        return a.turma.professor == alvo
    if modo == "de uma sala":
        return a.sala.nome == alvo
    return True   # modo "tudo"


def tabela_da_grade(problema, grade, conflitos, modo="tudo", alvo=None, compacto=False):
    """Monta a grade como tabela pandas: uma linha por faixa de horário, uma coluna por dia.

    Aulas em conflito ganham um ⚠ no texto; depois a função cor_da_celula pinta essas células.
    """
    # Dicionário: (dia, faixa) -> lista de textos das aulas naquele horário.
    textos = {}
    for i in range(len(grade)):
        a = grade[i]
        if aparece_no_filtro(a, modo, alvo):
            if compacto:
                texto = a.turma.codigo
            else:
                texto = f"{a.turma.codigo} · {a.sala.nome}"
            if i in conflitos:
                texto = "⚠ " + texto
            if (a.dia, a.faixa) not in textos:
                textos[(a.dia, a.faixa)] = []
            textos[(a.dia, a.faixa)].append(texto)

    linhas = []
    for faixa in problema.faixas:
        linha = {}
        for dia in problema.dias:
            if (dia, faixa) in textos:
                linha[dia] = " | ".join(textos[(dia, faixa)])
            elif (modo == "de um professor" and alvo in problema.indisponiveis
                  and (dia, faixa) in problema.indisponiveis[alvo]):
                linha[dia] = "🚫 não pode"
            else:
                linha[dia] = ""
        linhas.append(linha)
    return pd.DataFrame(linhas, index=problema.faixas)


def cor_da_celula(valor):
    """Estilo (CSS) de uma célula da grade: vermelho se tem conflito, cinza se o professor não pode."""
    if "⚠" in valor:
        return "background-color: #ffd6d6; color: #a00000; font-weight: bold"
    if "🚫" in valor:
        return "background-color: #eeeeee; color: #777777"
    return ""


def mostrar_grade(tabela):
    """Mostra a tabela da grade com as células coloridas por cor_da_celula."""
    st.dataframe(tabela.style.map(cor_da_celula), width="stretch")


# =====================================================================
# Estado inicial (só na primeira vez que a página abre)
# =====================================================================
estado = st.session_state
if "turmas_base" not in estado:
    estado["turmas_base"] = exemplo_turmas()
    estado["salas_base"] = exemplo_salas()
    estado["indisp_base"] = exemplo_indisponiveis()
    estado["versao_dados"] = 0
    estado["resultado"] = None
    estado["manual"] = None
    estado["exata"] = None
    estado["bateria"] = None


# =====================================================================
# Barra lateral: de onde vêm os dados e parâmetros do algoritmo
# =====================================================================
with st.sidebar:
    st.header("📥 Dados")
    fonte = st.radio("De onde vêm as turmas?",
                     ["Exemplo (3º período da Poli)", "Dados aleatórios", "Minhas planilhas (CSV)"])
    if fonte == "Exemplo (3º período da Poli)":
        if st.button("Carregar exemplo"):
            trocar_dados(exemplo_turmas(), exemplo_salas(), exemplo_indisponiveis())
    elif fonte == "Dados aleatórios":
        n_grupos = st.number_input("cursos", 1, 12, 5)
        n_disc = st.number_input("disciplinas", 1, 12, 6)
        n_salas = st.number_input("salas comuns", 1, 15, 3)
        semente_dados = st.number_input("semente dos dados", 0, 9999, 7)
        if st.button("Sortear dados"):
            turmas_sorteadas, salas_sorteadas = instancia_aleatoria(n_grupos, n_disc, n_salas, semente_dados)
            trocar_dados(turmas_sorteadas, salas_sorteadas, pd.DataFrame(columns=COLUNAS_INDISP))
    else:
        st.caption("Colunas: " + ", ".join(COLUNAS_TURMAS))
        arquivo_turmas = st.file_uploader("turmas.csv", type="csv")
        st.caption("Colunas: " + ", ".join(COLUNAS_SALAS))
        arquivo_salas = st.file_uploader("salas.csv", type="csv")
        arquivo_indisp = st.file_uploader("indisponibilidades.csv (opcional)", type="csv")
        if arquivo_turmas is not None and arquivo_salas is not None and st.button("Usar estas planilhas"):
            try:
                if arquivo_indisp is not None:
                    indisp_lida = pd.read_csv(arquivo_indisp)
                else:
                    indisp_lida = pd.DataFrame(columns=COLUNAS_INDISP)
                trocar_dados(pd.read_csv(arquivo_turmas), pd.read_csv(arquivo_salas), indisp_lida)
            except Exception as erro:   # arquivo que nem é CSV direito
                st.error(f"Não consegui ler o arquivo: {erro}")
        st.download_button("Baixar modelo de turmas.csv", exemplo_turmas().to_csv(index=False), "turmas.csv")
        st.download_button("Baixar modelo de salas.csv", exemplo_salas().to_csv(index=False), "salas.csv")

    st.header("🗓️ Semana")
    dias = st.multiselect("Dias", ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb"], DIAS_PADRAO)
    faixas_texto = st.text_input("Faixas de horário (separadas por vírgula)", ", ".join(FAIXAS_PADRAO))
    faixas = []
    for pedaco in faixas_texto.split(","):
        if pedaco.strip() != "":
            faixas.append(pedaco.strip())

    st.header("⚙️ Algoritmo")
    iteracoes = st.selectbox("Máximo de iterações", [1000, 5000, 20000, 50000, 100000], index=2)
    semente = st.number_input("Semente (mesma semente = mesma grade)", 0, 99999, 42)
    temp_inicial = st.slider("Temperatura inicial", 1.0, 200.0, 30.0)
    chance_foco = st.slider("Chance de mexer numa aula em conflito", 0.0, 1.0, 0.8)
    chance_troca = st.slider("Chance de trocar horários entre duas aulas", 0.0, 1.0, 0.3)
    gerar = st.button("🔀 Gerar grade", type="primary")


# =====================================================================
# Topo e abas
# =====================================================================
st.title("📅 Grade horária sem conflitos")
st.markdown("Monta automaticamente os horários de um período da faculdade: **cada turma ganha sala e "
            "horário** sem que nenhum professor, sala ou aluno fique em dois lugares ao mesmo tempo.")
topo = st.container()   # reservado agora, preenchido depois que soubermos o resultado
abas = st.tabs(["🧩 O problema", "📋 Dados", "🗓️ Grade gerada", "✅ Prova de que está certa",
                "🔥 Como o algoritmo pensa", "🖐️ Mexa você mesmo"])

# Os editores vêm antes de tudo: assim a grade usa sempre a versão mais nova das tabelas.
with abas[1]:
    st.caption("Edite as tabelas direto aqui (dá para adicionar e apagar linhas) e clique em "
               "**Gerar grade** de novo.")
    esquerda, direita = st.columns([3, 2])
    versao = str(estado["versao_dados"])
    with esquerda:
        st.markdown("**Turmas**")
        turmas_df = st.data_editor(estado["turmas_base"], num_rows="dynamic", hide_index=True,
                                   key="editor_turmas_" + versao)
    with direita:
        st.markdown("**Salas**")
        salas_df = st.data_editor(estado["salas_base"], num_rows="dynamic", hide_index=True,
                                  key="editor_salas_" + versao)
        st.markdown("**Horários em que o professor não pode** (faixa `*` = o dia todo)")
        indisp_df = st.data_editor(estado["indisp_base"], num_rows="dynamic", hide_index=True,
                                   key="editor_indisp_" + versao)

# Monta o Problema a partir das tabelas. Se a planilha tiver erro, guardamos a mensagem.
erro_dados = None
problema = None
try:
    problema = Problema(carregar_turmas(turmas_df), carregar_salas(salas_df), dias, faixas,
                        carregar_indisponiveis(indisp_df, faixas))
except ValueError as erro:
    erro_dados = str(erro)

if gerar and problema is not None:
    otimizador = SimulatedAnnealing(iteracoes=iteracoes, temp_inicial=temp_inicial, chance_foco=chance_foco,
                                    chance_troca=chance_troca, semente=int(semente))
    with st.spinner("Procurando uma grade sem conflitos..."):
        estado["resultado"] = otimizador.resolver(problema)
    estado["problema_do_resultado"] = problema
    # Cópia dos dados usados: serve para saber depois se o usuário mudou alguma coisa.
    estado["dados_usados"] = [turmas_df.copy(), salas_df.copy(), indisp_df.copy(), list(dias), list(faixas)]
    estado["manual"] = list(estado["resultado"].grade)
    estado["exata"] = None
    estado["bateria"] = None

res = estado["resultado"]
if res is not None and problema is not None:
    usados = estado["dados_usados"]
    mesmos_dados = (usados[0].equals(turmas_df) and usados[1].equals(salas_df)
                    and usados[2].equals(indisp_df) and usados[3] == dias and usados[4] == faixas)
    if mesmos_dados:
        # Usa o MESMO objeto Problema da grade: o fiscal compara as aulas pelo objeto.
        problema = estado["problema_do_resultado"]
    else:
        res = None   # os dados mudaram depois de gerar: a grade antiga não vale mais

with topo:
    if erro_dados is not None:
        st.error(f"Problema nos dados: {erro_dados}")
        st.stop()   # sem dados válidos não dá para mostrar o resto
    colunas = st.columns(5)
    colunas[0].metric("Turmas", len(problema.turmas))
    colunas[1].metric("Aulas por semana", len(problema.aulas))
    colunas[2].metric("Salas", len(problema.salas))
    colunas[3].metric("Horários", len(problema.horarios))
    colunas[4].metric("Grades possíveis", f"10^{problema.tamanho_espaco_busca():.0f}",
                      help="(salas × horários) elevado ao número de aulas")
    if res is None:
        st.info("👈 Ajuste os dados se quiser e clique em **Gerar grade**.")
    elif res.status == "valida":
        st.success(f"✅ Grade válida encontrada em {res.segundos:.2f} s ({res.passos} tentativas). "
                   f"Zero conflitos, conferido de forma independente na aba **Prova**.")
    else:
        st.error(f"❌ A melhor grade encontrada ainda tem {res.avaliacao.custo_duro} conflito(s). "
                 "Veja na aba **Prova** se o problema é impossível ou se vale rodar mais iterações.")


# =====================================================================
# Aba 1: o problema
# =====================================================================
with abas[0]:
    esquerda, direita = st.columns([3, 2])
    with esquerda:
        st.subheader("O que estamos resolvendo")
        st.markdown(f"""
Todo período a faculdade precisa decidir **quando** e **onde** acontece cada aula.
Parece simples, mas tudo depende de tudo: o professor de Cálculo dá aula para vários cursos, a única
sala de 60 lugares é disputada por todas as turmas grandes, e os laboratórios são poucos.

Neste exemplo são **{len(problema.aulas)} aulas por semana**, **{len(problema.salas)} salas** e
**{len(problema.horarios)} horários**. Cada aula pode ir para {len(problema.salas) * len(problema.horarios)}
lugares diferentes, então existem cerca de **10^{problema.tamanho_espaco_busca():.0f} grades possíveis**.
Um computador testando um bilhão de grades por segundo levaria muito mais que a idade do universo
(cerca de 10^26 nanossegundos) para testar todas. Por isso usamos um algoritmo esperto em vez de força bruta.
""")
        st.subheader("As regras")
        linhas = []
        for regra in problema.regras:
            if regra.dura:
                tipo = "obrigatória"
            else:
                tipo = "preferência"
            linhas.append({"Regra": regra.nome, "Tipo": tipo, "O que significa": regra.descricao})
        st.dataframe(pd.DataFrame(linhas), hide_index=True)
        st.markdown("""
**Custo de uma grade** = 100 × (violações de regras obrigatórias) + 1 × (violações de preferências).
O programa procura a grade de **menor custo**. Custo abaixo de 100 significa que todas as regras
obrigatórias foram cumpridas.
""")
    with direita:
        st.subheader("Como o código está organizado")
        st.code("""Turma, Sala, Aula, Alocacao    (os dados)

Regra                     classe mãe: analisar() -> NotImplementedError
├── ConflitoProfessor
├── ConflitoSala
├── ConflitoGrupo
├── MesmaTurmaMesmoDia
├── CapacidadeSala
├── TipoDeSala
├── IndisponibilidadeProfessor
└── DesperdicioDeSala     (preferência)

Problema                  turmas + salas + horários + regras
                          avaliar(grade) -> custo

Otimizador                classe mãe: resolver() -> NotImplementedError
├── SimulatedAnnealing    heurística rápida
└── BuscaExata            backtracking: prova se existe ou não""", language=None)
        st.caption("Cada regra filha escreve o seu próprio analisar(). O Problema chama "
                   "regra.analisar(grade) para todas, sem saber qual é qual (polimorfismo).")


# =====================================================================
# Aba 2: dados (os editores já foram desenhados lá em cima; aqui vêm os gráficos)
# =====================================================================
with abas[1]:
    esquerda, direita = st.columns([3, 2])
    with esquerda:
        st.markdown("**Cada turma cabe em alguma sala?** (compare as duas barras de cada turma)")
        linhas = []
        for t in problema.turmas:
            maior = 0   # maior sala do tipo que a turma precisa
            for s in problema.salas:
                if s.tipo == t.tipo_sala and s.capacidade > maior:
                    maior = s.capacidade
            linhas.append({"turma": t.codigo, "alunos": t.alunos, "maior sala do tipo certo": maior})
        grafico = px.bar(pd.DataFrame(linhas), x="turma", y=["alunos", "maior sala do tipo certo"],
                         barmode="group", labels={"value": "lugares", "variable": ""})
        st.plotly_chart(grafico)
    with direita:
        st.markdown("**Carga de cada professor** (aulas por semana × horários em que ele pode)")
        carga = {}
        for t in problema.turmas:
            carga[t.professor] = carga.get(t.professor, 0) + t.aulas_semana
        linhas = []
        for prof in carga:
            livres = len(problema.horarios) - len(problema.indisponiveis.get(prof, []))
            linhas.append({"professor": prof, "aulas por semana": carga[prof], "horários em que pode": livres})
        grafico = px.bar(pd.DataFrame(linhas), y="professor", x=["aulas por semana", "horários em que pode"],
                         orientation="h", barmode="group", labels={"value": "horários", "variable": ""})
        st.plotly_chart(grafico)


# =====================================================================
# Aba 3: a grade gerada
# =====================================================================
with abas[2]:
    if res is None:
        st.info("Gere uma grade primeiro (botão na barra lateral).")
    else:
        modo, alvo = escolher_visao(problema, "grade")
        mostrar_grade(tabela_da_grade(problema, res.grade, res.avaliacao.posicoes_duras, modo, alvo))
        st.caption("⚠ em vermelho = aula em conflito · 🚫 = horário em que o professor avisou que não pode.")

        st.subheader("Ocupação das salas")
        st.caption("Cada quadrado é uma sala num horário: % dos lugares ocupados (alunos ÷ capacidade).")
        rotulos = []
        for dia, faixa in problema.horarios:
            rotulos.append(f"{dia} {faixa}")
        nomes = []
        matriz = []   # uma linha por sala, uma coluna por horário
        for s in problema.salas:
            nomes.append(f"{s.nome} ({s.capacidade})")
            linha = []
            for dia, faixa in problema.horarios:
                linha.append(None)   # None = sala vazia nesse horário
            matriz.append(linha)
        for a in res.grade:
            i = problema.salas.index(a.sala)
            j = problema.horarios.index((a.dia, a.faixa))
            matriz[i][j] = round(100 * a.turma.alunos / a.sala.capacidade)
        grafico = px.imshow(matriz, x=rotulos, y=nomes, color_continuous_scale="Blues", zmin=0, zmax=110,
                            text_auto=True, aspect="auto", labels={"color": "% ocupada"})
        st.plotly_chart(grafico)

        tabela_csv = grade_para_dataframe(res.grade).sort_values(["grupo", "dia", "faixa"])
        st.download_button("⬇️ Baixar a grade em CSV", tabela_csv.to_csv(index=False).encode("utf-8-sig"),
                           "grade.csv")


# =====================================================================
# Aba 4: prova de que está certa
# =====================================================================
with abas[3]:
    st.markdown("""
O professor perguntou: **como garantir que a grade não tem conflitos?** Usamos verificações
independentes. Nenhuma depende de "confiar" no algoritmo.
""")
    st.subheader("1 · Antes de rodar: o problema tem solução?")
    st.caption("Condições necessárias. Se qualquer uma falha, está provado que é impossível, e o app diz o motivo.")
    for checagem in checar_viabilidade(problema):
        if checagem.passou:
            st.markdown(f"✅ **{checagem.titulo}**")
        else:
            st.markdown(f"❌ **{checagem.titulo}** — {checagem.detalhe}")

    if res is None:
        st.info("Gere uma grade para ver as outras verificações.")
    else:
        st.subheader("2 · Cada regra, antes e depois")
        aval_inicial = problema.avaliar(res.grade_inicial)
        linhas = []
        for k in range(len(problema.regras)):
            regra, n_inicial, posicoes = aval_inicial.por_regra[k]
            regra, n_final, posicoes = res.avaliacao.por_regra[k]
            nome = regra.nome
            if not regra.dura:
                nome = nome + " (preferência)"
            linhas.append({"regra": nome, "grade sorteada no início": n_inicial, "grade final": n_final})
        grafico = px.bar(pd.DataFrame(linhas), y="regra", x=["grade sorteada no início", "grade final"],
                         orientation="h", barmode="group", labels={"value": "violações", "variable": ""})
        st.plotly_chart(grafico)

        st.subheader("3 · Fiscal independente")
        problemas_achados = verificar_grade(problema, res.grade)
        st.markdown(f"Um segundo código, escrito **sem usar as classes de regra**, compara as aulas "
                    f"duas a duas: **{pares_comparados(res.grade)} pares** conferidos, além de capacidade, "
                    f"tipo de sala e disponibilidade de cada aula.")
        if len(problemas_achados) > 0:
            st.error(f"O fiscal encontrou {len(problemas_achados)} problema(s):")
            for texto in problemas_achados:
                st.markdown(f"- {texto}")
        else:
            st.success("O fiscal não encontrou nenhum problema. ✅")

        st.subheader("4 · Comparar com uma busca exata")
        st.markdown("O *simulated annealing* é rápido mas não prova nada quando falha. A **busca exata** "
                    "(backtracking) testa as opções de forma organizada: se ela termina sem achar nada, "
                    "está provado que não existe grade válida.")
        if st.button("Rodar busca exata"):
            with st.spinner("Buscando..."):
                estado["exata"] = BuscaExata().resolver(problema)
        exata = estado["exata"]
        if exata is not None:
            if exata.status == "valida":
                st.success(f"A busca exata também encontrou uma grade válida ({exata.passos} passos, "
                           f"{exata.segundos:.2f} s). Os dois métodos concordam.")
            elif exata.status == "impossivel":
                st.error("A busca exata PROVOU que não existe grade sem conflitos com esses dados.")
            else:
                st.warning(f"A busca exata parou no limite de {exata.passos} passos sem conclusão. "
                           "É exatamente por isso que usamos uma heurística em problemas grandes.")

        st.subheader("5 · Bateria de testes ao vivo")
        st.caption("O mesmo que os testes automáticos (pytest) fazem, só que aqui você vê rodando.")
        if st.button("Rodar bateria"):
            barra = st.progress(0.0)
            # Parte 1: 300 grades sorteadas. Regras e fiscal precisam dar o mesmo veredito.
            random.seed(0)
            n = 300
            concordou = 0
            for k in range(n):
                g = problema.grade_aleatoria()
                if problema.avaliar(g).valida == (verificar_grade(problema, g) == []):
                    concordou = concordou + 1
                barra.progress((k + 1) / (n + 12))
            # Parte 2: 12 problemas pequenos. Annealing e busca exata precisam concordar.
            nomes_status = {"valida": "válida", "com conflitos": "com conflitos",
                            "impossivel": "impossível", "inconclusivo": "inconclusivo"}
            comparacoes = []
            for s in range(12):
                t_df, s_df = instancia_aleatoria(3, 4, 2, s)
                p = Problema(carregar_turmas(t_df), carregar_salas(s_df), DIAS_PADRAO, FAIXAS_PADRAO)
                anneal = SimulatedAnnealing(semente=s, iteracoes=5000).resolver(p)
                busca = BuscaExata().resolver(p)
                if len(verificar_grade(p, anneal.grade)) == 0:
                    fiscal = "sim"
                else:
                    fiscal = "não"
                if (anneal.status == "valida") == (busca.status == "valida"):
                    concordam = "✅"
                else:
                    concordam = "❌"
                comparacoes.append({"instância": s, "annealing": nomes_status[anneal.status],
                                    "busca exata": nomes_status[busca.status],
                                    "fiscal aprova o annealing": fiscal, "concordam": concordam})
                barra.progress((n + s + 1) / (n + 12))
            estado["bateria"] = (concordou, n, comparacoes)
        if estado["bateria"] is not None:
            concordou, n, comparacoes = estado["bateria"]
            st.markdown(f"**{concordou}/{n}** grades sorteadas: as regras e o fiscal deram o mesmo veredito.")
            st.dataframe(pd.DataFrame(comparacoes), hide_index=True)


# =====================================================================
# Aba 5: como o algoritmo pensa
# =====================================================================
with abas[4]:
    st.markdown("""
**Simulated annealing (recozimento simulado)** imita um ferreiro esfriando metal devagar:

1. Começa com uma grade **sorteada**, cheia de conflitos.
2. A cada passo, pega **uma aula** (de preferência uma que está em conflito) e muda sala/horário,
   ou troca o horário dela com o de outra aula.
3. Se a grade melhorou, **aceita**. Se piorou, às vezes aceita mesmo assim: a chance é
   `exp(−piora / temperatura)`.
4. A temperatura **cai** a cada passo. No começo o algoritmo explora (aceita pioras para sair de becos);
   no fim só aceita melhoras.

Aceitar pioras parece estranho, mas evita que ele fique preso numa grade "quase boa" em que qualquer
mudança pequena estraga algo.
""")
    if res is None:
        st.info("Gere uma grade para ver o algoritmo trabalhando.")
    else:
        historico = pd.DataFrame(res.historico)
        st.markdown("**Custo ao longo das iterações** (100 por conflito obrigatório)")
        grafico = px.line(historico, x="iteracao", y=["custo_atual", "melhor_custo"],
                          labels={"value": "custo", "variable": "", "iteracao": "iteração"})
        st.plotly_chart(grafico)
        st.markdown("**Temperatura** (cai a cada passo)")
        grafico = px.line(historico, x="iteracao", y="temperatura", labels={"iteracao": "iteração"})
        st.plotly_chart(grafico)

        st.subheader("Assista a grade se arrumando")
        fotos = res.fotos
        if len(fotos) > 1:
            k = st.slider("Momento", 0, len(fotos) - 1, 0,
                          help="Cada posição é um momento em que a melhor grade melhorou.")
        else:
            k = 0
        iteracao, g, aval = fotos[k]
        st.markdown(f"Iteração **{iteracao}** · custo **{aval.custo}** · **{aval.custo_duro}** conflito(s) "
                    f"obrigatório(s) · aulas com ⚠ estão em conflito")
        mostrar_grade(tabela_da_grade(problema, g, aval.posicoes_duras, compacto=True))


# =====================================================================
# Aba 6: mexa você mesmo
# =====================================================================
with abas[5]:
    if res is None or estado["manual"] is None:
        st.info("Gere uma grade primeiro.")
    else:
        st.markdown("Mova uma aula para outro lugar e veja o fiscal reagir na hora. Serve para testar "
                    "o verificador e para fazer ajustes finos à mão.")
        manual = estado["manual"]
        rotulos = []
        for a in manual:
            rotulos.append(f"{a.turma.codigo} · aula {a.aula.numero} (hoje: {a.horario()}, {a.sala.nome})")
        nomes_salas = []
        for s in problema.salas:
            nomes_salas.append(s.nome)

        c1, c2, c3, c4 = st.columns([3, 1, 1, 1])
        escolhida = c1.selectbox("Aula", rotulos)
        k = rotulos.index(escolhida)
        atual = manual[k]
        dia = c2.selectbox("Dia", problema.dias, index=problema.dias.index(atual.dia))
        faixa = c3.selectbox("Faixa", problema.faixas, index=problema.faixas.index(atual.faixa))
        nome_sala = c4.selectbox("Sala", nomes_salas, index=nomes_salas.index(atual.sala.nome))

        b1, b2 = st.columns(2)
        if b1.button("Mover aula", type="primary"):
            sala = problema.salas[nomes_salas.index(nome_sala)]
            manual[k] = Alocacao(atual.aula, sala, dia, faixa)
            st.rerun()   # roda a página de novo para mostrar a grade atualizada
        if b2.button("Voltar à grade otimizada"):
            estado["manual"] = list(res.grade)
            st.rerun()

        aval = problema.avaliar(manual)
        problemas_achados = verificar_grade(problema, manual)
        if len(problemas_achados) > 0:
            st.error(f"{len(problemas_achados)} problema(s): " + " · ".join(problemas_achados))
        else:
            st.success("Sem conflitos. ✅")
        modo, alvo = escolher_visao(problema, "manual")
        mostrar_grade(tabela_da_grade(problema, manual, aval.posicoes_duras, modo, alvo))
