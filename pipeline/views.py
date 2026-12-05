from django.contrib import messages
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from accounts.decorators import role_required
from accounts.models import User

from .audit import log_action
from .forms import BehaviorForm, InmateForm, ProgressForm
from .models import AuditLog, BehaviorReport, Inmate, ProgressRecord, ReleaseChecklistItem
from .readiness import readiness_for

ALL_ROLES = (User.Role.ADMIN, User.Role.STAFF, User.Role.REVIEWER)
WRITE_ROLES = (User.Role.ADMIN, User.Role.STAFF)
STAGE_COUNT = len(ProgressRecord.Stage.choices)
LIST_PAGE_SIZE = 25
AUDIT_PAGE_SIZE = 50
CREATE, UPDATE, DELETE = AuditLog.Action.CREATE, AuditLog.Action.UPDATE, AuditLog.Action.DELETE


def visible_inmates(user):
    """Staff see only their own inmates. Admin and reviewer see all."""
    queryset = Inmate.objects.select_related('created_by')
    if user.role == User.Role.STAFF:
        return queryset.filter(created_by=user)
    return queryset


def editable_inmates(user):
    """Admin edits all. Staff edit only their own. Reviewers edit nothing."""
    if user.role == User.Role.ADMIN:
        return Inmate.objects.all()
    if user.role == User.Role.STAFF:
        return Inmate.objects.filter(created_by=user)
    return Inmate.objects.none()


def can_edit_inmate(user, inmate):
    return user.role == User.Role.ADMIN or (
        user.role == User.Role.STAFF and inmate.created_by_id == user.id
    )


def touch_inmate(inmate):
    """Bump the inmate's updated_at whenever one of its stage records changes."""
    inmate.save(update_fields=['updated_at'])


@role_required(*ALL_ROLES)
@require_http_methods(['GET'])
def inmate_list(request):
    query = request.GET.get('q', '').strip()
    inmates = visible_inmates(request.user)
    if query:
        inmates = inmates.filter(
            Q(first_name__icontains=query)
            | Q(last_name__icontains=query)
            | Q(inmate_number__icontains=query)
        )
    inmates = inmates.prefetch_related('records', 'behavior_reports', 'checklist_items').order_by(
        'last_name', 'first_name', 'inmate_number'
    )
    page = Paginator(inmates, LIST_PAGE_SIZE).get_page(request.GET.get('page'))
    rows = list(page.object_list)
    for inmate in rows:
        inmate.readiness = readiness_for(inmate)
        inmate.done_count = inmate.readiness['stages_done']
        inmate.percent = round(inmate.done_count / STAGE_COUNT * 100)
    page.object_list = rows
    context = {
        'inmates': page,
        'page': page,
        'q': query,
        'can_create': request.user.role in WRITE_ROLES,
    }
    return render(request, 'pipeline/inmate_list.html', context)


@role_required(*WRITE_ROLES)
@require_http_methods(['GET', 'POST'])
def inmate_create(request):
    if request.method == 'POST':
        form = InmateForm(request.POST)
        if form.is_valid():
            inmate = form.save(commit=False)
            inmate.created_by = request.user
            try:
                with transaction.atomic():
                    inmate.save()
                    log_action(request.user, CREATE, 'Inmate', inmate, inmate=inmate)
            except IntegrityError:
                # Two people saved the same inmate number at the same moment.
                form.add_error('inmate_number', 'This inmate number is already in use.')
            else:
                messages.success(request, f'{inmate.full_name} was added.')
                return redirect(inmate)
        messages.error(request, 'The inmate was not saved. Please fix the errors below.')
    else:
        form = InmateForm()
    return render(request, 'pipeline/inmate_form.html', {'form': form, 'title': 'Add inmate'})


@role_required(*ALL_ROLES)
@require_http_methods(['GET'])
def inmate_detail(request, pk):
    inmate = get_object_or_404(visible_inmates(request.user), pk=pk)
    records = {r.stage: r for r in inmate.records.select_related('recorded_by')}
    stages = [
        {'value': value, 'label': label, 'record': records.get(value)}
        for value, label in ProgressRecord.Stage.choices
    ]
    ticked = {c.item: c for c in inmate.checklist_items.all()}
    checklist = [
        {'value': value, 'label': label, 'row': ticked.get(value)}
        for value, label in ReleaseChecklistItem.Item.choices
    ]
    context = {
        'inmate': inmate,
        'stages': stages,
        'done_count': sum(1 for r in records.values() if r.status == ProgressRecord.Status.COMPLETED),
        'stage_count': STAGE_COUNT,
        'can_edit': can_edit_inmate(request.user, inmate),
        'readiness': readiness_for(inmate),
        'checklist': checklist,
        'reports': inmate.behavior_reports.select_related('reported_by')[:10],
        'report_total': inmate.behavior_reports.count(),
        'history': inmate.audit_entries.all()[:8],
    }
    return render(request, 'pipeline/inmate_detail.html', context)


