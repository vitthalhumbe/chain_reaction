# ChainReaction deployment

From the repository root on the development laptop, run `./deploy.sh`. Use `./deploy.sh --check` for local tests, type checking, production build and packaging without SSH. Both commands use the current files, including uncommitted changes. Review `git status` first and avoid editing during deployment. Neither command commits, pushes or pulls Git.

## Requirements

- Local Bash, GNU tar, Git, Node/npm, OpenSSH and the project's Python 3.13 `.venv` with backend development dependencies.
- SSH as ubuntu with the verified EC2 host key already in known_hosts. Both SSH and SCP use `-F /dev/null` to skip local and system SSH configuration, including aliases and proxy settings. Strict host key verification stays enabled. Use a directly reachable IP or hostname. Defaults match the existing laptop key path and Mumbai instance. Override with `DEPLOY_HOST`, `DEPLOY_KEY` and `DEPLOY_BACKUPS` if needed. Changing the address also requires updating DNS, TLS, Nginx and APP_ORIGIN separately.
- EC2 with noninteractive sudo, system Python, ~/.local/bin/uv, Python 3.13, the running chainreaction.service and Nginx serving /var/www/chainreaction with HTTPS and /api/ proxied to 127.0.0.1:8000. Production configuration and data stay in ~/chain_reaction/.env and ~/chain_reaction/chainreaction.db.
- The package contains Python and SQL under backend and schemas, backend requirements and dataset JSON, the compiled site, and the installer. Keep credentials outside these sources. Extend the allowlist if new runtime assets are introduced.

## Release behavior

The laptop builds in a temporary directory. EC2 prepares an isolated virtual environment, checks production settings, and refuses concurrent activation or active recovery jobs. It briefly stops FastAPI to take a consistent, integrity-checked SQLite backup before switching code. Time deployments between demos.

On the first deploy, a systemd drop-in uses ~/.chainreaction/current as the app path. The original checkout remains in place. Nginx's existing document root becomes a symlink and the old site moves to /var/www/chainreaction-sites/original. HTTPS checks go through Nginx on EC2 over loopback. The API must respond before the web switch. The HTML and referenced JS/CSS must match the build. The previous activated release is kept. Failed staging directories may require manual cleanup.

After the switch, inspect the live site from your browser. A failed activation attempts to restart the previous code and restore the old site. An incompatible schema migration may require manual recovery. If deployment is interrupted, check `sudo systemctl status chainreaction`, `sudo journalctl -u chainreaction -n 60`, and `readlink -f ~/.chainreaction/current /var/www/chainreaction` on EC2.

## Backups

EC2 retains seven managed pre-deployment backups in ~/.chainreaction/backups. Each successful deployment also copies its snapshot to ~/.local/share/chainreaction/backups on the laptop by default. Protect these files like the live database. Local copies are retained until you remove them. A download failure after a successful release leaves the server copy intact. This is a deploy-time backup, not a recurring schedule.

Rollback deliberately leaves SQLite untouched to avoid erasing newer writes. For manual disaster recovery, stop the service, save the current DB and its -wal and -shm sidecars together outside the live path, then install the chosen verified snapshot as ~/chain_reaction/chainreaction.db owned by ubuntu with mode 600. Restart the service with compatible code and verify the API and saved scenarios. Never mix a restored database with older sidecars.
