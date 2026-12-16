import pickle

from itertools import product

from pgmpy.models import DiscreteBayesianNetwork
from pgmpy.factors.discrete import TabularCPD

model = DiscreteBayesianNetwork([
    ('ConceptA_Difficulty', 'OverallDifficulty'),
    ('ConceptB_Difficulty', 'OverallDifficulty'),
    ('ConceptC_Difficulty', 'OverallDifficulty'),

    ('ConceptA_Mastery', 'OverallMastery'),
    ('ConceptB_Mastery', 'OverallMastery'),
    ('ConceptC_Mastery', 'OverallMastery'),

    ('DaysUntilExam', 'StressLevel'),

    ('OverallDifficulty', 'ExamSuccess'),
    ('OverallMastery', 'ExamSuccess'),
    ('StressLevel', 'ExamSuccess'),
    ('DaysUntilExam', 'ExamSuccess')
])

cpd_diff_a = TabularCPD(
    variable = 'ConceptA_Difficulty',
    variable_card = 2,
    values = [[0.6], [0.4]],
    state_names = {'ConceptA_Difficulty': ['easy', 'hard']}
)

cpd_diff_b = TabularCPD(
    variable = 'ConceptB_Difficulty',
    variable_card = 2,
    values = [[0.6], [0.4]],
    state_names = {'ConceptB_Difficulty': ['easy', 'hard']}
)

cpd_diff_c = TabularCPD(
    variable = 'ConceptC_Difficulty',
    variable_card = 2,
    values = [[0.6], [0.4]],
    state_names = {'ConceptC_Difficulty': ['easy', 'hard']}
)

cpd_mast_a = TabularCPD(
    variable = 'ConceptA_Mastery',
    variable_card = 2,
    values = [[0.5], [0.5]],
    state_names = {'ConceptA_Mastery': ['low', 'high']}
)

cpd_mast_b = TabularCPD(
    variable = 'ConceptB_Mastery',
    variable_card = 2,
    values = [[0.5], [0.5]],
    state_names = {'ConceptB_Mastery': ['low', 'high']}
)

cpd_mast_c = TabularCPD(
    variable = 'ConceptC_Mastery',
    variable_card = 2,
    values = [[0.5], [0.5]],
    state_names = {'ConceptC_Mastery': ['low', 'high']}
)

cpd_days = TabularCPD(
    variable = 'DaysUntilExam',
    variable_card = 3,
    values = [[0.3], [0.4], [0.3]],
    state_names = {'DaysUntilExam': ['far', 'medium', 'near']}
)

cpd_stress = TabularCPD(
    variable = 'StressLevel',
    variable_card = 3,
    values = [
        [0.7, 0.3, 0.1],
        [0.2, 0.5, 0.3],
        [0.1, 0.2, 0.6]
    ],
    evidence = ['DaysUntilExam'],
    evidence_card = [3],
    state_names = {
        'StressLevel': ['low', 'medium', 'high'],
        'DaysUntilExam': ['far', 'medium', 'near']
    }
)

overall_difficulty = []

for a, b, c in product([0, 1], repeat = 3):
    difficult = a + b + c

    if difficult <= 1:
        probs = [0.8, 0.15, 0.05]
    elif difficult == 2:
        probs = [0.1, 0.8, 0.1]
    else:
        probs = [0.05, 0.15, 0.8]

    overall_difficulty.append(probs)

cpd_difficulty = TabularCPD(
    variable = 'OverallDifficulty',
    variable_card = 3,
    values = list(map(list, zip(*overall_difficulty))),
    evidence = ['ConceptA_Difficulty', 'ConceptB_Difficulty', 'ConceptC_Difficulty'],
    evidence_card = [2, 2, 2],
    state_names = {
        'OverallDifficulty': ['easy', 'medium', 'hard'],
        'ConceptA_Difficulty': ['easy', 'hard'],
        'ConceptB_Difficulty': ['easy', 'hard'],
        'ConceptC_Difficulty': ['easy', 'hard']
    }
)

overall_mastery = []

for a, b, c in product([0, 1], repeat = 3):
    mastered = a + b + c

    if mastered <= 1:
        probs = [0.8, 0.15, 0.05]
    elif mastered == 2:
        probs = [0.1, 0.8, 0.1]
    else:
        probs = [0.05, 0.15, 0.8]

    overall_mastery.append(probs)

cpd_mastery = TabularCPD(
    variable = 'OverallMastery',
    variable_card = 3,
    values = list(map(list, zip(*overall_mastery))),
    evidence = ['ConceptA_Mastery', 'ConceptB_Mastery', 'ConceptC_Mastery'],
    evidence_card = [2, 2, 2],
    state_names = {
        'OverallMastery': ['low', 'medium', 'high'],
        'ConceptA_Mastery': ['low', 'high'],
        'ConceptB_Mastery': ['low', 'high'],
        'ConceptC_Mastery': ['low', 'high']
    }
)

def exam_success(difficulty, mastery, stress, days):
    prob = 0.5

    prob += 0.2 * mastery
    prob -= 0.15 * difficulty
    prob -= 0.10 * stress
    prob -= 0.05 * days

    return max(0.05, min(prob, 0.95))

exam = []

for difficulty, mastery, stress, days in product(range(3), range(3), range(3), range(3)):
    prob = exam_success(difficulty, mastery, stress, days)

    exam.append([
        1 - prob,
        prob
    ])

cpd_exam = TabularCPD(
    variable = 'ExamSuccess',
    variable_card = 2,
    values = list(map(list, zip(*exam))),
    evidence = ['OverallDifficulty', 'OverallMastery', 'StressLevel', 'DaysUntilExam'],
    evidence_card = [3, 3, 3, 3],
    state_names = {
        'ExamSuccess': ['low', 'high'],
        'OverallDifficulty': ['easy', 'medium', 'hard'],
        'OverallMastery': ['low', 'medium', 'high'],
        'StressLevel': ['low', 'medium', 'high'],
        'DaysUntilExam': ['far', 'medium', 'near']
    }
)

model.add_cpds(
    cpd_diff_a,
    cpd_diff_b,
    cpd_diff_c,

    cpd_mast_a,
    cpd_mast_b,
    cpd_mast_c,

    cpd_days,
    cpd_difficulty,
    cpd_mastery,
    cpd_stress,

    cpd_exam
)

assert model.check_model()

with open("model.pkl", "wb") as f:
    pickle.dump(model, f)

print("Model exported to 'model.pkl'")