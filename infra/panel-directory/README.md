# Private owner columns for Remnawave 3.4.8

The panel-specific build adapter adds an administrator-only POST handler and
updates the native users table. Search stays in component memory and the POST
body. Account links use the provider UUID and technical username. The adapter
does not write back to users, credentials, subscriptions or response templates.

Build from the installed image's dist/app.js, frontend/index.html and matching
frontend/assets/index-gQWrervg.js with `python3 build.py SOURCE OUTPUT`.
Bind the output app.js, index.html and rovyn-users.js read-only at
/opt/app/dist/app.js, /opt/app/frontend/index.html and
/opt/app/frontend/assets/rovyn-users.js in the panel container.
Review the integration before upgrading the base image.

Install this directory root-owned at /opt/rovyn-panel-directory and enable the
included systemd timer. The snapshot lives in container tmpfs, mode 0600.
Disconnected records retain their panel username. If refresh fails for three
minutes the table falls back to its native rows and owner search is unavailable.
For rollback restore the previous panel compose mounts, recreate that service,
and disable the timer.
