## Summary

<!-- What does this PR do? One paragraph. Link to the issue if applicable. -->

## Changes

<!-- Bullet list of the main changes -->
-
-

## Test plan

<!-- How did you test this? Tick the boxes that apply. -->
- [ ] `pytest -q` passes locally
- [ ] `npm run test:unit -- --run` passes locally
- [ ] Tested manually against the running stack (`podman start $(podman ps -aq)`)
- [ ] New endpoints tested with the existing bench script(s)

## Checklist

- [ ] No `.env` or secrets committed
- [ ] Database migration added if models changed (`flask db migrate -m "..."`)
- [ ] `.env.example` updated if new environment variables added
- [ ] `CORS_ORIGINS` / `JWT_COOKIE_SECURE` unchanged in production config
