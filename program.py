import pickle
import sys
from datetime import datetime, timedelta
from pathlib import Path

from pgmpy.inference import BeliefPropagation

ACTION_HOURS = {
    'IntenseStudy': 3,
    'LightReview': 1
}


def utility(success, stress):
    return (100 * success) - (25 * stress)

def expected_utility(base_success, base_stress, action):
    match action:
        case 'IntenseStudy':
            success_change = 0.26 * (1 - base_success)
            stress_change = 0.43
        case 'LightReview':
            success_change = 0.14 * (1 - base_success)
            stress_change = 0.06
        case 'RestDay':
            success_change = -0.03
            stress_change = -0.25
        case _:
            raise ValueError(f"Unknown study action: {action}")

    success = min(base_success + success_change, 1)
    stress = max(base_stress + stress_change, 0)

    return utility(success, stress)

def choose_action(success, stress):
    best_action = max(
        actions,
        key = lambda action:
            expected_utility(success, stress, action)
    )

    best_utility = expected_utility(success, stress, best_action)

    return best_action, best_utility

def create_calendar_service():
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError as error:
        raise RuntimeError(
            "Calendar integration requires google-api-python-client, "
            "google-auth-httplib2, and google-auth-oauthlib."
        ) from error

    scopes = ['https://www.googleapis.com/auth/calendar']
    credential_directory = Path(__file__).resolve().parent / 'profile'
    credential_directory.mkdir(parents=True, exist_ok=True)
    client_secrets_file = credential_directory / 'credentials.json'
    token_file = credential_directory / 'token.json'
    if not client_secrets_file.is_file():
        raise FileNotFoundError(
            "Download a Desktop OAuth client JSON file and save it as "
            f"'{client_secrets_file}'."
        )

    credentials = None
    if token_file.is_file():
        credentials = Credentials.from_authorized_user_file(
            str(token_file),
            scopes
        )
    if credentials and credentials.expired and credentials.refresh_token:
        credentials.refresh(Request())
    if not credentials or not credentials.valid:
        flow = InstalledAppFlow.from_client_secrets_file(
            str(client_secrets_file),
            scopes
        )
        credentials = flow.run_local_server(port=0)
    token_file.write_text(credentials.to_json(), encoding='utf-8')

    service = build(
        'calendar',
        'v3',
        credentials=credentials,
        cache_discovery=False
    )
    return service


def find_free_slot(service, action, study_date):
    if action not in ACTION_HOURS:
        raise ValueError(f"Unknown study action: {action}")

    now = datetime.now().astimezone()
    if study_date < now.date():
        return None

    start_of_day = now.replace(
        year=study_date.year,
        month=study_date.month,
        day=study_date.day,
        hour=9,
        minute=0,
        second=0,
        microsecond=0
    )
    if study_date == now.date() and start_of_day < now:
        start_of_day = now.replace(minute=0, second=0, microsecond=0)
        if start_of_day < now:
            start_of_day += timedelta(hours=1)
    end_of_day = start_of_day.replace(hour=21, minute=0)
    duration_hours = ACTION_HOURS[action]
    duration = timedelta(hours=duration_hours)

    if start_of_day + duration > end_of_day:
        return None

    response = service.freebusy().query(body={
        'timeMin': start_of_day.isoformat(),
        'timeMax': end_of_day.isoformat(),
        'items': [{'id': 'primary'}]
    }).execute()
    busy_times = response['calendars']['primary']['busy']
    busy_ranges = sorted(
        (
            datetime.fromisoformat(
                busy['start'].replace('Z', '+00:00')
            ).astimezone(now.tzinfo),
            datetime.fromisoformat(
                busy['end'].replace('Z', '+00:00')
            ).astimezone(now.tzinfo)
        )
        for busy in busy_times
    )

    slot_start = start_of_day
    for busy_start, busy_end in busy_ranges:
        if slot_start + duration <= busy_start:
            break
        if slot_start < busy_end:
            slot_start = busy_end
    if slot_start + duration > end_of_day:
        return None
    return slot_start, slot_start + duration


def add_calendar_event(
    service,
    action,
    study_date,
    days_until_exam,
    slot
):
    if action == 'RestDay':
        print(f"{study_date}: rest day; no event added.")
        return
    if action not in ACTION_HOURS:
        raise ValueError(f"Unknown study action: {action}")

    slot_start, slot_end = slot
    created_event = service.events().insert(
        calendarId='primary',
        body={
            'summary': f'Study plan: {action}',
            'description': (
                'Study session selected by the Bayesian study planner. '
                f'Exam is in {days_until_exam} day(s).'
            ),
            'start': {'dateTime': slot_start.isoformat()},
            'end': {'dateTime': slot_end.isoformat()}
        }
    ).execute()
    print(
        f"{study_date}: event created at "
        f"{created_event.get('htmlLink', '(link unavailable)')}"
    )


def filter_calendar_plan(daily_plan, service):
    available_plan = []
    for day in daily_plan:
        if day['action'] == 'RestDay':
            available_plan.append(day)
            continue
        slot = find_free_slot(service, day['action'], day['date'])
        if slot is None:
            duration_hours = ACTION_HOURS[day['action']]
            print(
                f"Skipping {day['date']}: no free {duration_hours}-hour "
                "slot; removed from plan."
            )
            continue
        day['slot'] = slot
        available_plan.append(day)
    return available_plan


def prompt_for_choice(prompt, choices):
    options = '/'.join(choices)
    while True:
        value = input(f"{prompt} ({options}): ").strip().lower()
        if value in choices:
            return value
        print(f"Please enter one of: {options}.")

