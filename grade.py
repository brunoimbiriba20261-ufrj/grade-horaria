"""Gerador de grade horária sem conflitos (Computação 2, Poli/UFRJ).

Tudo o que não é tela fica neste arquivo, nesta ordem:
  1. Modelo ........... Turma, Sala, Aula, Alocacao
  2. Regras ........... a classe mãe Regra e as 8 regras filhas
  3. Problema ......... junta os dados e as regras e calcula o custo de uma grade
  4. Otimizadores ..... a classe mãe Otimizador, SimulatedAnnealing e BuscaExata
  5. Verificação ...... fiscal independente e checagem de viabilidade
  6. Dados ............ leitura das planilhas, dados de exemplo e dados aleatórios

Vocabulário usado no código:
  - horário = tupla (dia, faixa), por exemplo ("Seg", "8h")
  - grade   = lista de Alocacao, uma para cada aula, na mesma ordem de problema.aulas
"""
import math
import random
import time

import pandas as pd


# =====================================================================
# 1. MODELO
# =====================================================================
class Turma:
    """Uma turma de uma disciplina, por exemplo CAL2-A (Cálculo 2 da Elétrica)."""

    def __init__(self, codigo, disciplina, professor, alunos, grupo, aulas_semana=2, tipo_sala="comum"):
        """Guarda os dados da turma.

        grupo: alunos que assistem juntos (ex.: "Elétrica 3º"). Turmas do mesmo grupo não
        podem ter aula no mesmo horário, senão o aluno teria que estar em dois lugares.
        tipo_sala: "comum" ou o laboratório de que a turma precisa.
        """
        self.codigo = codigo
        self.disciplina = disciplina
        self.professor = professor
        self.alunos = alunos
        self.grupo = grupo
        self.aulas_semana = aulas_semana
        self.tipo_sala = tipo_sala


class Sala:
    """Uma sala de aula ou laboratório."""

    def __init__(self, nome, capacidade, tipo="comum"):
        """Guarda nome, número de lugares e tipo da sala."""
        self.nome = nome
        self.capacidade = capacidade
        self.tipo = tipo


class Aula:
    """Um encontro semanal de uma turma. Turma com 3 aulas por semana vira 3 objetos Aula.

    Precisamos disso porque cada encontro recebe sala e horário próprios.
    """

    def __init__(self, turma, numero):
        """turma: a Turma dona desta aula. numero: 1, 2, 3... (qual aula da semana é)."""
        self.turma = turma
        self.numero = numero

    def rotulo(self):
        """Texto curto para mensagens, ex.: 'CAL2-A (aula 2)'."""
        return f"{self.turma.codigo} (aula {self.numero})"


class Alocacao:
    """A decisão para UMA aula: em qual sala e em qual horário ela acontece."""

    def __init__(self, aula, sala, dia, faixa):
        """Guarda a aula, a sala escolhida e o horário (dia + faixa)."""
        self.aula = aula
        self.turma = aula.turma   # atalho: as regras olham muito para a turma
        self.sala = sala
        self.dia = dia
        self.faixa = faixa

    def horario(self):
        """Texto do horário, ex.: 'Seg 8h'."""
        return f"{self.dia} {self.faixa}"


# =====================================================================
# 2. REGRAS
# =====================================================================
# Regra DURA (obrigatória) vale 100 por violação; regra SUAVE (preferência) vale 1.
# Assim, qualquer conflito obrigatório pesa mais que todas as preferências juntas.
PESO_DURA = 100
PESO_SUAVE = 1


class Regra:
    """Classe mãe de todas as regras.

    Toda regra responde a uma pergunta: "nesta grade, quais aulas me violam?".
    Cada filha escreve o seu próprio analisar() (polimorfismo): o Problema chama
    regra.analisar(grade) sem precisar saber qual regra é.
    """

    def __init__(self, nome, descricao, dura=True):
        """Guarda nome, explicação e se a regra é obrigatória (dura) ou preferência."""
        self.nome = nome
        self.descricao = descricao
        self.dura = dura
        if dura:
            self.peso = PESO_DURA
        else:
            self.peso = PESO_SUAVE

    def analisar(self, grade):
        """Devolve uma tupla (número de violações, lista de posições das aulas envolvidas)."""
        # A classe mãe não sabe analisar nada: obriga cada filha a escrever o seu.
        raise NotImplementedError("Cada regra precisa escrever o seu analisar()")

    def contar_repetidos(self, chaves):
        """Recebe uma chave para cada aula e conta as aulas que "sobram" em chaves repetidas.

        Usado pelas regras de choque. Exemplo: se 3 aulas têm a chave (Cabezas, Seg, 8h),
        uma delas pode ficar e as outras 2 precisam sair, então são 2 violações.
        """
        # Dicionário: chave -> lista das posições (na grade) que têm essa chave.
        posicoes_por_chave = {}
        for i in range(len(chaves)):
            chave = chaves[i]
            if chave not in posicoes_por_chave:
                posicoes_por_chave[chave] = []
            posicoes_por_chave[chave].append(i)

        violacoes = 0
        envolvidas = []
        for chave in posicoes_por_chave:
            posicoes = posicoes_por_chave[chave]
            if len(posicoes) > 1:
                violacoes = violacoes + len(posicoes) - 1
                for p in posicoes:
                    envolvidas.append(p)
        return violacoes, envolvidas


