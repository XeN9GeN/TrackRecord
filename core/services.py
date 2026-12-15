"""The only place where machine and equipment state changes (ADR-0002)."""

import datetime
import unicodedata

from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone
from django.utils.translation import gettext as _

from .attachments import attachment_transaction, check_attachment_quota, prepare_attachments, save_attachments
from .models import (
    EQUIPMENT_KINDS,
    TEXT_MAX_LENGTH,
    Equipment,
    EquipmentState,
    IssueStatus,
    LogEntry,
    LogEntryRevision,
    LogKind,
    LogSource,
    Machine,
)


def normalize_text(text):
    """Line endings to \\n, Unicode NFC, no trailing spaces on lines, no blank lines around (ADR-0008)."""
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    text = unicodedata.normalize("NFC", text)
    return "\n".join(line.rstrip() for line in text.split("\n")).strip("\n")


def create_log_entry(
    *,
    author,
    kind,
    title,
    machine=None,
    text="",
    event_date=None,
    source=LogSource.OTHER,
    contact=None,
    equipment=None,
    software_version=None,
    new_owner=None,
    new_status=None,
    resolves=(),
    extra=None,
    attachments=(),
):
    """Record an entry and apply its effect on current state in one transaction.

    Affected machine, equipment and resolved issues are locked with SELECT ... FOR UPDATE,
    so concurrent entries cannot install one unit on two machines or resolve an issue twice.
    Raises ValidationError if the entry is not allowed in the current state.
    """
    kind = LogKind(kind)
    title = _clean_title(title)
    text = _clean_text(text)
    event_date = event_date or timezone.localdate()
    software_version = software_version.strip() if software_version else None

    if event_date > timezone.localdate():
        raise ValidationError(_("Event date cannot be in the future."))
    _reject_unused_fields(
        kind,
        equipment=equipment,
        software_version=software_version,
        new_owner=new_owner,
        new_status=new_status,
        resolves=resolves,
    )
    attachments = prepare_attachments(attachments)

    with attachment_transaction() as stored_keys:
        check_attachment_quota(author, attachments)
        if machine is not None:
            machine = Machine.objects.select_for_update().get(pk=machine.pk)
        elif kind != LogKind.EQUIPMENT_WRITE_OFF:
            raise ValidationError(_("Machine is required."))
        if equipment is not None:
            equipment = Equipment.objects.select_for_update().get(pk=equipment.pk)
        elif kind in EQUIPMENT_KINDS:
            raise ValidationError(_("Equipment is required."))

        # Check after locking the affected rows, including moves between machines.
        if equipment is not None:
            _check_date(LogEntry.objects.filter(equipment=equipment), event_date)
        elif kind in (LogKind.STATUS_CHANGE, LogKind.OWNERSHIP_CHANGE):
            _check_date(machine.log_entries.filter(kind=kind), event_date)

        entry = LogEntry(
            machine=machine,
            author=author,
            kind=kind,
            title=title,
            text=text,
            event_date=event_date,
            source=source,
            contact=contact,
            owner_snapshot=machine.current_owner if machine else None,
            equipment=equipment,
            extra=extra or {},
        )
        machine_fields = []
        issues = []

        match kind:
            case LogKind.REQUEST:
                contact_at = _event_moment(event_date)
                if machine.last_contact_at is None or contact_at > machine.last_contact_at:
                    machine.last_contact_at = contact_at
                    machine_fields = ["last_contact_at"]
            case LogKind.ISSUE:
                entry.is_issue = True
                entry.issue_status = IssueStatus.OPEN
            case LogKind.MAINTENANCE:
                issues = _lock_open_issues(machine, resolves, event_date)
            case _ if kind in EQUIPMENT_KINDS:
                _apply_equipment_transition(entry, equipment, machine, software_version)
            case LogKind.OWNERSHIP_CHANGE:
                if new_owner is None:
                    raise ValidationError(_("New owner is required."))
                if new_owner.pk == machine.current_owner_id:
                    raise ValidationError(_("This counterparty already owns the machine."))
                entry.new_owner = new_owner
                machine.current_owner = new_owner
                machine_fields = ["current_owner"]
            case LogKind.STATUS_CHANGE:
                if new_status not in Machine.Status.values:
                    raise ValidationError(_("New status is required."))
                if new_status == machine.status:
                    raise ValidationError(_("The machine already has this status."))
                entry.new_status = new_status
                machine.status = new_status
                machine_fields = ["status"]

        entry.save()
        if machine_fields:
            machine.save(update_fields=machine_fields)
        if equipment is not None:
            equipment.save(update_fields=["state", "current_machine", "software_version"])
        now = timezone.now()
        for issue in issues:
            issue.issue_status = IssueStatus.RESOLVED
            issue.resolved_by = entry
            issue.resolved_at = now
            issue.save(update_fields=["issue_status", "resolved_by", "resolved_at"])
        save_attachments(entry, author, attachments, stored_keys)
        return entry


def _check_date(history, event_date):
    if history.filter(event_date__gt=event_date).exists():
        raise ValidationError(_("A later change already exists. Check the event date and record corrections as new changes."))


