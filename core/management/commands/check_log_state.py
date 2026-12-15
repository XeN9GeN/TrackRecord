"""Compare current state with committed events in one consistent snapshot."""

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone

from core.models import EQUIPMENT_KINDS, Equipment, EquipmentState, LogEntry, LogKind, Machine, MachineStatus


class Command(BaseCommand):
    help = "Report inconsistent log transitions and current state without modifying records."

    def handle(self, *args, **options):
        if connection.in_atomic_block:
            return self.check_state()
        with transaction.atomic():
            # A concurrent write must not appear between reading events and current rows.
            with connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            self.check_state()

    def check_state(self):
        errors = 0

        def report(obj, reason):
            nonlocal errors
            errors += 1
            self.stderr.write(f"{obj._meta.object_name} #{obj.pk}: {reason}")

        owners, statuses, contacts, units, versions, dates = {}, {}, {}, {}, {}, {}
        stock = (EquipmentState.IN_STOCK, None)
        entries = LogEntry.objects.order_by("pk").only(
            "kind", "machine_id", "equipment_id", "new_owner_id", "new_status", "software_version",
            "event_date", "is_issue", "resolved_by", "resolved_by__machine_id",
            "resolved_by__kind", "resolved_by__event_date",
        ).select_related("resolved_by")
        for entry in entries.iterator():
            machine, unit, kind = entry.machine_id, entry.equipment_id, entry.kind
            if entry.is_issue != (kind == LogKind.ISSUE):
                report(entry, "issue flag differs from kind")
            resolution = entry.resolved_by
            if resolution and (resolution.kind != LogKind.MAINTENANCE or resolution.machine_id != machine
                               or resolution.event_date < entry.event_date or resolution.pk <= entry.pk):
                report(entry, "invalid resolution")
            if kind == LogKind.REQUEST:
                contacts[machine] = max(contacts.get(machine, entry.event_date), entry.event_date)
            if kind in EQUIPMENT_KINDS or kind in (LogKind.STATUS_CHANGE, LogKind.OWNERSHIP_CHANGE):
                key = ("unit", unit) if unit else (kind, machine)
                if dates.get(key, entry.event_date) > entry.event_date:
                    report(entry, "out-of-order state change")
                dates[key] = max(dates.get(key, entry.event_date), entry.event_date)
            if kind == LogKind.OWNERSHIP_CHANGE:
                owners[machine] = entry.new_owner_id
            elif kind == LogKind.STATUS_CHANGE:
                statuses[machine] = entry.new_status
            elif kind in EQUIPMENT_KINDS:
                state, installed_on = units.get(unit, stock)
                if kind == LogKind.EQUIPMENT_INSTALL:
                    if state not in (EquipmentState.IN_STOCK, EquipmentState.REMOVED):
                        report(entry, "invalid installation")
                    units[unit] = (EquipmentState.INSTALLED, machine)
                    versions[unit] = entry.software_version
                elif kind == LogKind.EQUIPMENT_WRITE_OFF:
                    if state == EquipmentState.WRITTEN_OFF or installed_on != machine:
                        report(entry, "invalid write-off")
                    units[unit] = (EquipmentState.WRITTEN_OFF, None)
                elif installed_on != machine:
                    report(entry, "equipment was not installed on this machine")
                elif kind == LogKind.EQUIPMENT_REMOVAL:
                    units[unit] = (EquipmentState.REMOVED, None)
                else:
                    versions[unit] = entry.software_version

        for machine in Machine.objects.order_by("pk").iterator():
            if machine.current_owner_id != owners.get(machine.pk):
                report(machine, "current_owner")
            if machine.status != statuses.get(machine.pk, MachineStatus.UNKNOWN):
                report(machine, "status")
            contact = timezone.localdate(machine.last_contact_at) if machine.last_contact_at else None
            if contact != contacts.get(machine.pk):
                report(machine, "last_contact_at")
        for unit in Equipment.objects.order_by("pk").iterator():
            if (unit.state, unit.current_machine_id) != units.get(unit.pk, stock):
                report(unit, "state or current_machine")
            # Stock may have a factory version before the first installation.
            if unit.pk in versions and unit.software_version != versions[unit.pk]:
                report(unit, "software_version")
        if errors:
            raise CommandError(f"Found {errors} log inconsistencies.")
        self.stdout.write("Log state verified.")
