# Private network access

## Default boundary

Compose publishes only `127.0.0.1:19822`, with no IPv6 wildcard, host networking,
Docker socket or shared external networks. Verify the Docker daemon version:
localhost publishing had weaker isolation before Docker 28. See
[Docker port publishing](https://docs.docker.com/engine/network/port-publishing/).

Do not forward 19822 on a public router or enable Tailscale Funnel. The backend
has no trustworthy dashboard access control: every allowed network peer effectively
has administrative access (see UPSTREAM.md). Local host users/processes can also
reach the loopback port. This assumes the host itself is trusted.

## Temporary access through SSH

From a client with SSH access to the Docker host, replace `SSH_USER` and
`DOCKER_HOST` with your account and host address:

```powershell
ssh -N -L 29822:127.0.0.1:29822 SSH_USER@DOCKER_HOST
```

Keep the tunnel open and browse `http://127.0.0.1:29822`. Use port 19822 in both
places for the production instance. SSH forwarding must be permitted by your
server's policy; it does not require granting the client account Docker access.

## Optional ongoing access through an existing Tailscale node

This deployment does not install or configure a VPN. If you already use Tailscale,
you can evaluate Serve to forward from a private node to the loopback service.
The following commands assume Tailscale runs directly on the Docker host and can
reach `http://127.0.0.1:19822`. Inspect its version and current Serve handlers first:

```bash
sudo tailscale version
sudo tailscale serve --help
sudo tailscale serve status
sudo tailscale ip -4
```

For an existing containerised Tailscale installation, run the CLI inside that
container using `docker exec YOUR_TAILSCALE_CONTAINER tailscale ...`. The container
must already be able to reach the Docker host's loopback service; its own loopback
normally refers to itself. Do not change an existing VPN's networking mode merely
to make these examples work. Keep SSH forwarding until a suitable route is verified.

Review your tailnet's access policy. Permit only the intended clients to the
serving node's TCP 19822. Adding a narrow allow rule does not cancel an existing
broad allow rule. Validate both allowed and disallowed peers. If you use an
alternative control plane such as Headscale, verify Serve support and policy
behaviour with that installation; compatibility is not assumed.

After policy review, if the installed version supports HTTP serving and 19822 has
no existing Serve handler, add:

```bash
sudo tailscale serve --bg --http=19822 http://127.0.0.1:19822
sudo tailscale serve status
```

Use the node's Tailscale IPv4 as `TAILSCALE_SERVER_IP` below. HTTP is inside the
encrypted Tailscale transport; this example requires no public DNS or HTTPS
certificate. Verify the route before connecting real clients.

| Client | Connection |
|---|---|
| Primary Windows client | Tailscale connected; Bridge **Or URL** = `http://TAILSCALE_SERVER_IP:19822` |
| Secondary Windows client | Same private URL, separate registration |
| Phone browser | Tailscale connected; open `http://TAILSCALE_SERVER_IP:19822` |

A subnet route alone cannot reach a loopback-bound service. Direct LAN access
without a tunnel requires a reviewed host/Docker firewall allowlist before binding
to a specific LAN address. UFW INPUT rules alone may not filter Docker-published
traffic. Do not use a wildcard bind address as a shortcut.

To disable only the handler added above:

```bash
sudo tailscale serve --bg --http=19822 off
```

Do not use `serve reset`: it could remove unrelated handlers.
See the [Serve reference](https://tailscale.com/docs/reference/tailscale-cli/serve).

## Access validation

- Confirm an unauthorised LAN device and an unapproved tailnet device cannot connect.
- Test remote access with Tailscale enabled, then disabled.
- Confirm no public IPv4 forwarding or IPv6 inbound rule exposes the service.
- Treat all allowed devices as administrators; this is not a read-only library UI.
- Keep the Windows plugin's separate API on 19821 bound to localhost. Outbound
  sync requires no inbound plugin API; never expose `/api/eval` to remote users.
- Tailnet policy controls network peers, not malicious pages or unsafe metadata
  opened on allowed devices. Upstream CORS/HTML and unauthenticated mutation
  routes remain risks. If application-level authentication or untrusted viewers
  are required, address upstream authentication before expanding access.

Private routing is not a substitute for application authentication. Network and
browser access must be validated on each deployment.
