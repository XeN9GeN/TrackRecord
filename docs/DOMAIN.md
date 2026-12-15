# Domain model

## Glossary

The Russian column is the wording used in the UI and when talking to customers.

| Term | Russian | Meaning |
|---|---|---|
| **Machine** | Машина | A railway track maintenance (tamping/lining) machine, e.g. "Duomatic 09-32 CSM №67". Identified by *model + factory number*: the number is assigned by the manufacturer and the pair never changes during the machine's life |
| **Machine model** | Модель машины | Series name, e.g. "Duomatic 09-32 CSM". Reference data |
| **Counterparty** | Контрагент | The legal entity that owns the machine (outright, leased, rented, etc.). Our customer: buys equipment from us and orders installation and maintenance |
| **Contact person** | Контактное лицо | An individual representing a counterparty: director, accountant, machine chief, crew chief, etc. A counterparty can have many |
| **Region** | Регион | Approximate location of a counterparty: "Western Kazakhstan", "Far Eastern Railway" |
| **Equipment** | Оборудование | A unit of our equipment installed on a machine. Attributes: type, serial number, production year, software version |
| **Log entry** | Запись лога | Any incoming information about a machine: text, photos, video, audio, documents. Every entry has a common header (who recorded it, when, what kind of event) |
| **Issue** | Замечание | A log entry describing a machine problem or defect. Stays open until another entry (maintenance, repair, consultation) resolves it |
| **Maintenance** | ТО (техническое обслуживание) | Scheduled or on-demand servicing of a machine |

## Entities and relationships

Columns, keys and constraints are in the [ER model](ER_MODEL.md).

```
Counterparty   1 ── * ContactPerson
Counterparty   1 ── * Machine         (current owner; a machine has at most one recorded owner at a time)
MachineModel   1 ── * Machine
Machine        1 ── * LogEntry ── * Attachment
Machine        1 ── * Equipment       (currently installed)
EquipmentType  1 ── * Equipment
```

- A machine's owner can change, but the owner may be unknown until the first ownership entry. Previous owners are visible through "Ownership change" log entries.
- Equipment can be removed and reinstalled many times, by different people and on different machines. All of it is recorded in the log.
- Equipment states: *in stock → installed → removed → … → written off* (no longer on the books).

## Log entry

**Structured header** (database columns, used for rules, filters and search):
machine, author, entry date, event date (may differ from the entry date), kind, title,
source (call, email, messenger, site visit, remote), contact person (who reported it),
machine owner at the time of the entry, issue status.

**Free text:** a description in raw Markdown, written like a messenger message; plain text is
fine. The form suggests a short skeleton per kind (e.g. for an issue: symptoms, when it happens,
what was checked). The author may amend the text later; previous versions are kept (ADR-0008).

**Attachments:** any number of photos, scans, audio, video and documents per entry.
Files are stored outside the database; the entry keeps their metadata (ADR-0007).

**Kinds and their effect on current state:**

| Kind | Russian UI label | Extra fields | Effect |
|---|---|---|---|
| Request / call / info | Обращение / звонок / информация | contact, source | machine's last contact date |
| Issue | Замечание | — | added to the machine's open issues |
| Maintenance / repair / remote consultation | ТО / ремонт / удалённая консультация | issues to resolve | resolves the selected issues |
| Equipment installation | Установка оборудования | equipment, software version | equipment is attached to the machine |
| Equipment removal | Снятие оборудования | equipment | equipment is detached from the machine |
| Equipment write-off | Списание оборудования | equipment | equipment is no longer on the books |
| Software update | Обновление ПО | equipment, software version | equipment's software version |
| Ownership change | Смена владельца | new counterparty | machine's current owner |
| Machine status change | Смена статуса машины | new status | status (in service, under repair, sold, decommissioned) |
| Document | Документ | attachments | — |

**Real-world examples:**
- A depot manager called asking how much maintenance costs (a request: no work was done, but it must be recorded).
- A mechanic sent a video of the machine stalling while moving (issue + video).
- A customer's director reported that the wiring of our system was torn out and asked for connection diagrams (issue).
- The machine was sold and our equipment was removed from it (ownership change + equipment removal).
- An engineer installed new equipment and brought back the signed acceptance certificate (installation + attachment).
- A periodic call to a customer to check the machine's current condition (request).


## Event order and integrity

Owner changes and status changes each have their own timeline per machine.
Installation, removal, write-off and software changes share one timeline per unit,
even across machines. The service rejects an event earlier than an existing change
on that timeline under the same row lock. Same-day changes follow insertion order.
The owner snapshot describes the owner at recording time. Requests may arrive late,
and the latest event date determines last contact. Maintenance may only resolve open
issues on its machine dated on or before the work. Corrections use new entries.

Run `python manage.py check_log_state` to compare current state with the log, including
equipment transitions, resolution links and contact dates. It reports record IDs and
exits nonzero on inconsistencies. Review legacy conflicts before correcting them.
The command never modifies data. Factory software before first installation is not
recoverable from the log.

Machine favorites are a private many-to-many relation between accounts and machines.
The five most recently viewed machine IDs are kept in the user's session.
