# Mixpanel Local Connector

This workspace includes a small local CLI so I can query your Mixpanel project later in the same repo.

## 1. Add your credentials

Copy `.env.example` to `.env` and fill in these values:

- `MIXPANEL_USERNAME`: your Mixpanel service account username
- `MIXPANEL_SECRET`: your Mixpanel service account secret or legacy project API secret
- `MIXPANEL_PROJECT_ID`: the target Mixpanel project id

Service account credentials are the recommended option because Mixpanel's query endpoints typically expect Basic Auth and often require `project_id` on report queries.

If you only have a legacy Project API Secret, leave `MIXPANEL_USERNAME` empty. The CLI will automatically authenticate with the API secret as the Basic Auth username and an empty password, which matches Mixpanel's documented legacy project-secret flow.

If your local machine is behind a proxy that causes certificate-chain issues, you can temporarily set `MIXPANEL_INSECURE_TLS=true` in `.env` to skip TLS verification for local testing. This is less secure and should only be used when needed.

## 2. Validate the connection

```bash
python3 mixpanel_cli.py check-auth
```

If the credentials are correct, the command prints a small JSON summary with sample event names.

## 3. Example queries

Daily trend for one event:

```bash
python3 mixpanel_cli.py segmentation \
  --event "Sign Up" \
  --from-date 2026-04-01 \
  --to-date 2026-04-15
```

Unique users by day:

```bash
python3 mixpanel_cli.py segmentation \
  --event "Purchase" \
  --from-date 2026-04-01 \
  --to-date 2026-04-15 \
  --type unique
```

Filter by property:

```bash
python3 mixpanel_cli.py segmentation \
  --event "Purchase" \
  --from-date 2026-04-01 \
  --to-date 2026-04-15 \
  --where 'properties["plan"] == "pro"'
```

Export raw events:

```bash
python3 mixpanel_cli.py export \
  --event "Purchase" \
  --from-date 2026-04-01 \
  --to-date 2026-04-15 \
  --as-json
```

## How we'll use this later

Once your `.env` is filled in, you can ask me things like:

- "帮我看最近 7 天注册趋势"
- "比较 free 和 pro 用户的 purchase 事件"
- "导出昨天的 signup 原始事件"

I'll use this CLI in the workspace and answer from your real Mixpanel data.

## viral.app

You can also connect viral.app in the same workspace.

Add this to `.env`:

```env
VIRAL_API_KEY=your_viral_app_api_key
```

Then test:

```bash
python3 viral_cli.py check-auth
```

Or call a specific endpoint:

```bash
python3 viral_cli.py get /accounts
python3 viral_cli.py get /campaigns
```

Once it's connected, you can ask me viral.app questions the same way.