# ---- Regras de choque: duas aulas não podem ter a mesma "chave" ------------
class ConflitoProfessor(Regra):
    """Um professor não pode dar duas aulas no mesmo horário."""

    def __init__(self):
        """Define nome e descrição chamando o __init__ da mãe."""
        super().__init__("Professor em dois lugares",
                         "Um professor não pode dar duas aulas no mesmo horário.")

    def analisar(self, grade):
        """Chave = (professor, dia, faixa). Chave repetida = professor em dois lugares."""
        chaves = []
        for a in grade:
            chaves.append((a.turma.professor, a.dia, a.faixa))
        return self.contar_repetidos(chaves)


class ConflitoSala(Regra):
    """Uma sala não pode receber duas aulas no mesmo horário."""

    def __init__(self):
        """Define nome e descrição chamando o __init__ da mãe."""
        super().__init__("Sala ocupada duas vezes",
                         "Uma sala não pode receber duas aulas no mesmo horário.")

    def analisar(self, grade):
        """Chave = (sala, dia, faixa)."""
        chaves = []
        for a in grade:
            chaves.append((a.sala.nome, a.dia, a.faixa))
        return self.contar_repetidos(chaves)


class ConflitoGrupo(Regra):
    """Turmas do mesmo grupo de alunos não podem ter aula no mesmo horário."""

    def __init__(self):
        """Define nome e descrição chamando o __init__ da mãe."""
        super().__init__("Choque na grade do aluno",
                         "Turmas do mesmo grupo (ex.: Elétrica 3º período) são cursadas pelos "
                         "mesmos alunos, então não podem cair no mesmo horário.")

    def analisar(self, grade):
        """Chave = (grupo, dia, faixa)."""
        chaves = []
        for a in grade:
            chaves.append((a.turma.grupo, a.dia, a.faixa))
        return self.contar_repetidos(chaves)


class MesmaTurmaMesmoDia(Regra):
    """As aulas de uma turma devem ficar em dias diferentes."""

    def __init__(self):
        """Define nome e descrição chamando o __init__ da mãe."""
        super().__init__("Duas aulas da turma no mesmo dia",
                         "As aulas de uma mesma turma devem ficar em dias diferentes da semana.")

    def analisar(self, grade):
        """Chave = (turma, dia). Repare que aqui a faixa não entra."""
        chaves = []
        for a in grade:
            chaves.append((a.turma.codigo, a.dia))
        return self.contar_repetidos(chaves)


# ---- Regras individuais: cada aula é testada sozinha ------------------------
class CapacidadeSala(Regra):
    """A turma precisa caber na sala."""

    def __init__(self):
        """Define nome e descrição chamando o __init__ da mãe."""
        super().__init__("Sala pequena demais", "A turma precisa caber na sala.")

    def analisar(self, grade):
        """Viola quando há mais alunos que lugares."""
        envolvidas = []
        for i in range(len(grade)):
            a = grade[i]
            if a.turma.alunos > a.sala.capacidade:
                envolvidas.append(i)
        return len(envolvidas), envolvidas


class TipoDeSala(Regra):
    """Aula de laboratório precisa do laboratório certo, e aula comum de sala comum."""

    def __init__(self):
        """Define nome e descrição chamando o __init__ da mãe."""
        super().__init__("Tipo de sala errado",
                         "Aulas de laboratório precisam do laboratório certo (e aula comum, de sala comum).")

    def analisar(self, grade):
        """Viola quando o tipo pedido pela turma é diferente do tipo da sala."""
        envolvidas = []
        for i in range(len(grade)):
            a = grade[i]
            if a.turma.tipo_sala != a.sala.tipo:
                envolvidas.append(i)
        return len(envolvidas), envolvidas


class IndisponibilidadeProfessor(Regra):
    """Respeita os horários em que cada professor avisou que não pode."""

    def __init__(self, indisponiveis):
        """indisponiveis: dicionário professor -> lista de horários (dia, faixa) em que ele NÃO pode."""
        super().__init__("Professor indisponível",
                         "Respeita os horários em que cada professor avisou que não pode.")
        self.indisponiveis = indisponiveis

    def analisar(self, grade):
        """Viola quando a aula cai num horário proibido para o professor dela."""
        envolvidas = []
        for i in range(len(grade)):
            a = grade[i]
            professor = a.turma.professor
            if professor in self.indisponiveis and (a.dia, a.faixa) in self.indisponiveis[professor]:
                envolvidas.append(i)
        return len(envolvidas), envolvidas


class DesperdicioDeSala(Regra):
    """Preferência (regra suave): não usar sala muito maior que a turma."""

    def __init__(self):
        """Define nome e descrição; dura=False porque é só uma preferência."""
        super().__init__("Sala grande para turma pequena",
                         "Preferência: evitar colocar turma em sala com mais que o dobro de "
                         "lugares, deixando as salas grandes livres para quem precisa.",
                         dura=False)

    def analisar(self, grade):
        """Viola quando a sala tem mais que o dobro de lugares da turma."""
        envolvidas = []
        for i in range(len(grade)):
            a = grade[i]
            if a.sala.capacidade > 2 * a.turma.alunos:
                envolvidas.append(i)
        return len(envolvidas), envolvidas


def regras_padrao(indisponiveis):
    """Lista com uma instância de cada uma das 8 regras."""
    return [ConflitoProfessor(), ConflitoSala(), ConflitoGrupo(), MesmaTurmaMesmoDia(),
            CapacidadeSala(), TipoDeSala(), IndisponibilidadeProfessor(indisponiveis),
            DesperdicioDeSala()]


