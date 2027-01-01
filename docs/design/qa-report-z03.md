# Z-03 banknote light: QA report

Branch `feature/Z-03-banknote-style`. The new look of the website, the sign-in pages and every web
screen: [Look and movement](banknote-light.md). Frontend and design system only: no API, database
or mobile change.

## Method

- Production builds served with `next start` (and once as the standalone server of the Docker
  image), Django on gunicorn, Postgres 16 and Redis, the test-run seed with its scenario
  organisation.
- Every page opened in Chromium as its own user: 156 organisation pages, 85 pages with an id or a
  report, 20 practice, 21 console, 10 portal and 8 employee pages, and the website in both
  languages; at 1440, 1024, 768, 390 and 360 px; English and French; light and dark. Each load
  recorded crashes, console errors, 5xx answers and sideways overflow, and the pictures were looked
  at.
- axe (WCAG 2.1 A/AA and best practices) on all 156 organisation pages in light and dark at 1280 px
  and in light at 360 px, and on the practice, console, portal and employee pages.
- Unit tests, types, ESLint, Stylelint, Prettier, contrast and text checks, and both Playwright
  suites, each compared with the branch this one starts from (`d809e578`).

## Results

| Check | Result |
| --- | --- |
| Crashes, 5xx, sideways overflow on the pages above | 0 |
| Contrast findings (axe), light and dark | 0 |
| Contrast pairs (4.5 : 1) | light 161/161, dark 160/160, website 16/16 |
| `@numo9/ui` tests | 612 pass |
| Frontend unit tests | 2 874 pass (the two scans of `no-work-screen-banners` only on their own: they exceed their time limit when the whole suite runs on the QA machine) |
| Website Playwright suite | 168 of 173; the other 5 fail on the starting branch too (it has 10) |
| App Playwright suite | 673 of 776; the other 103 fail on the starting branch too, most of them written for the shell before Z-02 |
| JavaScript of the home page | 154 kB (budget 170 kB) |

## Found by the checks and fixed

- **Long lists**: a list settling to its height passed the full length of its rows, so a list of
  1 000 drew all of them for a moment (0.6 s). The height is now capped while it glides (0.2 s in all).
- **A dialog reopened at once** lay under its own veil and could not be clicked. Closing movements
  have their own keyframes now, and the veil leaves last.
- **Stepped-back content is inert**: Tab and screen readers no longer wander into what is dimmed.
- **Green, amber and blue text** was 4.3 : 1 on tinted rows; one step darker on the web.
- **Home page scripts**: 178 kB with the contact form's code in them; the product notes and papers
  are made on the server now.
- **First click on Save draft** in the document editors was lost to a line that moved the page.
- **Reduced motion**: transitions are fully off; a 0.01 ms one let colours arrive one level of the
  page per frame.
- **Console › Practices** crashed in production builds: its texts have a module of their own.

## Known, not caused by Z-03

- `lint:logical`: 355 physical-side classes in 71 files, the same as before.
- The 5 website and 103 app browser tests above describe earlier versions of the pages.
- `label-content-name-mismatch` on KPI cards, statutory holidays and the sales and purchases tiles.
- Screenshot baselines (`@visual`) show the old look until the *Visual baselines* workflow runs.
