# TrackRecord design system

[The stylesheet list](../templates/core/layouts/_styles.html) links the stylesheets directly
so browsers can fetch them in parallel. The order follows the cascade.
All paths below are relative to [static/css](../static/css/).

| Module | Responsibility |
| --- | --- |
| `tokens.css` | Shared visual values |
| `base.css` | Document defaults, typography, focus and accessibility utilities |
| `layout/workspace.css` | Page container, grid, cards and detail layouts |
| `layout/navigation.css` | Header, desktop sidebar, account and mobile tabs |
| `components/controls.css` | Buttons, messages, badges and shared actions |
| `components/tables.css` | Tables and stacked mobile records |
| `components/forms.css` | Form fields, validation and log entry editor |
| `components/filters.css` | Directory filters, search, sorting and pagination |
| `components/history.css` | Entries, Markdown, attachments and timeline |
| `pages/overview.css` | Metrics, shortcuts and activity lists |

Keep responsive rules with their components. When a component extends a
layout class such as `.card`, check both sides of the layout breakpoint.
Use Django’s `static` tag for all asset URLs. Production builds add content hashes.
No build step is required.

## Choosing values

| Purpose | Use |
| --- | --- |
| Page, cards and dividers | `--bg`, `--surface`, `--border` |
| Content and supporting text | `--text`, `--muted` |
| Links and primary actions | `--accent`, with `--text-inverse` on solid fills |
| Selected items | `--accent` on `--accent-soft` |
| Open issues and validation errors | `--danger` on `--danger-soft` |
| Resolved issues and active equipment | `--ok` on `--ok-soft` |
| Repairs and removals | `--warn` on `--warn-soft` |
| Dark navigation | `--nav-*` for base, hover and current states |
| Headings | `--font-page` and `--font-section` adapt at 600px |
| Supporting text | `--font-meta` for descriptions, `--font-caption` for compact labels |
| Keyboard focus | `--focus-ring` or `--focus-ring-compact` for filters |

Prefer the general spacing scale from `--space-xs` to `--space-3xl`
(4, 8, 12, 16, 20, 24 and 32px at the default root size). Use the named
insets for existing compact layouts. Keep one-off layout measurements such
as timeline marker offsets with the component.

## Reusing components

- Use `.card` for a surface with the large radius and card shadow.
- Use `.button` for secondary actions and `.button.primary` for the main action.
  Keep the 44px minimum height. Compact filters and their dropdown toggles
  share `--filter-height` so they stay aligned.
- Use `.badge` with the status class and a translated text label. Keep the
  label visible so the status is understandable without color.
- Use `.records` with table headings and matching translated `data-label`
  values on cells for the stacked layout at 860px and below.
- Reuse the shared form and filter templates in `templates/core/components/` to retain
  field labels, keyboard navigation and validation feedback.

## Template organization

[base.html](../templates/base.html) provides the document shell for the
workspace and login page. Django authentication templates stay under
`templates/registration/`. Application templates use the `core/` namespace.

| Directory under `templates/core/` | Contents |
| --- | --- |
| `layouts/` | Stylesheet list and shared menu links |
| `components/` | Icons, common forms, filters and pagination |
| `dashboard/` | Overview, event feed and open issues |
| `machines/` | Machine list, detail and reusable machine table |
| `counterparties/` | Counterparty list and detail |
| `equipment/` | Equipment list, detail and write-off |
| `journal/` | Entry workflow, revisions and service history |

Prefix included fragments with an underscore. Keep domain-specific fragments
with their feature, even when other pages include them. Define shared menu
items and their child routes in [navigation.py](../core/templatetags/navigation.py).

## Checking changes

Change shared values in the token file. When adding a role, reference it
from the consuming component and check its default, hover, focus and error
states where applicable. Check the login, overview, directory, detail and
entry pages at phone, tablet and desktop widths. See [deployment](DEPLOY.md)
for production cache behavior.

## Django administration

The overrides in `templates/admin/` extend Django's templates. Load only
`tokens.css` and `admin.css` alongside Django's styles to preserve native
widgets, theme switching and popup forms. The dashboard groups the models
provided by Django for the current user. Keep access rules in the admin
classes and check detail page permissions before offering shortcuts.

At widths up to 1024px, list filters can collapse above the results.
At widths up to 767px, `admin-list.js` uses translated column headings
as row labels and keeps the sortable headers and selection controls.
Without JavaScript the standard table and filters remain available.
Check for clipping inside form rows as well as page overflow.
