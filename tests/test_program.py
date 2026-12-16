import io
import os
import runpy
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROGRAM_PATH = PROJECT_ROOT / "program.py"


@pytest.fixture(scope="module")
def planner():
    original_directory = Path.cwd()
    try:
        os.chdir(PROJECT_ROOT)
        with (
            patch("sys.argv", [str(PROGRAM_PATH)]),
            patch("sys.stdin", io.StringIO("3\n")),
            redirect_stdout(io.StringIO()),
        ):
            return runpy.run_path(str(PROGRAM_PATH))
    finally:
        os.chdir(original_directory)


@pytest.mark.parametrize(
    ("days_remaining", "expected"),
    [
        (0, "near"),
        (3, "near"),
        (4, "medium"),
        (14, "medium"),
        (15, "far"),
    ],
)
def test_days_category_boundaries(planner, days_remaining, expected):
    assert planner["days_category"](days_remaining) == expected


def test_days_category_rejects_past_exam(planner):
    with pytest.raises(ValueError, match="cannot be negative"):
        planner["days_category"](-1)


def test_prompt_for_choice_normalizes_case_and_whitespace(planner, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _prompt: "  HARD  ")

    assert planner["prompt_for_choice"](
        "Difficulty",
        ("easy", "hard"),
    ) == "hard"


def test_select_evidence_retries_invalid_profile_and_defaults(planner, monkeypatch):
    answers = iter(["9", "", ""])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(answers))

    evidence, days_remaining = planner["select_evidence"]()

    assert days_remaining == 21
    assert evidence["DaysUntilExam"] == "far"
    assert evidence["ConceptA_Difficulty"] == "easy"
    assert evidence["ConceptC_Mastery"] == "high"


def test_custom_evidence_retries_bad_and_past_dates(planner, monkeypatch):
    exam_date = datetime.now().date() + timedelta(days=4)
    answers = iter([
        "not-a-date",
        "2000-01-01",
        exam_date.isoformat(),
        "unknown",
        "hard",
        "low",
        "easy",
        "high",
        "hard",
        "low",
    ])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(answers))

    evidence, days_remaining = planner["custom_evidence"]()

    assert days_remaining == 4
    assert evidence["DaysUntilExam"] == "medium"
    assert evidence["ConceptA_Difficulty"] == "hard"
    assert evidence["ConceptA_Mastery"] == "low"
    assert evidence["ConceptB_Difficulty"] == "easy"
    assert evidence["ConceptB_Mastery"] == "high"
    assert evidence["ConceptC_Difficulty"] == "hard"
    assert evidence["ConceptC_Mastery"] == "low"
    assert "StressLevel" not in evidence


def test_custom_evidence_accepts_exam_today(planner, monkeypatch):
    answers = iter([
        datetime.now().date().isoformat(),
        "easy", "high",
        "easy", "high",
        "easy", "high",
    ])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(answers))

    evidence, days_remaining = planner["custom_evidence"]()

    assert days_remaining == 0
    assert evidence["DaysUntilExam"] == "near"


class StubRequest:
    def __init__(self, value):
        self.value = value

    def execute(self):
        return self.value


class StubCalendarService:
    def __init__(self, busy_responses):
        self.busy_responses = iter(busy_responses)
        self.query_count = 0

    def freebusy(self):
        return self

    def query(self, body):
        self.query_count += 1
        busy = next(self.busy_responses)
        if callable(busy):
            busy = busy(body)
        return StubRequest({
            "calendars": {
                "primary": {
                    "busy": busy,
                },
            },
        })


def full_day_busy(body):
    return [{"start": body["timeMin"], "end": body["timeMax"]}]


def test_find_free_slot_skips_day_without_enough_time(planner):
    study_date = datetime.now().astimezone().date() + timedelta(days=1)
    busy_after_two_hours = lambda body: [{
        "start": (
            datetime.fromisoformat(body["timeMin"]) + timedelta(hours=2)
        ).isoformat(),
        "end": body["timeMax"],
    }]
    calendar = StubCalendarService([
        busy_after_two_hours,
        busy_after_two_hours,
    ])

    intense_slot = planner["find_free_slot"](
        calendar,
        "IntenseStudy",
        study_date,
    )
    light_slot = planner["find_free_slot"](
        calendar,
        "LightReview",
        study_date,
    )

    assert intense_slot is None
    assert light_slot is not None
    assert light_slot[1] - light_slot[0] == timedelta(hours=1)
    assert light_slot[0].date() == study_date


