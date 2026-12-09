# AnonVox C3 Web Gateway

## What it does

The Nokia C3-00 connects to the gateway over ordinary HTTP. The Python service makes modern HTTP/HTTPS connections from the server, validates public DNS destinations, pins each connection to a resolved public IP, follows a small number of redirects with validation at every hop, and returns compact text-first HTML.

This is a compatibility reader, not a full browser engine. It strips scripts, styles, embedded frames, media, forms, and active content. It rewrites ordinary links back through /browse. JavaScript-heavy sites, login workflows, CAPTCHA, streaming, downloads, and interactive web apps are not supported.

## Deploy on Render

1. Push the repository to GitHub.
2. In Render, choose New > Blueprint and select rath0darya/AnonVox-C3.
3. Confirm the free web service from render.yaml. Do not add a persistent disk.
4. Wait for deployment and open https://YOUR-SERVICE.onrender.com/health.
5. Open https://YOUR-SERVICE.onrender.com/gateway from a modern browser to verify the gateway landing page.
6. On the Nokia C3-00, open the service's HTTP endpoint if the handset cannot negotiate HTTPS: http://YOUR-SERVICE.onrender.com/gateway. Render's public edge may redirect HTTP to HTTPS; if the phone cannot follow that TLS redirect, use a separate HTTP-capable front proxy you control. Do not assume Render will serve plaintext HTTP publicly.

## Browse

Open:

    http://YOUR-SERVICE.onrender.com/browse?url=https%3A%2F%2Fexample.com

The landing form at /gateway builds this URL automatically.

## Important security and compatibility notes

- The phone-to-cloud leg is HTTP only if the hosting edge actually accepts HTTP. It is not encrypted; never submit passwords, payment details, private messages, or session cookies through it.
- The cloud-to-origin leg uses verified HTTPS where the destination supports it.
- The gateway rejects local/private/reserved IP destinations, validates every redirect, and pins the outgoing socket to the IP it validated to reduce DNS-rebinding/SSRF risk.
- Only GET is proxied. No cookies, authorization headers, arbitrary request headers, POST bodies, or browser sessions are forwarded.
- The service limits response size to 1.5 MB, connection time to 12 seconds, and redirects to five.
- A free host can sleep, cold-start, rate-limit, change policies, or enforce usage limits. This is a prototype, not an SLA.
- Use only for public websites you are allowed to access. Some sites block proxies or require unsupported scripts.
- The existing conversion API remains mounted because browser_gateway imports the existing FastAPI app.