def days_category(days_remaining):
    if days_remaining < 0:
        raise ValueError("Days remaining cannot be negative.")
    if days_remaining >= 15:
        return 'far'
    if days_remaining >= 4:
        return 'medium'
    return 'near'

def custom_evidence():
    while True:
        exam_date_text = input("Exam date (YYYY-MM-DD): ").strip()
        try:
            exam_date = datetime.strptime(exam_date_text, '%Y-%m-%d').date()
        except ValueError:
            print("Enter a valid date in YYYY-MM-DD format.")
            continue

        days_remaining = (exam_date - datetime.now().date()).days
        if days_remaining < 0:
            print("The exam date must be today or later.")
            continue
        break

    evidence = {'DaysUntilExam': days_category(days_remaining)}
    for concept in 'ABC':
        evidence[f'Concept{concept}_Difficulty'] = prompt_for_choice(
            f"Concept {concept} difficulty",
            ('easy', 'hard')
        )
        evidence[f'Concept{concept}_Mastery'] = prompt_for_choice(
            f"Concept {concept} mastery",
            ('low', 'high')
        )

    return evidence, days_remaining

def select_evidence():
    print("Choose a planning profile:")
    print("1. Advanced student (default): easy concepts, high mastery, exam in 21 days")
    print("2. Struggling student: hard concepts, low mastery, exam in 2 days")
    print("3. Mixed progress: two difficult concepts, exam in 8 days")
    print("4. Enter custom exam date and concept evidence")

    profiles = {
        '1': {
            'name': 'Advanced student',
            'days': 21,
            'difficulties': ('easy', 'easy', 'easy'),
            'masteries': ('high', 'high', 'high')
        },
        '2': {
            'name': 'Struggling student',
            'days': 2,
            'difficulties': ('hard', 'hard', 'hard'),
            'masteries': ('low', 'low', 'low')
        },
        '3': {
            'name': 'Mixed progress',
            'days': 8,
            'difficulties': ('hard', 'hard', 'easy'),
            'masteries': ('low', 'low', 'high')
        }
    }

    while True:
        selection = input("Profile [1]: ").strip() or '1'
        if selection == '4':
            return custom_evidence()
        if selection in profiles:
            profile = profiles[selection]
            evidence = {'DaysUntilExam': days_category(profile['days'])}
            for concept, difficulty, mastery in zip(
                'ABC',
                profile['difficulties'],
                profile['masteries']
            ):
                evidence[f'Concept{concept}_Difficulty'] = difficulty
                evidence[f'Concept{concept}_Mastery'] = mastery
            print(f"Using {profile['name']} profile.")
            return evidence, profile['days']
        print("Choose 1, 2, 3, or 4.")

try:
    with open("model.pkl", "rb") as f:
        model = pickle.load( f )
    print("Loaded 'model.pkl'\n")
except FileNotFoundError:
    print("Error: 'model.pkl' not found, run 'model.py' first")
    exit()

evidence, days_remaining = select_evidence()
print(f"Days until exam: {days_remaining}")
print(f"Bayesian evidence: {evidence}\n")

actions = [
    'IntenseStudy',
    'LightReview',
    'RestDay'
]

inference = BeliefPropagation(model)
today = datetime.now().astimezone().date()
concept_evidence = {
    variable: value
    for variable, value in evidence.items()
    if variable != 'DaysUntilExam'
}
daily_plan = []

for day_offset in range(days_remaining):
    study_date = today + timedelta(days=day_offset)
    days_until_exam = days_remaining - day_offset
    daily_evidence = concept_evidence.copy()
    daily_evidence['DaysUntilExam'] = days_category(days_until_exam)

    success_query = inference.query(
        variables=['ExamSuccess'],
        evidence=daily_evidence
    )
    stress_query = inference.query(
        variables=['StressLevel'],
        evidence=daily_evidence
    )
    success = success_query.values[1]
    stress_probs = stress_query.values
    stress = (
        0 * stress_probs[0] +
        1 * stress_probs[1] +
        2 * stress_probs[2]
    )
    utilities = {
        action: expected_utility(success, stress, action)
        for action in actions
    }
    best_action, best_utility = choose_action(success, stress)
    daily_plan.append({
        'date': study_date,
        'days_until_exam': days_until_exam,
        'evidence': daily_evidence,
        'success': success,
        'stress': stress,
        'utilities': utilities,
        'action': best_action,
        'utility': best_utility
    })

calendar_service = None
if '--write-calendar' in sys.argv and any(
    day['action'] != 'RestDay'
    for day in daily_plan
):
    calendar_service = create_calendar_service()
    daily_plan = filter_calendar_plan(daily_plan, calendar_service)

if not daily_plan:
    if days_remaining == 0:
        print("The exam is today; there are no pre-exam study dates to schedule.")
    else:
        print("No dates remain in the plan after checking calendar availability.")

for day in daily_plan:
    print(f"\n{day['date']} ({day['days_until_exam']} day(s) until exam)")
    print(
        f"  P(success): {day['success']:.3f} \n"
        f"  expected stress: {day['stress']:.3f} \n"
    )
    for action in actions:
        print(f"  {action}: EU={day['utilities'][action]:.3f}")
    print(f"\n  Chosen action: {day['action']} \n")

if '--write-calendar' in sys.argv:
    if any(day['action'] != 'RestDay' for day in daily_plan):
        for day in daily_plan:
            if day['action'] != 'RestDay':
                add_calendar_event(
                    calendar_service,
                    day['action'],
                    day['date'],
                    day['days_until_exam'],
                    day['slot']
                )
    else:
        print("The plan contains no study sessions; no Calendar events added.")
else:
    print("Calendar unchanged; use --write-calendar to add the study sessions.")