def test_find_free_slot_accepts_exact_fit_at_end_of_window(planner):
    study_date = datetime.now().astimezone().date() + timedelta(days=1)

    def busy_until_six_pm(body):
        start = datetime.fromisoformat(body["timeMin"])
        return [{
            "start": start.isoformat(),
            "end": (start + timedelta(hours=9)).isoformat(),
        }]

    calendar = StubCalendarService([busy_until_six_pm])
    slot = planner["find_free_slot"](
        calendar,
        "IntenseStudy",
        study_date,
    )

    assert slot is not None
    assert slot[0].hour == 18
    assert slot[1].hour == 21


def test_find_free_slot_rejects_past_date_without_api_call(planner):
    yesterday = datetime.now().astimezone().date() - timedelta(days=1)
    calendar = StubCalendarService([])

    assert planner["find_free_slot"](
        calendar,
        "LightReview",
        yesterday,
    ) is None
    assert calendar.query_count == 0


def test_find_free_slot_rejects_unknown_action(planner):
    calendar = StubCalendarService([])
    study_date = datetime.now().astimezone().date() + timedelta(days=1)

    with pytest.raises(ValueError, match="Unknown study action"):
        planner["find_free_slot"](calendar, "AllNighter", study_date)


def test_find_free_slot_skips_today_when_no_time_remains(
    planner,
    monkeypatch,
):
    fixed_now = datetime.now().astimezone().replace(
        hour=20,
        minute=30,
        second=0,
        microsecond=0,
    )

    class FixedClock:
        @staticmethod
        def now():
            return fixed_now

    calendar = StubCalendarService([])
    monkeypatch.setitem(
        planner["find_free_slot"].__globals__,
        "datetime",
        FixedClock,
    )

    assert planner["find_free_slot"](
        calendar,
        "LightReview",
        fixed_now.date(),
    ) is None
    assert calendar.query_count == 0


def test_find_free_slot_reports_malformed_calendar_response(planner):
    class MalformedCalendar:
        def freebusy(self):
            return self

        def query(self, body):
            return StubRequest({})

    study_date = datetime.now().astimezone().date() + timedelta(days=1)
    with pytest.raises(KeyError):
        planner["find_free_slot"](
            MalformedCalendar(),
            "LightReview",
            study_date,
        )


def test_expected_utility_rejects_unknown_action(planner):
    with pytest.raises(ValueError, match="Unknown study action"):
        planner["expected_utility"](0.5, 1.0, "AllNighter")


def test_add_calendar_event_uses_reserved_slot(planner, capsys):
    class EventCollection:
        def insert(self, **arguments):
            self.arguments = arguments
            return StubRequest({"htmlLink": "https://calendar.test/event"})

    class EventService:
        def __init__(self):
            self.collection = EventCollection()

        def events(self):
            return self.collection

    event_service = EventService()
    start = datetime(2026, 12, 17, 9, tzinfo=timezone.utc)
    end = start + timedelta(hours=1)

    planner["add_calendar_event"](
        event_service,
        "LightReview",
        start.date(),
        2,
        (start, end),
    )

    body = event_service.collection.arguments["body"]
    assert body["summary"] == "Study plan: LightReview"
    assert body["start"]["dateTime"] == start.isoformat()
    assert body["end"]["dateTime"] == end.isoformat()
    assert "calendar.test/event" in capsys.readouterr().out


def test_rest_day_does_not_create_calendar_event(planner, capsys):
    class NoEventsCalendar:
        def events(self):
            raise AssertionError("Rest days must not create calendar events.")

    planner["add_calendar_event"](
        NoEventsCalendar(),
        "RestDay",
        datetime.now().date(),
        1,
        None,
    )

    assert "rest day" in capsys.readouterr().out


def test_filter_calendar_plan_drops_busy_day_without_rescheduling(
    planner,
    capsys,
):
    first_date = datetime.now().astimezone().date() + timedelta(days=1)
    rest_date = first_date + timedelta(days=1)
    next_date = rest_date + timedelta(days=1)
    plan = [
        {
            "date": first_date,
            "days_until_exam": 3,
            "action": "IntenseStudy",
        },
        {
            "date": rest_date,
            "days_until_exam": 2,
            "action": "RestDay",
        },
        {
            "date": next_date,
            "days_until_exam": 1,
            "action": "LightReview",
        },
    ]
    calendar = StubCalendarService([full_day_busy, []])

    filtered_plan = planner["filter_calendar_plan"](plan, calendar)

    assert [day["date"] for day in filtered_plan] == [rest_date, next_date]
    assert "slot" not in plan[0]
    assert filtered_plan[1]["slot"][0].date() == next_date
    assert "removed from plan" in capsys.readouterr().out


def test_filter_calendar_plan_keeps_rest_days_without_calendar_lookup(planner):
    rest_day = {
        "date": datetime.now().astimezone().date(),
        "action": "RestDay",
    }
    calendar = StubCalendarService([])

    assert planner["filter_calendar_plan"]([rest_day], calendar) == [rest_day]
    assert calendar.query_count == 0