@role_required(*WRITE_ROLES)
@require_http_methods(['GET', 'POST'])
def inmate_edit(request, pk):
    inmate = get_object_or_404(editable_inmates(request.user), pk=pk)
    if request.method == 'POST':
        form = InmateForm(request.POST, instance=inmate)
        if form.is_valid():
            try:
                with transaction.atomic():
                    form.save()
                    log_action(
                        request.user, UPDATE, 'Inmate', inmate, inmate=inmate,
                        detail='Changed: ' + ', '.join(form.changed_data) if form.changed_data else '',
                    )
            except IntegrityError:
                form.add_error('inmate_number', 'This inmate number is already in use.')
            else:
                messages.success(request, f'{inmate.full_name} was updated.')
                return redirect(inmate)
        messages.error(request, 'Changes were not saved. Please fix the errors below.')
    else:
        form = InmateForm(instance=inmate)
    return render(request, 'pipeline/inmate_form.html', {'form': form, 'title': 'Edit inmate'})


@role_required(*WRITE_ROLES)
@require_http_methods(['GET', 'POST'])
def inmate_delete(request, pk):
    # GET only shows the confirmation page. Nothing is deleted unless the form is POSTed.
    inmate = get_object_or_404(editable_inmates(request.user), pk=pk)
    if request.method == 'POST':
        name = inmate.full_name
        with transaction.atomic():
            log_action(request.user, DELETE, 'Inmate', inmate)
            inmate.delete()
        messages.success(request, f'{name} was deleted.')
        return redirect('pipeline:inmate_list')
    return render(request, 'pipeline/inmate_confirm_delete.html', {'inmate': inmate})


def get_record_or_404(user, pk):
    """A stage record can be changed only by someone who may edit its inmate."""
    return get_object_or_404(
        ProgressRecord.objects.select_related('inmate'),
        pk=pk,
        inmate__in=editable_inmates(user),
    )


@role_required(*WRITE_ROLES)
@require_http_methods(['GET', 'POST'])
def progress_create(request, inmate_pk):
    inmate = get_object_or_404(editable_inmates(request.user), pk=inmate_pk)
    record = ProgressRecord(inmate=inmate)
    if request.method == 'POST':
        form = ProgressForm(request.POST, instance=record)
        if form.is_valid():
            saved = form.save(commit=False)
            saved.recorded_by = request.user
            try:
                with transaction.atomic():
                    saved.save()
                    touch_inmate(inmate)
                    log_action(request.user, CREATE, 'Stage record', saved, inmate=inmate)
            except IntegrityError:
                # The same stage was saved a moment ago (for example a double click).
                form.add_error(
                    None,
                    'This stage was already recorded for this inmate. '
                    'Reload the page and edit that record instead.',
                )
            else:
                messages.success(
                    request, f'{saved.get_stage_display()} was recorded for {inmate.full_name}.'
                )
                return redirect(inmate)
        messages.error(request, 'The stage was not saved. Please fix the errors below.')
    else:
        form = ProgressForm(instance=record, initial={'stage': request.GET.get('stage')})
    context = {'form': form, 'inmate': inmate, 'title': 'Record a rehabilitation stage'}
    return render(request, 'pipeline/progress_form.html', context)


@role_required(*WRITE_ROLES)
@require_http_methods(['GET', 'POST'])
def progress_edit(request, pk):
    record = get_record_or_404(request.user, pk)
    if request.method == 'POST':
        form = ProgressForm(request.POST, instance=record)
        if form.is_valid():
            try:
                with transaction.atomic():
                    form.save()
                    touch_inmate(record.inmate)
                    log_action(request.user, UPDATE, 'Stage record', record, inmate=record.inmate)
            except IntegrityError:
                form.add_error(None, 'The stage could not be saved. Reload the page and try again.')
            else:
                messages.success(request, f'{record.get_stage_display()} was updated.')
                return redirect(record.inmate)
        messages.error(request, 'Changes were not saved. Please fix the errors below.')
    else:
        form = ProgressForm(instance=record)
    context = {'form': form, 'inmate': record.inmate, 'title': 'Edit rehabilitation stage'}
    return render(request, 'pipeline/progress_form.html', context)


@role_required(*WRITE_ROLES)
@require_http_methods(['GET', 'POST'])
def progress_delete(request, pk):
    record = get_record_or_404(request.user, pk)
    if request.method == 'POST':
        inmate = record.inmate
        label = record.get_stage_display()
        with transaction.atomic():
            log_action(request.user, DELETE, 'Stage record', record, inmate=inmate)
            record.delete()
            touch_inmate(inmate)
        messages.success(request, f'{label} record was deleted.')
        return redirect(inmate)
    return render(request, 'pipeline/progress_confirm_delete.html', {'record': record})