# =====================================================================
# 3. PROBLEMA
# =====================================================================
class Avaliacao:
    """Resultado de avaliar uma grade: custo total e detalhes de cada regra."""

    def __init__(self, custo, custo_duro, por_regra, posicoes_duras):
        """Guarda os números da avaliação.

        custo: soma de peso x violações de todas as regras.
        custo_duro: violações só das regras obrigatórias.
        por_regra: lista de tuplas (regra, violações, posições).
        posicoes_duras: posições das aulas envolvidas em algum conflito obrigatório.
        """
        self.custo = custo
        self.custo_duro = custo_duro
        self.por_regra = por_regra
        self.posicoes_duras = posicoes_duras
        self.valida = (custo_duro == 0)   # válida = nenhuma regra obrigatória violada


class Problema:
    """Junta turmas, salas, horários e regras, e sabe avaliar qualquer grade."""

    def __init__(self, turmas, salas, dias, faixas, indisponiveis=None):
        """Monta a lista de horários e a lista de aulas a partir dos dados."""
        if len(turmas) == 0 or len(salas) == 0 or len(dias) == 0 or len(faixas) == 0:
            raise ValueError("Precisa de pelo menos uma turma, uma sala, um dia e uma faixa de horário.")
        if indisponiveis is None:
            indisponiveis = {}
        self.turmas = turmas
        self.salas = salas
        self.dias = dias
        self.faixas = faixas
        self.indisponiveis = indisponiveis
        self.regras = regras_padrao(indisponiveis)

        # Todos os horários da semana: cada dia combinado com cada faixa.
        self.horarios = []
        for dia in dias:
            for faixa in faixas:
                self.horarios.append((dia, faixa))

        # Cada turma vira 1, 2 ou 3 aulas na semana.
        self.aulas = []
        for turma in turmas:
            for numero in range(1, turma.aulas_semana + 1):
                self.aulas.append(Aula(turma, numero))

    def avaliar(self, grade):
        """Passa a grade por todas as regras e soma o custo."""
        custo = 0
        custo_duro = 0
        por_regra = []
        posicoes_duras = []
        for regra in self.regras:
            n, posicoes = regra.analisar(grade)   # cada regra analisa do seu jeito
            custo = custo + regra.peso * n
            if regra.dura:
                custo_duro = custo_duro + n
                for p in posicoes:
                    if p not in posicoes_duras:   # evita repetir a mesma aula
                        posicoes_duras.append(p)
            por_regra.append((regra, n, posicoes))
        posicoes_duras.sort()   # ordem fixa: mesma semente sempre sorteia a mesma aula
        return Avaliacao(custo, custo_duro, por_regra, posicoes_duras)

    def salas_possiveis(self, turma):
        """Salas do tipo certo e com lugar suficiente para a turma.

        Se nenhuma servir, devolve todas: a grade vai ter conflito, e o app mostra qual.
        """
        boas = []
        for sala in self.salas:
            if sala.capacidade >= turma.alunos and sala.tipo == turma.tipo_sala:
                boas.append(sala)
        if len(boas) == 0:
            return self.salas
        return boas

    def sortear(self, aula):
        """Sorteia uma sala possível e um horário para a aula."""
        sala = random.choice(self.salas_possiveis(aula.turma))
        dia, faixa = random.choice(self.horarios)
        return Alocacao(aula, sala, dia, faixa)

    def grade_aleatoria(self):
        """Uma grade inteira sorteada (normalmente cheia de conflitos)."""
        grade = []
        for aula in self.aulas:
            grade.append(self.sortear(aula))
        return grade

    def tamanho_espaco_busca(self):
        """log10 do número de grades possíveis: (salas x horários) elevado ao número de aulas.

        Usamos log porque o número é gigante demais para escrever (ex.: 10 elevado a 94).
        """
        return len(self.aulas) * math.log10(len(self.salas) * len(self.horarios))


# =====================================================================
# 4. OTIMIZADORES
# =====================================================================
class Resultado:
    """O que um otimizador devolve: a grade e informações sobre a busca."""

    def __init__(self, metodo, grade, avaliacao, segundos, status, grade_inicial=None,
                 historico=None, passos=0, fotos=None):
        """status pode ser "valida", "com conflitos", "impossivel" ou "inconclusivo"."""
        self.metodo = metodo
        self.grade = grade
        self.avaliacao = avaliacao
        self.segundos = segundos
        self.status = status
        self.grade_inicial = grade_inicial
        self.passos = passos
        # historico: lista de dicionários, um a cada 10 passos (para o gráfico de convergência)
        if historico is None:
            historico = []
        self.historico = historico
        # fotos: tuplas (passo, grade, avaliação) de cada vez que a melhor grade melhorou
        if fotos is None:
            fotos = []
        self.fotos = fotos


class Otimizador:
    """Classe mãe dos otimizadores. Todos têm o mesmo método resolver(problema)."""

    def __init__(self, nome):
        """Guarda o nome do método, que aparece no app."""
        self.nome = nome

    def resolver(self, problema):
        """Devolve um Resultado. Cada filha resolve do seu jeito."""
        raise NotImplementedError("Cada otimizador precisa escrever o seu resolver()")


