"""Testes automáticos. Rodar com:  pytest -q

O pytest roda toda função cujo nome começa com test_. Se algum assert for falso,
o teste falha e o pytest mostra onde.
"""
import random

from grade import (DIAS_PADRAO, FAIXAS_PADRAO, Alocacao, BuscaExata, CapacidadeSala, ConflitoGrupo,
                   ConflitoProfessor, ConflitoSala, IndisponibilidadeProfessor, MesmaTurmaMesmoDia,
                   Problema, Sala, SimulatedAnnealing, TipoDeSala, Turma, carregar_indisponiveis,
                   carregar_salas, carregar_turmas, checar_viabilidade, exemplo_indisponiveis,
                   exemplo_salas, exemplo_turmas, instancia_aleatoria, verificar_grade)


def problema_exemplo():
    """O mesmo exemplo do app (3º período da Poli)."""
    return Problema(carregar_turmas(exemplo_turmas()), carregar_salas(exemplo_salas()),
                    DIAS_PADRAO, FAIXAS_PADRAO,
                    carregar_indisponiveis(exemplo_indisponiveis(), FAIXAS_PADRAO))


def problema_aleatorio(semente, n_grupos=4, n_disciplinas=6, n_salas_comuns=4):
    """Um problema com dados sorteados."""
    turmas_df, salas_df = instancia_aleatoria(n_grupos, n_disciplinas, n_salas_comuns, semente)
    return Problema(carregar_turmas(turmas_df), carregar_salas(salas_df), DIAS_PADRAO, FAIXAS_PADRAO)


# ------------------------------------------------ cada regra num caso feito à mão
# Ana dá T1 e T2; T1 e T3 são do mesmo grupo G1; T3 tem 50 alunos e precisa de laboratório.
T1 = Turma("T1", "X", "Ana", 30, "G1", 2)
T2 = Turma("T2", "Y", "Ana", 30, "G2", 2)
T3 = Turma("T3", "Z", "Bia", 50, "G1", 1, "lab. física")
S1 = Sala("S1", 40)
S2 = Sala("S2", 40)
P = Problema([T1, T2, T3], [S1, S2], ["Seg", "Ter"], ["8h", "10h"])
A1 = P.aulas[0]    # T1, aula 1
A1b = P.aulas[1]   # T1, aula 2
A2 = P.aulas[2]    # T2, aula 1
A3 = P.aulas[4]    # T3, aula 1


def test_conflito_professor():
    grade = [Alocacao(A1, S1, "Seg", "8h"), Alocacao(A2, S2, "Seg", "8h")]   # Ana em dois lugares
    assert ConflitoProfessor().analisar(grade) == (1, [0, 1])
    grade[1] = Alocacao(A2, S2, "Seg", "10h")
    assert ConflitoProfessor().analisar(grade)[0] == 0


def test_conflito_sala():
    grade = [Alocacao(A1, S1, "Seg", "8h"), Alocacao(A3, S1, "Seg", "8h")]
    assert ConflitoSala().analisar(grade)[0] == 1


def test_conflito_grupo():
    grade = [Alocacao(A1, S1, "Seg", "8h"), Alocacao(A3, S2, "Seg", "8h")]   # T1 e T3 são do G1
    assert ConflitoGrupo().analisar(grade)[0] == 1


def test_mesma_turma_mesmo_dia():
    grade = [Alocacao(A1, S1, "Seg", "8h"), Alocacao(A1b, S1, "Seg", "10h")]
    assert MesmaTurmaMesmoDia().analisar(grade)[0] == 1
    grade[1] = Alocacao(A1b, S1, "Ter", "8h")
    assert MesmaTurmaMesmoDia().analisar(grade)[0] == 0


def test_capacidade_e_tipo():
    grade = [Alocacao(A3, S1, "Seg", "8h")]   # 50 alunos numa sala comum de 40
    assert CapacidadeSala().analisar(grade)[0] == 1
    assert TipoDeSala().analisar(grade)[0] == 1


def test_indisponibilidade():
    regra = IndisponibilidadeProfessor({"Ana": [("Seg", "8h")]})
    assert regra.analisar([Alocacao(A1, S1, "Seg", "8h")])[0] == 1
    assert regra.analisar([Alocacao(A1, S1, "Ter", "8h")])[0] == 0


def test_tres_aulas_juntas_contam_duas_violacoes():
    turmas = []
    for i in range(3):
        turmas.append(Turma(f"X{i}", "X", f"P{i}", 10, f"G{i}", 1))
    p = Problema(turmas, [S1], ["Seg"], ["8h"])
    grade = []
    for aula in p.aulas:
        grade.append(Alocacao(aula, S1, "Seg", "8h"))
    assert ConflitoSala().analisar(grade)[0] == 2


