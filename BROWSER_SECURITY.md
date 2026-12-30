# Browser security

All traffic passes through a local proxy that allows only ports 80/443 on public IP addresses and connects to the address it checked, covering redirects and subresources.

Remaining risks: opening a URL can itself change something on a site; page scripts run; the Chromium sandbox is off; the browser shares the worker container that holds secrets. For production, run browser tasks in a separate container without secrets and add network egress rules.