class SimulatedAnnealing(Otimizador):
    """Recozimento simulado: como um metal que esfria devagar e se organiza.

    A cada passo mudamos UMA aula de lugar:
      - se a grade melhora (ou empata), aceitamos;
      - se piora, aceitamos com probabilidade exp(-piora / temperatura).
    No começo a temperatura é alta e aceitamos muitas pioras (explorar);
    no fim ela é baixa e quase só aceitamos melhoras (refinar). Isso evita ficar
    preso numa grade "quase boa" de onde nenhuma mudança pequena melhora.
    """

    def __init__(self, iteracoes=20000, temp_inicial=30.0, temp_final=0.05,
                 chance_foco=0.8, chance_troca=0.3, semente=None):
        """Guarda os parâmetros do algoritmo.

        chance_foco: chance de mexer numa aula que está em conflito (em vez de uma qualquer).
        chance_troca: chance de trocar o horário de duas aulas (em vez de sortear um lugar novo).
        semente: mesma semente = mesmos sorteios = mesma grade.
        """
        super().__init__("Simulated annealing")
        self.iteracoes = iteracoes
        self.temp_inicial = temp_inicial
        self.temp_final = temp_final
        self.chance_foco = chance_foco
        self.chance_troca = chance_troca
        self.semente = semente

    def vizinho(self, problema, grade, avaliacao):
        """Cria uma grade nova mudando só um pedacinho da atual."""
        nova = list(grade)   # cópia: a grade atual não pode ser alterada
        conflitos = avaliacao.posicoes_duras
        if len(conflitos) > 0 and random.random() < self.chance_foco:
            k = random.choice(conflitos)          # foca onde está o problema
        else:
            k = random.randrange(len(nova))       # ou pega qualquer aula
        if random.random() < self.chance_troca and len(nova) > 1:
            # troca o horário da aula k com o da aula j (cada uma fica na sua sala)
            j = random.randrange(len(nova))
            a = nova[k]
            b = nova[j]
            nova[k] = Alocacao(a.aula, a.sala, b.dia, b.faixa)
            nova[j] = Alocacao(b.aula, b.sala, a.dia, a.faixa)
        else:
            nova[k] = problema.sortear(nova[k].aula)
        return nova

    def resolver(self, problema):
        """Roda o annealing e devolve a melhor grade encontrada."""
        random.seed(self.semente)
        inicio = time.time()

        grade = problema.grade_aleatoria()
        grade_inicial = list(grade)
        aval = problema.avaliar(grade)
        melhor = grade
        melhor_aval = aval
        fotos = [(0, grade, aval)]

        # A cada passo a temperatura é multiplicada por "resfriamento" (um número menor que 1).
        # A conta garante que, depois de todas as iterações, ela chega exatamente em temp_final.
        temperatura = self.temp_inicial
        resfriamento = (self.temp_final / self.temp_inicial) ** (1 / max(1, self.iteracoes))
        historico = []
        i = 0
        for i in range(self.iteracoes):
            nova = self.vizinho(problema, grade, aval)
            nova_aval = problema.avaliar(nova)
            piora = nova_aval.custo - aval.custo
            # Aceita se melhorou; se piorou, aceita com chance exp(-piora/temperatura).
            if piora <= 0 or random.random() < math.exp(-piora / temperatura):
                grade = nova
                aval = nova_aval
                if aval.custo < melhor_aval.custo:
                    melhor = grade
                    melhor_aval = aval
                    fotos.append((i + 1, grade, aval))
            if i % 10 == 0:   # guarda um ponto a cada 10 passos para o gráfico
                historico.append({"iteracao": i, "custo_atual": aval.custo,
                                  "melhor_custo": melhor_aval.custo,
                                  "conflitos_duros": melhor_aval.custo_duro,
                                  "temperatura": temperatura})
            if melhor_aval.custo == 0:   # grade perfeita: não dá para melhorar, para aqui
                break
            temperatura = temperatura * resfriamento
        historico.append({"iteracao": i, "custo_atual": aval.custo, "melhor_custo": melhor_aval.custo,
                          "conflitos_duros": melhor_aval.custo_duro, "temperatura": temperatura})

        if melhor_aval.valida:
            status = "valida"
        else:
            status = "com conflitos"
        return Resultado(self.nome, melhor, melhor_aval, time.time() - inicio, status,
                         grade_inicial, historico, passos=i + 1, fotos=fotos)