# ------------------------------- as regras e o fiscal independente concordam sempre
def test_regras_e_fiscal_concordam_em_grades_aleatorias():
    """Sorteia 1000 grades (quase todas cheias de conflito) e confere que
    'custo obrigatório = 0'  <=>  'o fiscal não achou nada'."""
    for semente in range(5):
        p = problema_aleatorio(semente)
        random.seed(semente)
        for vez in range(200):
            grade = p.grade_aleatoria()
            assert p.avaliar(grade).valida == (verificar_grade(p, grade) == [])


# -------------------------------------------------------------- otimizadores
def test_annealing_resolve_o_exemplo():
    p = problema_exemplo()
    for semente in range(5):
        r = SimulatedAnnealing(semente=semente).resolver(p)
        assert r.status == "valida"
        assert verificar_grade(p, r.grade) == []


def test_busca_exata_resolve_o_exemplo():
    p = problema_exemplo()
    r = BuscaExata().resolver(p)
    assert r.status == "valida"
    assert verificar_grade(p, r.grade) == []


def test_annealing_e_busca_exata_concordam():
    """Em 15 instâncias pequenas a busca exata sabe a resposta certa (existe ou não existe).
    O annealing tem que achar grade válida sempre que ela existir, e nunca pode
    dizer 'válida' se ela não existir."""
    for semente in range(15):
        p = problema_aleatorio(semente, n_grupos=3, n_disciplinas=4, n_salas_comuns=2)
        exata = BuscaExata().resolver(p)
        anneal = SimulatedAnnealing(semente=semente).resolver(p)
        if exata.status == "valida":
            assert anneal.status == "valida", f"instância {semente}"
        if exata.status == "impossivel":
            assert anneal.status != "valida", f"instância {semente}"
        if anneal.status == "valida":
            assert verificar_grade(p, anneal.grade) == []


def test_instancias_apertadas_nunca_dao_falso_positivo():
    """15 instâncias com poucas salas: muitas são impossíveis. O annealing nunca pode
    dizer 'válida' nesses casos e, quando diz, o fiscal tem que confirmar."""
    for semente in range(15):
        p = problema_aleatorio(semente, n_grupos=4, n_disciplinas=5, n_salas_comuns=2)
        viavel = True
        for checagem in checar_viabilidade(p):
            if not checagem.passou:
                viavel = False
        anneal = SimulatedAnnealing(semente=semente, iteracoes=5000).resolver(p)
        if not viavel:
            assert anneal.status != "valida", f"instância {semente}"
        if anneal.status == "valida":
            assert verificar_grade(p, anneal.grade) == []


def test_caso_impossivel_e_detectado():
    """Química com 70 alunos e laboratório de 45: impossível, e o programa diz por quê."""
    turmas = exemplo_turmas()
    turmas.loc[turmas["codigo"] == "QEXP-A", "alunos"] = 70
    p = Problema(carregar_turmas(turmas), carregar_salas(exemplo_salas()), DIAS_PADRAO, FAIXAS_PADRAO)
    falhas = []
    for checagem in checar_viabilidade(p):
        if not checagem.passou:
            falhas.append(checagem)
    assert len(falhas) > 0 and "QEXP-A" in falhas[0].detalhe
    assert BuscaExata().resolver(p).status == "impossivel"
    assert SimulatedAnnealing(semente=1, iteracoes=3000).resolver(p).status == "com conflitos"


def test_professor_sobrecarregado_e_impossivel():
    turmas = []
    for i in range(5):   # 5 aulas da Ana, mas só 4 horários na semana
        turmas.append(Turma(f"T{i}", "X", "Ana", 10, f"G{i}", 1))
    p = Problema(turmas, [S1, S2], ["Seg", "Ter"], ["8h", "10h"])
    passou_tudo = True
    for checagem in checar_viabilidade(p):
        if not checagem.passou:
            passou_tudo = False
    assert not passou_tudo
    assert BuscaExata().resolver(p).status == "impossivel"


# ------------------------------------------------------------------- dados
def test_planilha_com_erro_da_mensagem_clara():
    df = exemplo_turmas().astype({"alunos": object})
    df.loc[0, "alunos"] = "muitos"
    try:
        carregar_turmas(df)
        assert False, "deveria ter dado erro"
    except ValueError as erro:
        assert "alunos" in str(erro)


def test_planilha_sem_coluna_da_mensagem_clara():
    df = exemplo_salas().drop(columns=["capacidade"])
    try:
        carregar_salas(df)
        assert False, "deveria ter dado erro"
    except ValueError as erro:
        assert "capacidade" in str(erro)
