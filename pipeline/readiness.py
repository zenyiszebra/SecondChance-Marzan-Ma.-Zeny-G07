"""Release Readiness Score (0 to 100).

    50 points  rehabilitation stages completed (6 stages)
    30 points  release checklist items ticked (6 items)
    20 points  conduct, from behavior reports in the last 180 days

Conduct starts at 50 out of 100. Each positive report adds 10 and each incident
takes away 15. The result is kept between 0 and 100. Observations do not change it.

The function takes plain lists so that the inmate list page can prefetch everything
once instead of running three queries per inmate.
"""
from datetime import timedelta

from django.utils import timezone

from .models import BehaviorReport, ProgressRecord, ReleaseChecklistItem

STAGE_WEIGHT = 50
CHECKLIST_WEIGHT = 30
CONDUCT_WEIGHT = 20
CONDUCT_WINDOW_DAYS = 180
CONDUCT_BASE = 50
POSITIVE_POINTS = 10
INCIDENT_POINTS = -15

READY_AT = 80
ON_TRACK_AT = 50


def conduct_score(reports, today=None):
    today = today or timezone.localdate()
    since = today - timedelta(days=CONDUCT_WINDOW_DAYS)
    score = CONDUCT_BASE
    for report in reports:
        if report.report_date < since:
            continue
        if report.category == BehaviorReport.Category.POSITIVE:
            score += POSITIVE_POINTS
        elif report.category == BehaviorReport.Category.INCIDENT:
            score += INCIDENT_POINTS
    return max(0, min(100, score))


def calculate_readiness(records, reports, checklist_items, today=None):
    stage_total = len(ProgressRecord.Stage.choices)
    checklist_total = len(ReleaseChecklistItem.Item.choices)
    stages_done = sum(1 for r in records if r.status == ProgressRecord.Status.COMPLETED)
    checklist_done = sum(1 for c in checklist_items if c.is_done)
    conduct = conduct_score(reports, today)

    score = round(
        stages_done / stage_total * STAGE_WEIGHT
        + checklist_done / checklist_total * CHECKLIST_WEIGHT
        + conduct / 100 * CONDUCT_WEIGHT
    )
    if score >= READY_AT:
        label, tone = 'Ready for release review', 'success'
    elif score >= ON_TRACK_AT:
        label, tone = 'On track', 'warning'
    else:
        label, tone = 'Needs more preparation', 'danger'
    return {
        'score': score,
        'label': label,
        'tone': tone,
        'stages_done': stages_done,
        'stage_total': stage_total,
        'checklist_done': checklist_done,
        'checklist_total': checklist_total,
        'conduct': conduct,
    }


def readiness_for(inmate, today=None):
    """Works with prefetch_related('records', 'behavior_reports', 'checklist_items')."""
    return calculate_readiness(
        list(inmate.records.all()),
        list(inmate.behavior_reports.all()),
        list(inmate.checklist_items.all()),
        today,
    )