class BuscaExata(Otimizador):
    """Backtracking: coloca uma aula por vez, só em lugares que não geram conflito.
    Se uma aula não tem nenhum lugar possível, volta e muda a anterior.

    Se a busca termina sem achar nada, está PROVADO que não existe grade válida.
    O problema é que o tempo explode em problemas grandes, por isso há um limite de passos.

    Truques para ficar rápido:
      - começa pelas aulas com menos opções (como no sudoku);
      - as aulas de uma turma são iguais entre si, então exigimos que a aula 1 fique
        num dia anterior ao da aula 2 (assim não testamos a mesma grade duas vezes).
    Só olha as regras OBRIGATÓRIAS: o objetivo é decidir se existe grade válida.
    """

    def __init__(self, limite_passos=300000):
        """limite_passos: quantas tentativas no máximo antes de desistir ("inconclusivo")."""
        super().__init__("Busca exata (backtracking)")
        self.limite_passos = limite_passos

    def resolver(self, problema):
        """Prepara as opções de cada aula e chama colocar(0)."""
        inicio = time.time()

        # Se uma condição necessária já falha, nem precisa buscar: é impossível.
        for checagem in checar_viabilidade(problema):
            if not checagem.passou:
                return Resultado(self.nome, None, None, time.time() - inicio, "impossivel")

        self.problema = problema
        # posição de cada dia na semana: "Seg" -> 0, "Ter" -> 1, ...
        self.indice_dia = {}
        for i in range(len(problema.dias)):
            self.indice_dia[problema.dias[i]] = i

        # opcoes[k] = lista de (dia, faixa, sala) que a aula k pode usar sem violar
        # capacidade, tipo de sala ou indisponibilidade do professor.
        self.opcoes = []
        for aula in problema.aulas:
            t = aula.turma
            lista = []
            for dia, faixa in problema.horarios:
                professor_pode = True
                if t.professor in problema.indisponiveis and (dia, faixa) in problema.indisponiveis[t.professor]:
                    professor_pode = False
                if professor_pode:
                    for sala in problema.salas:
                        if sala.capacidade >= t.alunos and sala.tipo == t.tipo_sala:
                            lista.append((dia, faixa, sala))
            self.opcoes.append(lista)

        # Ordem: menos opções primeiro; depois turma maior; depois código e número da aula.
        # Tuplas são comparadas elemento por elemento, então sort() ordena por esses critérios.
        para_ordenar = []
        for k in range(len(problema.aulas)):
            aula = problema.aulas[k]
            para_ordenar.append((len(self.opcoes[k]), -aula.turma.alunos, aula.turma.codigo, aula.numero, k))
        para_ordenar.sort()
        self.ordem = []
        for item in para_ordenar:
            self.ordem.append(item[4])   # o último elemento é a posição k da aula

        # Dicionários usados como "lista de ocupados": a chave existe = está ocupado.
        # Usamos dicionário em vez de lista porque procurar uma chave nele é instantâneo,
        # e a busca faz isso centenas de milhares de vezes.
        self.prof_ocupado = {}    # (professor, dia, faixa) -> True
        self.sala_ocupada = {}    # (sala, dia, faixa) -> True
        self.grupo_ocupado = {}   # (grupo, dia, faixa) -> True
        self.ultimo_dia = {}      # código da turma -> índice do dia da aula anterior dela
        self.escolhidas = []      # escolhidas[k] = Alocacao da aula k (ou None)
        for k in range(len(problema.aulas)):
            self.escolhidas.append(None)
        self.passos = 0
        self.estourou = False

        achou = self.colocar(0)
        segundos = time.time() - inicio
        if achou:
            grade = self.escolhidas   # já está na mesma ordem de problema.aulas
            return Resultado(self.nome, grade, problema.avaliar(grade), segundos, "valida",
                             passos=self.passos)
        if self.estourou:
            status = "inconclusivo"
        else:
            status = "impossivel"
        return Resultado(self.nome, None, None, segundos, status, passos=self.passos)

    def colocar(self, pos):
        """Tenta colocar a aula da posição 'pos' da ordem e, chamando a si mesma, todas as seguintes.

        Devolve True se conseguiu colocar todas as aulas.
        """
        if pos == len(self.ordem):
            return True   # todas as aulas foram colocadas

        k = self.ordem[pos]
        t = self.problema.aulas[k].turma
        dia_minimo = self.ultimo_dia.get(t.codigo, -1)

        for dia, faixa, sala in self.opcoes[k]:
            self.passos = self.passos + 1
            if self.passos > self.limite_passos:
                self.estourou = True
                return False

            chave_prof = (t.professor, dia, faixa)
            chave_sala = (sala.nome, dia, faixa)
            chave_grupo = (t.grupo, dia, faixa)
            if (self.indice_dia[dia] > dia_minimo and chave_prof not in self.prof_ocupado
                    and chave_sala not in self.sala_ocupada and chave_grupo not in self.grupo_ocupado):
                # Coloca a aula aqui e marca tudo como ocupado.
                self.prof_ocupado[chave_prof] = True
                self.sala_ocupada[chave_sala] = True
                self.grupo_ocupado[chave_grupo] = True
                self.ultimo_dia[t.codigo] = self.indice_dia[dia]
                self.escolhidas[k] = Alocacao(self.problema.aulas[k], sala, dia, faixa)

                if self.colocar(pos + 1):
                    return True

                # Não deu certo mais adiante: desfaz tudo e tenta a próxima opção.
                del self.prof_ocupado[chave_prof]
                del self.sala_ocupada[chave_sala]
                del self.grupo_ocupado[chave_grupo]
                self.ultimo_dia[t.codigo] = dia_minimo
                self.escolhidas[k] = None
                if self.estourou:
                    return False
        return False