def get_report_or_404(user, pk):
    """A behavior report can be changed only by someone who may edit its inmate."""
    return get_object_or_404(
        BehaviorReport.objects.select_related('inmate'),
        pk=pk,
        inmate__in=editable_inmates(user),
    )


@role_required(*WRITE_ROLES)
@require_http_methods(['GET', 'POST'])
def behavior_create(request, inmate_pk):
    inmate = get_object_or_404(editable_inmates(request.user), pk=inmate_pk)
    report = BehaviorReport(inmate=inmate)
    if request.method == 'POST':
        form = BehaviorForm(request.POST, instance=report)
        if form.is_valid():
            saved = form.save(commit=False)
            saved.reported_by = request.user
            with transaction.atomic():
                saved.save()
                touch_inmate(inmate)
                log_action(
                    request.user, CREATE, 'Behavior report', saved, inmate=inmate,
                    detail=saved.summary,
                )
            messages.success(request, f'Behavior report added for {inmate.full_name}.')
            return redirect(inmate)
        messages.error(request, 'The report was not saved. Please fix the errors below.')
    else:
        form = BehaviorForm(instance=report)
    context = {'form': form, 'inmate': inmate, 'title': 'Add behavior report'}
    return render(request, 'pipeline/behavior_form.html', context)


@role_required(*WRITE_ROLES)
@require_http_methods(['GET', 'POST'])
def behavior_edit(request, pk):
    report = get_report_or_404(request.user, pk)
    if request.method == 'POST':
        form = BehaviorForm(request.POST, instance=report)
        if form.is_valid():
            with transaction.atomic():
                form.save()
                touch_inmate(report.inmate)
                log_action(
                    request.user, UPDATE, 'Behavior report', report, inmate=report.inmate,
                    detail=report.summary,
                )
            messages.success(request, 'Behavior report was updated.')
            return redirect(report.inmate)
        messages.error(request, 'Changes were not saved. Please fix the errors below.')
    else:
        form = BehaviorForm(instance=report)
    context = {'form': form, 'inmate': report.inmate, 'title': 'Edit behavior report'}
    return render(request, 'pipeline/behavior_form.html', context)


@role_required(*WRITE_ROLES)
@require_http_methods(['GET', 'POST'])
def behavior_delete(request, pk):
    report = get_report_or_404(request.user, pk)
    if request.method == 'POST':
        inmate = report.inmate
        with transaction.atomic():
            log_action(
                request.user, DELETE, 'Behavior report', report, inmate=inmate, detail=report.summary
            )
            report.delete()
            touch_inmate(inmate)
        messages.success(request, 'Behavior report was deleted.')
        return redirect(inmate)
    return render(request, 'pipeline/behavior_confirm_delete.html', {'report': report})


@role_required(*WRITE_ROLES)
@require_POST
def checklist_toggle(request, inmate_pk, item):
    """Tick or untick one release-checklist item. POST only."""
    inmate = get_object_or_404(editable_inmates(request.user), pk=inmate_pk)
    if item not in ReleaseChecklistItem.Item.values:
        raise Http404('Unknown checklist item.')
    label = ReleaseChecklistItem.Item(item).label
    with transaction.atomic():
        row, _ = ReleaseChecklistItem.objects.select_for_update().get_or_create(
            inmate=inmate, item=item, defaults={'updated_by': request.user}
        )
        row.is_done = not row.is_done
        row.completed_on = timezone.localdate() if row.is_done else None
        row.updated_by = request.user
        row.save()
        touch_inmate(inmate)
        log_action(
            request.user, UPDATE, 'Release checklist', label, inmate=inmate,
            detail='Marked done' if row.is_done else 'Marked not done',
        )
    messages.success(request, f'"{label}" marked {"done" if row.is_done else "not done"}.')
    return redirect(inmate)


@role_required(User.Role.ADMIN)
@require_http_methods(['GET'])
def audit_log(request):
    entries = AuditLog.objects.select_related('inmate')
    action = request.GET.get('action', '')
    query = request.GET.get('q', '').strip()
    if action in AuditLog.Action.values:
        entries = entries.filter(action=action)
    if query:
        entries = entries.filter(
            Q(username__icontains=query)
            | Q(object_repr__icontains=query)
            | Q(object_type__icontains=query)
            | Q(detail__icontains=query)
        )
    page = Paginator(entries, AUDIT_PAGE_SIZE).get_page(request.GET.get('page'))
    context = {
        'page': page,
        'action': action,
        'q': query,
        'actions': AuditLog.Action.choices,
    }
    return render(request, 'pipeline/audit_log.html', context)