def _lock_open_issues(machine, resolves, event_date):
    issue_ids = [issue.pk for issue in resolves]
    issues = list(LogEntry.objects.select_for_update().filter(pk__in=issue_ids).order_by("pk"))
    if None in issue_ids or len(issues) != len(issue_ids):
        raise ValidationError(_("One of the selected issues does not exist."))
    for issue in issues:
        if issue.event_date > event_date:
            raise ValidationError(_("Maintenance cannot precede the issue it resolves."))
        if issue.machine_id != machine.pk or not issue.is_open_issue:
            raise ValidationError(_("“%(title)s” is not an open issue of this machine.") % {"title": issue.title})
    return issues


def _apply_equipment_transition(entry, equipment, machine, software_version):
    match entry.kind:
        case LogKind.EQUIPMENT_INSTALL:
            if equipment.state not in (EquipmentState.IN_STOCK, EquipmentState.REMOVED):
                raise ValidationError(
                    _("%(equipment)s cannot be installed: it is %(state)s.")
                    % {"equipment": equipment, "state": equipment.get_state_display()}
                )
            entry.software_version = software_version or equipment.software_version
            equipment.state = EquipmentState.INSTALLED
            equipment.current_machine = machine
            equipment.software_version = entry.software_version
        case LogKind.EQUIPMENT_REMOVAL:
            _require_installed_on(equipment, machine)
            equipment.state = EquipmentState.REMOVED
            equipment.current_machine = None
        case LogKind.EQUIPMENT_WRITE_OFF:
            if equipment.state == EquipmentState.WRITTEN_OFF:
                raise ValidationError(_("%(equipment)s is already written off.") % {"equipment": equipment})
            if equipment.state == EquipmentState.INSTALLED or machine is not None:
                # Installed equipment is written off together with its machine (ADR-0011).
                _require_installed_on(equipment, machine)
            equipment.state = EquipmentState.WRITTEN_OFF
            equipment.current_machine = None
        case LogKind.SOFTWARE_UPDATE:
            _require_installed_on(equipment, machine)
            if not software_version:
                raise ValidationError(_("Software version is required."))
            if software_version == equipment.software_version:
                raise ValidationError(_("This software version is already installed."))
            entry.software_version = software_version
            equipment.software_version = software_version


def can_amend(user, entry):
    return (
        user.is_active and user.has_perm("core.change_logentry")
        and (user.is_superuser or entry.author_id == user.pk)
    )


def amend_log_entry(entry, *, editor, title, text, attachments=()):
    """Amend title and text with revision history, and append any new attachments.

    The author needs change_logentry permission; a superuser may amend any entry.
    Returns True if anything changed.
    """
    if not can_amend(editor, entry):
        raise PermissionDenied
    title = _clean_title(title)
    text = _clean_text(text)
    attachments = prepare_attachments(attachments)

    with attachment_transaction() as stored_keys:
        check_attachment_quota(editor, attachments)
        entry = LogEntry.objects.select_for_update().get(pk=entry.pk)
        if not can_amend(editor, entry):
            raise PermissionDenied
        text_changed = title != entry.title or text != entry.text
        if not text_changed and not attachments:
            return False
        now = timezone.now()
        updated_fields = ["edited_at"]
        if text_changed:
            LogEntryRevision.objects.create(
                log_entry=entry, title=entry.title, text=entry.text, edited_by=editor, edited_at=now
            )
            entry.title = title
            entry.text = text
            updated_fields.extend(["title", "text"])
        save_attachments(entry, editor, attachments, stored_keys)
        entry.edited_at = now
        entry.save(update_fields=updated_fields)
        return True


def _clean_title(title):
    title = " ".join(normalize_text(title).split())
    if not title:
        raise ValidationError(_("Title is required."))
    return title


def _clean_text(text):
    text = normalize_text(text)
    if len(text) > TEXT_MAX_LENGTH:
        raise ValidationError(_("Text is too long."))
    return text


def _event_moment(event_date):
    """Now for today's events, otherwise the start of the event day: an entry made later keeps its real date."""
    if event_date == timezone.localdate():
        return timezone.now()
    return timezone.make_aware(datetime.datetime.combine(event_date, datetime.time.min))


def _require_installed_on(equipment, machine):
    if machine is None or equipment.current_machine_id != machine.pk:
        raise ValidationError(_("%(equipment)s is not installed on this machine.") % {"equipment": equipment})


def _reject_unused_fields(kind, **fields):
    used = {
        "equipment": kind in EQUIPMENT_KINDS,
        "software_version": kind in (LogKind.EQUIPMENT_INSTALL, LogKind.SOFTWARE_UPDATE),
        "new_owner": kind == LogKind.OWNERSHIP_CHANGE,
        "new_status": kind == LogKind.STATUS_CHANGE,
        "resolves": kind == LogKind.MAINTENANCE,
    }
    for name, value in fields.items():
        if value and not used[name]:
            raise ValueError(f"{name} is not used by {kind} entries")