# =====================================================================
# 5. VERIFICAÇÃO
# =====================================================================
def verificar_grade(problema, grade):
    """Fiscal independente: devolve a lista de problemas da grade (lista vazia = válida).

    NÃO usa as classes de regra nem o otimizador: compara as aulas duas a duas, do
    jeito mais simples possível. Se as regras tivessem um bug que escondesse um
    conflito, o fiscal acharia.
    """
    problemas = []

    # 1. Toda aula aparece exatamente uma vez.
    for aula in problema.aulas:
        vezes = 0
        for a in grade:
            if a.aula == aula:   # é o mesmo objeto Aula
                vezes = vezes + 1
        if vezes != 1:
            problemas.append(f"{aula.rotulo()} aparece {vezes} vez(es) na grade.")

    # 2. Cada aula sozinha.
    for a in grade:
        t = a.turma
        if t.alunos > a.sala.capacidade:
            problemas.append(f"{t.codigo} tem {t.alunos} alunos e a sala {a.sala.nome} só comporta "
                             f"{a.sala.capacidade}.")
        if t.tipo_sala != a.sala.tipo:
            problemas.append(f"{t.codigo} precisa de sala '{t.tipo_sala}' e está em {a.sala.nome} "
                             f"('{a.sala.tipo}').")
        if t.professor in problema.indisponiveis and (a.dia, a.faixa) in problema.indisponiveis[t.professor]:
            problemas.append(f"{t.professor} não pode em {a.horario()}, mas dá {t.codigo} nesse horário.")

    # 3. Todas as aulas, duas a duas.
    for i in range(len(grade)):
        for j in range(i + 1, len(grade)):
            a = grade[i]
            b = grade[j]
            if a.dia == b.dia and a.faixa == b.faixa:
                if a.turma.professor == b.turma.professor:
                    problemas.append(f"{a.turma.professor} dá {a.turma.codigo} e {b.turma.codigo} "
                                     f"ao mesmo tempo ({a.horario()}).")
                if a.sala.nome == b.sala.nome:
                    problemas.append(f"Sala {a.sala.nome} recebe {a.turma.codigo} e {b.turma.codigo} "
                                     f"em {a.horario()}.")
                if a.turma.grupo == b.turma.grupo:
                    problemas.append(f"Alunos de {a.turma.grupo} teriam {a.turma.codigo} e "
                                     f"{b.turma.codigo} ao mesmo tempo ({a.horario()}).")
            if a.turma.codigo == b.turma.codigo and a.dia == b.dia:
                problemas.append(f"{a.turma.codigo} tem duas aulas na {a.dia}.")
    return problemas


def pares_comparados(grade):
    """Quantos pares de aulas o fiscal compara: n x (n - 1) / 2."""
    n = len(grade)
    return n * (n - 1) // 2


class Checagem:
    """Uma condição necessária: título, se passou e o detalhe (o motivo, se falhou)."""

    def __init__(self, titulo, passou, detalhe):
        """Guarda os três campos."""
        self.titulo = titulo
        self.passou = passou
        self.detalhe = detalhe


def checar_viabilidade(problema):
    """Condições NECESSÁRIAS para existir grade válida. Se alguma falhar, é impossível.

    Se todas passarem, ainda não está garantido: aí quem decide é a busca.
    """
    checagens = []
    n_horarios = len(problema.horarios)
    n_dias = len(problema.dias)

    # 1. Cada turma cabe em alguma sala do tipo certo.
    sem_sala = []
    for t in problema.turmas:
        tem_sala = False
        for s in problema.salas:
            if s.capacidade >= t.alunos and s.tipo == t.tipo_sala:
                tem_sala = True
        if not tem_sala:
            sem_sala.append(f"{t.codigo} ({t.alunos} alunos, precisa de '{t.tipo_sala}')")
    if len(sem_sala) == 0:
        checagens.append(Checagem("Toda turma cabe em alguma sala do tipo certo", True, "OK"))
    else:
        checagens.append(Checagem("Toda turma cabe em alguma sala do tipo certo", False,
                                  "Sem sala possível: " + ", ".join(sem_sala)))

    # 2. Nenhuma turma tem mais aulas que dias (as aulas têm que ser em dias diferentes).
    demais = []
    for t in problema.turmas:
        if t.aulas_semana > n_dias:
            demais.append(f"{t.codigo}: {t.aulas_semana} aulas em {n_dias} dias")
    if len(demais) == 0:
        checagens.append(Checagem("Nenhuma turma tem mais aulas que dias na semana", True, "OK"))
    else:
        checagens.append(Checagem("Nenhuma turma tem mais aulas que dias na semana", False,
                                  ", ".join(demais)))

    # 3. A carga de cada professor cabe nos horários em que ele pode.
    carga = {}   # professor -> total de aulas por semana
    for t in problema.turmas:
        carga[t.professor] = carga.get(t.professor, 0) + t.aulas_semana
    estourados = []
    for prof in carga:
        livres = n_horarios - len(problema.indisponiveis.get(prof, []))
        if carga[prof] > livres:
            estourados.append(f"{prof}: {carga[prof]} aulas para {livres} horários livres")
    if len(estourados) == 0:
        checagens.append(Checagem("Cada professor tem horários livres suficientes", True, "OK"))
    else:
        checagens.append(Checagem("Cada professor tem horários livres suficientes", False,
                                  "; ".join(estourados)))

    # 4. A carga de cada grupo de alunos cabe na semana.
    carga_grupo = {}   # grupo -> total de aulas por semana
    for t in problema.turmas:
        carga_grupo[t.grupo] = carga_grupo.get(t.grupo, 0) + t.aulas_semana
    cheios = []
    for grupo in carga_grupo:
        if carga_grupo[grupo] > n_horarios:
            cheios.append(f"{grupo}: {carga_grupo[grupo]} aulas para {n_horarios} horários")
    if len(cheios) == 0:
        checagens.append(Checagem("Cada grupo de alunos cabe na semana", True, "OK"))
    else:
        checagens.append(Checagem("Cada grupo de alunos cabe na semana", False, "; ".join(cheios)))

    # 5. Para cada tipo de sala e cada tamanho de turma: há combinações sala x horário suficientes?
    #    Ex.: 25 aulas precisam de sala com 50+ lugares, mas só há 1 sala assim x 20 horários = 20 vagas.
    faltas = []
    tipos = []   # tipos de sala pedidos pelas turmas, sem repetir
    for t in problema.turmas:
        if t.tipo_sala not in tipos:
            tipos.append(t.tipo_sala)
    for tipo in tipos:
        tamanhos = []   # tamanhos das turmas desse tipo, sem repetir, em ordem crescente
        for t in problema.turmas:
            if t.tipo_sala == tipo and t.alunos not in tamanhos:
                tamanhos.append(t.alunos)
        tamanhos.sort()
        for limite in tamanhos:
            precisam = 0
            for t in problema.turmas:
                if t.tipo_sala == tipo and t.alunos >= limite:
                    precisam = precisam + t.aulas_semana
            n_salas = 0
            for s in problema.salas:
                if s.tipo == tipo and s.capacidade >= limite:
                    n_salas = n_salas + 1
            vagas = n_salas * n_horarios
            if precisam > vagas:
                faltas.append(f"{precisam} aulas de '{tipo}' com {limite}+ alunos, mas só {vagas} "
                              f"combinações sala-horário")
                break   # basta o primeiro tamanho que falha para esse tipo
    if len(faltas) == 0:
        checagens.append(Checagem("Há salas suficientes de cada tipo e tamanho", True, "OK"))
    else:
        checagens.append(Checagem("Há salas suficientes de cada tipo e tamanho", False, "; ".join(faltas)))
    return checagens


