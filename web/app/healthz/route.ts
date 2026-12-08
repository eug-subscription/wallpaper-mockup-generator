// Container health check (docker-compose.yml); outside the password (proxy.ts).
export function GET() {
  return new Response("ok");
}
