# SecondChance: Breaking Beyond the Bars

A rehabilitation progress tracking system. Correctional staff record each inmate's progress
through six rehabilitation stages, and the system turns it into a measurable Readiness Score
for release-preparation decisions.

Built with full-stack Django (templates), PostgreSQL on Supabase, and Bootstrap 5.

## Core feature (Project Development 2): Rehabilitation Pipeline

The pipeline is the main thing SecondChance exists to do. It works end to end through the
database, the Django backend, and the templates.

**What users can do**
- **Inmate records:** add, view, search, edit, and delete inmate records (inmate number, name,
  date of birth, sentence dates, status, notes).
- **Six-stage pipeline:** for each inmate, record progress on Initial Assessment, Education,
  Skills Training, Counseling, Work Program, and Release Preparation (status, hours, completion
  date, remarks). Each inmate page shows the six stages and a completion progress bar.

**Validation and business rules**
- Inmate number must be unique. Date of birth must be in the past. Sentence end must be after
  sentence start.
- One record per stage per inmate. A completed stage needs a completion date that is not in the
  future and not before the sentence start. Only completed stages can have a completion date.
- Clear success and error messages on every form.

**Data and relationships (PostgreSQL / Supabase)**
- `Inmate.created_by` is a ForeignKey to the user who added the inmate.
- `ProgressRecord.inmate` is a ForeignKey to `Inmate`, and `ProgressRecord.recorded_by` is a
  ForeignKey to the user who recorded the stage.

**Roles**
| Role | Access |
|---|---|
| Staff | Create, view, edit, and delete only their own inmates and stage records |
| Admin | View and manage all inmates and stage records |
| Reviewer | Read-only access to all inmates and stage records |

Each role's dashboard shows the pipeline: staff see their own counts and recent inmates,
admins see system-wide totals, reviewers see a read-only summary.

## Standard features (Project Development 1)
Registration, login/logout, role-based dashboards, and user profile all still work.

## Setup
```bash
git clone <your-repo-url>
cd <repo-folder>
python -m venv venv
venv\Scripts\activate          # Windows   (macOS/Linux: source venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env         # macOS/Linux: cp .env.example .env
```
Edit `.env`: set `DJANGO_SECRET_KEY` and `DATABASE_URL` (Supabase Session pooler string or a local
PostgreSQL URL).

```bash
python manage.py migrate
python manage.py createsuperuser      # becomes the Admin account
python manage.py runserver
```
Open http://127.0.0.1:8000/.

## Running the tests
```bash
python manage.py test
```
This runs every test in `accounts/tests.py` and `pipeline/tests.py`. All of them must pass
(`OK` at the end). Django creates a temporary test database, so the database user needs
permission to create a database. If your Supabase user cannot, run the tests against a throwaway
SQLite file instead (nothing in `.env` changes):

```bash
set DATABASE_URL=sqlite:///test_db.sqlite3          # Windows (macOS/Linux: export DATABASE_URL=...)
python manage.py test
```

What the tests cover: valid and invalid input, login required, blocked access to another user's
records, role checks, CSRF, POST-only deletes, custom 404 page, database constraints, and
duplicate-submission handling.

## Hardening (Project Development 3)
No new features. The existing features were made harder to break:
- **Validation:** server-side rules in forms and models, plus database `CheckConstraint`s
  (sentence end after start, hours 0 to 5000, completion date only on completed stages).
- **Error pages:** custom `404.html` and `500.html` in `templates/`. These show only when
  `DJANGO_DEBUG=False` in `.env` (the default). Invalid IDs return 404, never a crash.
- **Access control:** every view needs login, roles are checked in the view, and staff can reach
  only their own records by ID. Deleting needs a confirmation page and a POST with a CSRF token.
- **Data integrity:** saves that touch more than one table use `transaction.atomic()`, forms
  redirect after POST, and double-clicks are blocked in the browser and handled on the server.
- **PD2 issue ISS-03:** users who own records cannot be deleted in Admin. Use the
  "Deactivate selected users" action instead.

## Troubleshooting
- **Cannot connect to the database:** open the Supabase dashboard and wait until the project
  status is Healthy (a free project pauses or becomes Unhealthy), then run the command again.
- **To see the custom 404 page locally:** set `DJANGO_DEBUG=False` in `.env`, then run
  `python manage.py runserver --insecure` so the CSS still loads.

## Main pages
`/` home, `/register/`, `/login/`, `/dashboard/` (role redirect), `/profile/`,
`/pipeline/` (inmate list), `/pipeline/inmates/new/`, `/pipeline/inmates/<id>/`

## Secrets
`.env`, `venv/`, and `__pycache__/` are in `.gitignore`. Only `.env.example` is committed.
