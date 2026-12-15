from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO
from threading import Barrier

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connections
from django.utils import timezone

from core.models import Equipment, LogEntry, LogKind, MachineStatus
from core.services import create_log_entry


def test_chronology(engineer, machine, equipment, counterparty, other_counterparty):
    yesterday = timezone.localdate() - timedelta(days=1)

    def record(kind, **kwargs):
        return create_log_entry(author=engineer, machine=machine, kind=kind, title="Event", **kwargs)

    record(LogKind.OWNERSHIP_CHANGE, new_owner=counterparty)
    record(LogKind.STATUS_CHANGE, new_status=MachineStatus.IN_SERVICE, event_date=yesterday)
    record(LogKind.STATUS_CHANGE, new_status=MachineStatus.UNDER_REPAIR)
    record(LogKind.EQUIPMENT_INSTALL, equipment=equipment, software_version="1")
    record(LogKind.SOFTWARE_UPDATE, equipment=equipment, software_version="3")
    issue = record(LogKind.ISSUE)
    for kind, fields in [
        (LogKind.STATUS_CHANGE, {"new_status": MachineStatus.SOLD}),
        (LogKind.OWNERSHIP_CHANGE, {"new_owner": other_counterparty}),
        (LogKind.SOFTWARE_UPDATE, {"equipment": equipment, "software_version": "2"}),
        (LogKind.EQUIPMENT_REMOVAL, {"equipment": equipment}),
        (LogKind.MAINTENANCE, {"resolves": [issue]}),
    ]:
        with pytest.raises(ValidationError):
            record(kind, event_date=yesterday, **fields)
    assert LogEntry.objects.count() == 6
    record(LogKind.REQUEST, event_date=yesterday)
    record(LogKind.MAINTENANCE, resolves=[issue])
    record(LogKind.EQUIPMENT_REMOVAL, equipment=equipment)
    with pytest.raises(ValidationError):
        create_log_entry(author=engineer, title="Old", kind=LogKind.EQUIPMENT_WRITE_OFF,
                         equipment=equipment, event_date=yesterday)
    call_command("check_log_state")
    Equipment.objects.filter(pk=equipment.pk).update(software_version="2")
    output = StringIO()
    with pytest.raises(CommandError):
        call_command("check_log_state", stderr=output)
    assert "software_version" in output.getvalue()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("resolve", [False, True])
def test_concurrent_transitions(engineer, machine, other_machine, equipment, resolve):
    barrier = Barrier(2)
    if resolve:
        issue = create_log_entry(author=engineer, machine=machine, kind=LogKind.ISSUE, title="Fault")

    def submit(target):
        try:
            barrier.wait(timeout=10)
            fields = (dict(machine=machine, kind=LogKind.MAINTENANCE, resolves=[issue]) if resolve else
                      dict(machine=target, kind=LogKind.EQUIPMENT_INSTALL, equipment=equipment))
            create_log_entry(author=engineer, title="Concurrent", **fields)
            return True
        except ValidationError:
            return False
        finally:
            connections.close_all()

    with ThreadPoolExecutor(2) as pool:
        assert sum(pool.map(submit, [machine, other_machine])) == 1
    assert LogEntry.objects.filter(title="Concurrent").count() == 1
    call_command("check_log_state")


def test_missing_resolution_target_and_legacy_conflict(engineer, machine):
    with pytest.raises(ValidationError):
        create_log_entry(author=engineer, machine=machine, kind=LogKind.MAINTENANCE,
                         title="Missing target", resolves=[LogEntry(pk=9999999)])
    assert not LogEntry.objects.exists()
    create_log_entry(author=engineer, machine=machine, kind=LogKind.STATUS_CHANGE,
                     title="Repair", new_status=MachineStatus.UNDER_REPAIR)
    # Simulate a pre-validation record and a mismatch in the materialized state.
    LogEntry.objects.create(author=engineer, machine=machine, kind=LogKind.STATUS_CHANGE,
                            title="Legacy", new_status=MachineStatus.IN_SERVICE,
                            event_date=timezone.localdate() - timedelta(days=1))
    output = StringIO()
    with pytest.raises(CommandError):
        call_command("check_log_state", stderr=output)
    assert "out-of-order" in output.getvalue()
    assert f"Machine #{machine.pk}: status" in output.getvalue()
    machine.refresh_from_db()
    assert machine.status == MachineStatus.UNDER_REPAIR
