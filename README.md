# Builder: multi-tenant website builder

Django 5 + django-tenants (one Postgres schema per site) + Docker.

## Environments

| Env | Purpose | Script | Compose | Settings | Env file |
|---|---|---|---|---|---|
| local | your machine, autoreload | `scripts/local.sh` | `docker-compose.local.yml` | `config.settings.local` | `.envs/.local` |
| dev | shared development server | `scripts/dev.sh` | `docker-compose.production.yml` | `config.settings.dev` | `.envs/.dev` |
| production | live | `scripts/production.sh` | `docker-compose.production.yml` | `config.settings.production` | `.envs/.production` |

Copy each `.envs/.<env>.example` to `.envs/.<env>` and fill it in. Real env files are git-ignored.

```sh
./scripts/local.sh up                 # http://localhost:8000  (mail: http://localhost:8025)
./scripts/local.sh site acme acme.localhost "Acme Co"   # -> http://acme.localhost:8000
./scripts/local.sh superuser          # platform super admin
./scripts/local.sh test
./scripts/local.sh help

./scripts/dev.sh deploy               # build -> migrate -> rolling restart
./scripts/production.sh deploy
```

## Layout

```
apps/
  accounts/   email-based User model (public + every tenant schema)
  portal/     super admin portal: email + password + emailed OTP, brute-force protection
  tenants/    Tenant + Domain models, create_site / ensure_public_tenant commands
  core/       landing page, health check, tenant site views
config/settings/  base, local, dev, production
config/urls/      public (platform domain), tenant (site domains)
docker/local/django/        Dockerfile, entrypoint.sh, start.sh
docker/production/django/   Dockerfile (multi-stage), entrypoint.sh, start.sh, migrate.sh
docker/production/nginx/    nginx.conf, templates/, certs/ (TLS, git-ignored)
scripts/                    local.sh, dev.sh, production.sh
```

## Deploys (near-zero downtime)

`deploy` builds the image while the old container serves, runs migrations, starts a new
container next to the old one, waits for its health check, then drains the old one
(gunicorn finishes in-flight requests; nginx retries on the new one). Tested: 842/842
requests succeeded across two deploys under load.

Migrations run while the old code is still live, so keep them backward compatible:
add columns nullable or with a default, and drop or rename only in a later release.

## Security

**Network.** Only nginx publishes ports (80, 443). Postgres and Django have no published
ports. Postgres is on an `internal` Docker network with no internet access. Locally,
everything binds to `127.0.0.1`. Never add `ports:` to `db` or `web`: Docker-published
ports bypass ufw/firewalld.

**Containers.** Non-root user, read-only filesystem, all Linux capabilities dropped,
`no-new-privileges`.

**Django.** HSTS, secure + HttpOnly cookies, `X-Frame-Options: DENY`, CSRF. The admin
lives at a secret path (`DJANGO_ADMIN_URL`). Production refuses to boot with a weak
secret key or the default admin path.

**Super admin portal** (`/portal/`, linked from the landing page footer):

1. Email + password, superusers only. The same generic error for every failure, so
   attackers can't tell which emails exist.
2. A 6-digit OTP is emailed. It is stored as an HMAC hash, expires in 5 minutes, works
   once, and allows 5 tries before the user must restart. Resends wait 60s, max 3
   codes per 15 minutes.
3. Django admin's own login is redirected to the portal, so OTP can't be bypassed.
   Tenant sites expose no admin.

**Brute-force layers.** Tune them in `PORTAL_SECURITY` in `config/settings/base.py`.

| Layer | Rule |
|---|---|
| nginx | login endpoints: 10 requests/min per IP (burst 5) -> 429; whole site: 20 req/s per IP; 50 connections per IP |
| IP block | 10 failures (password or OTP) in 15 min -> blocked 1h; blocked again within 24h -> 24h |
| Account lock | 5 failures for one email in 15 min, from any IPs -> refused until the window passes (stops IP-rotating attacks) |
| Audit | every attempt is in `LoginAttempt` and shown on the dashboard |

The client IP comes only from nginx's `X-Real-IP`, which nginx overwrites, so it can't be
spoofed. Unblock an IP with `./scripts/production.sh manage unblock_ip 1.2.3.4`.
Prune old records daily with `manage prune_security_events`.

### DDoS recommendations (before launch)

App-level limits stop brute force, but a real volumetric DDoS must be absorbed before
it reaches your server.

1. **Put Cloudflare (or AWS CloudFront/Shield) in front.** Free tier DDoS absorption,
   WAF, bot fight mode, and edge rate limiting. Then firewall the server so 80/443
   accept only Cloudflare's IP ranges. If you do this, add nginx
   `set_real_ip_from <cloudflare ranges>; real_ip_header CF-Connecting-IP;` so IP
   blocking still sees real visitors.
2. **Host firewall:** allow only 22 (SSH, keys only, ideally from your IP or via VPN),
   80 and 443.
3. **fail2ban** watching nginx 429/403 logs, to ban persistent offenders at the firewall.
4. Optional: restrict `/portal/` to an office/VPN IP allowlist in nginx.
5. Managed Postgres with automated backups, plus uptime and alerting.
