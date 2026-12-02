# Django AI workspace

This Django project exposes a small API around a larger, versioned code-generation system. The repository also contains `webapp - Copy`, a separate workspace snapshot; run commands from this `webapp` directory.

## Structure

- `apps\generator` accepts generation requests and exposes job status routes.
- `apps\health` and `apps\users` provide small API endpoints.
- `core\functions\agents` contains the code-generation, debugging, fixing, and knowledge-agent implementations.
- `core\main_course` contains orchestration, provider, and task modules.
- `webapp\settings.py` configures Django and SQLite for local development.

## Local setup

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:DJANGO_SECRET_KEY = "replace-with-a-local-development-key"
python manage.py check
python manage.py runserver
```

The root route responds at `GET /`. The project flow audit dashboard is available at `/project-audit/` after starting the server. Its checklist and notes are stored in this browser's local storage and can be exported as JSON; they are not persisted in the Django database. `apps\generator\urls.py` defines generation and job-status routes under the `/api/generate/` prefix configured in `webapp\urls.py`. Generation currently starts a daemon thread, so queued work is not durable across process restarts. The checked-in settings use SQLite and are for local development, not production deployment.