# =====================================================================
# 6. DADOS (planilhas pandas <-> objetos)
# =====================================================================
DIAS_PADRAO = ["Seg", "Ter", "Qua", "Qui", "Sex"]
FAIXAS_PADRAO = ["8h", "10h", "13h", "15h"]

COLUNAS_TURMAS = ["codigo", "disciplina", "professor", "alunos", "grupo", "aulas_semana", "tipo_sala"]
COLUNAS_SALAS = ["nome", "capacidade", "tipo"]
COLUNAS_INDISP = ["professor", "dia", "faixa"]


def exigir_colunas(df, colunas, nome):
    """Dá um erro claro se faltar coluna obrigatória ou se a planilha estiver vazia."""
    faltando = []
    for coluna in colunas:
        if coluna not in df.columns:
            faltando.append(coluna)
    if len(faltando) > 0:
        raise ValueError(f"Faltam as colunas {faltando} na planilha de {nome}.")
    if len(df) == 0:
        raise ValueError(f"A planilha de {nome} está vazia.")


def inteiro_positivo(valor, campo, quem):
    """Converte para inteiro maior que zero, com mensagem clara se não der."""
    try:
        n = int(valor)
    except (ValueError, TypeError):
        raise ValueError(f"'{campo}' precisa ser um número inteiro ({quem} tem '{valor}').")
    if n <= 0:
        raise ValueError(f"'{campo}' precisa ser maior que zero ({quem} tem {n}).")
    return n


def texto_limpo(valor, padrao=""):
    """Converte a célula em texto sem espaços nas pontas; célula vazia vira 'padrao'."""
    if pd.isna(valor):   # célula vazia no pandas vem como NaN ou None
        return padrao
    texto = str(valor).strip()
    if texto == "":
        return padrao
    return texto


def carregar_turmas(df):
    """Tabela de turmas (pandas) -> lista de Turma."""
    exigir_colunas(df, ["codigo", "professor", "alunos"], "turmas")
    turmas = []
    vistos = []   # códigos já lidos, para achar repetidos
    for indice, linha in df.iterrows():
        codigo = texto_limpo(linha["codigo"])
        if codigo == "":
            continue   # linha em branco no editor: ignora
        if codigo in vistos:
            raise ValueError(f"O código de turma '{codigo}' aparece duas vezes.")
        vistos.append(codigo)
        quem = f"turma {codigo}"
        turmas.append(Turma(
            codigo,
            texto_limpo(linha.get("disciplina"), codigo),
            texto_limpo(linha["professor"], "?"),
            inteiro_positivo(linha["alunos"], "alunos", quem),
            texto_limpo(linha.get("grupo"), codigo),
            inteiro_positivo(texto_limpo(linha.get("aulas_semana"), "2"), "aulas_semana", quem),
            texto_limpo(linha.get("tipo_sala"), "comum"),
        ))
    if len(turmas) == 0:
        raise ValueError("Nenhuma turma preenchida.")
    return turmas


def carregar_salas(df):
    """Tabela de salas (pandas) -> lista de Sala."""
    exigir_colunas(df, ["nome", "capacidade"], "salas")
    salas = []
    vistos = []
    for indice, linha in df.iterrows():
        nome = texto_limpo(linha["nome"])
        if nome == "":
            continue
        if nome in vistos:
            raise ValueError(f"A sala '{nome}' aparece duas vezes.")
        vistos.append(nome)
        capacidade = inteiro_positivo(linha["capacidade"], "capacidade", f"sala {nome}")
        salas.append(Sala(nome, capacidade, texto_limpo(linha.get("tipo"), "comum")))
    if len(salas) == 0:
        raise ValueError("Nenhuma sala preenchida.")
    return salas


