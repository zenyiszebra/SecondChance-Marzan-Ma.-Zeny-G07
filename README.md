# SecondChance: Breaking Beyond the Bars

A rehabilitation progress tracking system. Correctional staff record each inmate's progress
through six rehabilitation stages, and the system turns it into a measurable Readiness Score
for release-preparation decisions.

Built with full-stack Django (templates), PostgreSQL on Supabase, and Bootstrap 5.

## Live site (Project Development 4)

**Deployment Link:** https://secondchance-marzan.onrender.com

The site runs on Render (free web service, gunicorn + WhiteNoise) with a Supabase PostgreSQL
database. Free hosting sleeps when unused, so the first page load can take up to a minute.

**Test accounts** (test passwords only, made by `python manage.py seed_demo`)

| Role | Username | Password |
|---|---|---|
| Admin | `admin_demo` | `SecondChance#Test2026` |
| Staff | `staff_demo` | `SecondChance#Test2026` |
| Staff (second, to show that staff only see their own inmates) | `staff_demo2` | `SecondChance#Test2026` |
| Reviewer | `reviewer_demo` | `SecondChance#Test2026` |

About 60 sample inmates are loaded, split between the staff accounts.

## Deployment steps I followed
1. **Production settings** (branch `deploy/production-settings`): `DEBUG` off by default, secrets
   read only from environment variables, `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` read from the
   environment (and from Render's own host name), WhiteNoise for static files, `STATIC_ROOT`,
   secure cookies, HTTPS redirect, and `gunicorn` + `whitenoise` added to `requirements.txt`.
2. **Database:** the same Supabase PostgreSQL project (Session pooler connection string) is used
   by the hosted site. `python manage.py migrate` is run on every build, so all migrations are
   applied to the hosted database.
3. **Render web service** created from the `main` branch of this repository:
   - Build command: `bash build.sh` (pip install, `collectstatic`, `migrate`)
   - Start command: `gunicorn secondchance.wsgi:application --workers 2 --threads 2 --timeout 120`
   - Environment variables: `DJANGO_SECRET_KEY` (a new key made only for the site),
     `DJANGO_DEBUG=False`, `DATABASE_URL`, `DJANGO_ALLOWED_HOSTS`,
     `DJANGO_CSRF_TRUSTED_ORIGINS`, `PYTHON_VERSION=3.12.8`
4. **Demo data:** `python manage.py seed_demo` creates one account per role and the sample
   inmates (it can be run again safely).
5. **Checked in a private window:** HTTPS opens with no hosting login, login works for every role,
   the pipeline, readiness score, behavior reports, checklist and audit log work, and an invalid
   URL shows the custom 404 page.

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

## Remaining features (Project Development 4)
- **Release Readiness Score (0 to 100):** 50% rehabilitation stages completed, 30% release
  checklist, 20% conduct from behavior reports in the last 180 days. Shown on each inmate page and
  in the inmate list.
- **Behavior reports:** positive conduct, observation, or incident, with date and summary. Same
  access rules as stage records (staff own inmates, admin all, reviewer read-only).
- **Release preparation checklist:** six items per inmate, ticked and unticked with a button.
- **Audit log:** every create, update and delete is recorded with who and when. Admin only
  (`/pipeline/audit/`). Each inmate page also shows its recent history.
- **Sample data:** `python manage.py seed_demo`.
- **Profile photo** is stored in the database, so it survives redeploys.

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
- **To see the custom 404 page locally:** set `DJANGO_DEBUG=False` and `DJANGO_FORCE_HTTPS=False`
  in `.env`, then run `python manage.py collectstatic --noinput` and `python manage.py runserver --insecure`.
- **Hosted site is slow on the first load:** Render's free service sleeps when unused. Wait up to a
  minute and refresh.

## Main pages
`/` home, `/register/`, `/login/`, `/dashboard/` (role redirect), `/profile/`,
`/pipeline/` (inmate list), `/pipeline/inmates/new/`, `/pipeline/inmates/<id>/`,
`/pipeline/audit/` (admin only)

## Secrets
`.env`, `venv/`, and `__pycache__/` are in `.gitignore`. Only `.env.example` is committed.
