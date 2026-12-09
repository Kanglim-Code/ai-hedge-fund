# Production secrets

Keep login credentials and broker/exchange API keys outside Git. The backend reads them from the process environment.

1. On the server, create `/etc/ai-finance/finance.env` from `finance.env.example` and set ownership to `root:root`, mode `600`.
2. Add `EnvironmentFile=/etc/ai-finance/finance.env` to the FastAPI systemd unit.
3. Set `APP_INITIAL_PASSWORD` only for the first start. After `auth.json` exists, remove that line from the environment file. Password changes are persisted as a scrypt hash in `/var/lib/ai-finance/auth.json`.
4. Restrict Bithumb and Kiwoom keys to **read-only/account inquiry** and provider-supported source-IP allowlisting (`213.35.124.14`) where available. Never enable order or withdrawal permissions.
5. Reload and restart with `sudo systemctl daemon-reload && sudo systemctl restart <service>`.

The automatic Git deployment can update code without transferring secrets: systemd injects the same protected environment file into every new release. Back up `/var/lib/ai-finance/auth.json` with the database, but never copy either file into the repository or deployment logs.