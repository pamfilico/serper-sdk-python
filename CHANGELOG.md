# Changelog

Versions are git tags (`vX.Y.Z`); install one with
`poetry add "git+https://github.com/pamfilico/serper-sdk-python.git#vX.Y.Z"`. The version is also in
`pyproject.toml` and `serper_sdk.__version__`: change all three together.

## v0.4.0

- `works.waiting(...)`: what is not searched yet, filtered, a page at a time, with the total.

## v0.3.0

- `pulse()`: is the work moving (workers alive, what waits, what finished, webhooks not delivered).

## v0.2.0 — 2026-12-13 (first public release)

- The service's routes, grouped as the service groups them: `account`, `apps`, `keys`, `batches`, `works`,
  `providers`, `usage`, and `health()`. Send terms with `batches.create`; read results with `works.by_key`.
- `works.iterate(**filters)` walks every page.
- Typed shapes (`Item`, `Receipt`, `Work`, `PlaceRow`, …) as TypedDicts; answers stay plain dicts.
- Errors carry `status` and the service's `detail`.
- Setting an account up (users, apps, environments, keys) is left to the operator: not in the SDK.
- Python 3.11+.

## v0.1.0 — 2026-12-13 (never published)

- `SerperService(api_url, api_key)`: `send_terms`, `works`, `work_by_key`, `credits`.
