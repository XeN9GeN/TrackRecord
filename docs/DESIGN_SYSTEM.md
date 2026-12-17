# TrackRecord design system

The standard interface loads [tokens.css](../static/css/tokens.css) before
[app.css](../static/css/app.css) in [base.html](../templates/base.html).
The first file defines shared CSS custom properties. The second applies them
to components and handles layout. Both files work without a build step.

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
- Reuse the shared form and filter templates in `templates/core/` to retain
  field labels, keyboard navigation and validation feedback.

## Checking changes

Change shared values in the token file. When adding a role, reference it
from the consuming component and check its default, hover, focus and error
states where applicable. Check the login, overview, directory, detail and
entry pages at phone, tablet and desktop widths. Update the stylesheet
revisions in `base.html` when changing the files.
