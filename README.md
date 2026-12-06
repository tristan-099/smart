# SMART web app

This is the browser-based version of the SMART grade calculator. Users can register, log in, and keep their own grades. It is separate from the original Tkinter desktop app and starts with an empty database.

## Run locally

From this directory in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:SECRET_KEY = (& python -c "import secrets; print(secrets.token_hex(32))")
python -m flask --app app run
```

Open `http://127.0.0.1:5000`. This local address is only reachable on your computer.

## Publish a public link with Render

1. Put the `smart_web` folder in a GitHub repository. Do not commit `.env` files, secrets, or database files.
2. In Render, create a **Web Service** connected to that repository and set its root directory to `smart_web`.
3. Use `pip install -r requirements.txt` as the build command and `gunicorn app:app` as the start command.
4. Add environment variables:
   - `SECRET_KEY`: generate a long random value and keep it private.
   - `SESSION_COOKIE_SECURE`: `1`.
   - `DATABASE_PATH`: `/var/data/smart_users.db`.
5. Attach persistent storage mounted at `/var/data`. Without persistent storage, user accounts and grades may be lost when the service is replaced or restarted. Check the host's current plan and storage requirements.
6. Deploy. The hosting service will give you an HTTPS URL you can share; anyone with it can open the site and create an account.

The public deployment is independent of the desktop app and its `smart_users.db`; existing local accounts and grades are not copied.