def carregar_indisponiveis(df, faixas):
    """Tabela (professor, dia, faixa) -> dicionário professor -> lista de horários (dia, faixa).

    Faixa vazia ou '*' quer dizer o dia inteiro.
    """
    resultado = {}
    if df is None or len(df) == 0:
        return resultado
    for indice, linha in df.iterrows():
        prof = texto_limpo(linha.get("professor"))
        dia = texto_limpo(linha.get("dia"))
        faixa = texto_limpo(linha.get("faixa"), "*")
        if prof == "" or dia == "":
            continue
        if faixa == "*":
            faixas_da_linha = faixas
        else:
            faixas_da_linha = [faixa]
        if prof not in resultado:
            resultado[prof] = []
        for f in faixas_da_linha:
            if (dia, f) not in resultado[prof]:
                resultado[prof].append((dia, f))
    return resultado


def grade_para_dataframe(grade):
    """Grade -> tabela pandas com uma linha por aula (usada no download em CSV)."""
    linhas = []
    for a in grade:
        linhas.append({"dia": a.dia, "faixa": a.faixa, "turma": a.turma.codigo,
                       "disciplina": a.turma.disciplina, "aula": a.aula.numero,
                       "professor": a.turma.professor, "grupo": a.turma.grupo,
                       "sala": a.sala.nome, "alunos": a.turma.alunos, "capacidade": a.sala.capacidade})
    return pd.DataFrame(linhas)


def exemplo_turmas():
    """Uma turma de cada disciplina para quatro cursos do 3º período da Poli."""
    disciplinas = [  # (sigla, nome, professor, aulas por semana, tipo de sala)
        ("CAL2", "Cálculo 2", "Cabezas", 3, "comum"),
        ("FIS2", "Física 2", "João", 2, "comum"),
        ("ALGL", "Álgebra Linear", "PauloG", 2, "comum"),
        ("COMP2", "Computação 2", "Arthur", 2, "lab. informática"),
        ("QEXP", "Química Experimental", "Eliane", 1, "lab. química"),
        ("FEXP2", "Física Experimental 2", "Felipe", 1, "lab. física"),
    ]
    grupos = [("A", "Elétrica 3º"), ("B", "Mecânica 3º"), ("C", "Civil 3º"), ("D", "Produção 3º")]
    alunos = {  # alunos de cada turma, na ordem dos grupos acima
        "CAL2": [55, 50, 48, 45], "FIS2": [38, 35, 40, 32], "ALGL": [52, 40, 38, 36],
        "COMP2": [30, 28, 26, 30], "QEXP": [45, 25, 40, 35], "FEXP2": [33, 58, 40, 30],
    }
    linhas = []
    for sigla, nome, prof, aulas, tipo in disciplinas:
        for k in range(len(grupos)):
            letra, grupo = grupos[k]
            linhas.append((f"{sigla}-{letra}", nome, prof, alunos[sigla][k], grupo, aulas, tipo))
    return pd.DataFrame(linhas, columns=COLUNAS_TURMAS)


def exemplo_salas():
    """As 7 salas do exemplo."""
    dados = [("A335", 40, "comum"), ("H209", 40, "comum"), ("D107", 60, "comum"), ("A202", 30, "comum"),
             ("LabInfo-1", 30, "lab. informática"), ("LabQui", 45, "lab. química"),
             ("LabFis", 60, "lab. física")]
    return pd.DataFrame(dados, columns=COLUNAS_SALAS)


def exemplo_indisponiveis():
    """Horários em que alguns professores do exemplo não podem."""
    dados = [("Cabezas", "Sex", "*"), ("Arthur", "Seg", "8h"), ("Arthur", "Seg", "10h"),
             ("Eliane", "Qua", "*")]
    return pd.DataFrame(dados, columns=COLUNAS_INDISP)


def instancia_aleatoria(n_grupos=4, n_disciplinas=6, n_salas_comuns=4, semente=0):
    """Gera turmas e salas fictícias para testar o programa em muitos casos diferentes.

    Devolve uma tupla (tabela de turmas, tabela de salas).
    """
    random.seed(semente)   # mesma semente = mesmos dados
    tipos_lab = ["lab. informática", "lab. química", "lab. física"]
    salas = []
    for i in range(n_salas_comuns):
        salas.append((f"S{i + 1:02d}", random.choice([30, 40, 40, 50, 60]), "comum"))
    for i in range(len(tipos_lab)):
        salas.append((f"Lab{i + 1}", random.choice([30, 40, 60]), tipos_lab[i]))

    turmas = []
    for d in range(n_disciplinas):
        if d < n_disciplinas // 2 + 1:
            tipo = "comum"
        else:
            tipo = random.choice(tipos_lab)
        # maior sala desse tipo, para nenhuma turma ficar maior que todas as salas
        cap_max = 30
        for nome, capacidade, tipo_sala in salas:
            if tipo_sala == tipo and capacidade > cap_max:
                cap_max = capacidade
        prof = f"Prof{d + 1}"
        if tipo == "comum":
            aulas = random.choice([1, 2, 2, 3])
        else:
            aulas = 1
        for g in range(n_grupos):
            turmas.append((f"D{d + 1}-G{g + 1}", f"Disciplina {d + 1}", prof, random.randint(15, cap_max),
                           f"Grupo {g + 1}", aulas, tipo))
    return pd.DataFrame(turmas, columns=COLUNAS_TURMAS), pd.DataFrame(salas, columns=COLUNAS_SALAS)
