/*
  Marathon dashboard – tiny server (Cloudflare Worker)

  The website sends: POST {password, action, runner, payload}
  The server checks the password and asks GitHub to run the
  "Dashboard action" workflow, which talks to Garmin.

  Settings (Cloudflare → Worker → Settings → Variables and Secrets):
    DASH_PASSWORD   secret   – the same password as the website
    GH_TOKEN        secret   – GitHub token that may start workflows in the repo
    GH_REPO         text     – e.g. gonenomer8/marathon
    ALLOWED_ORIGIN  text     – e.g. https://gonenomer8.github.io
    COACH_CODE      secret   – the coach's code; needed to send a workout to several runners at once
*/
const RUNNER_ID = /^[a-z][a-z0-9]{1,19}$/;   // the list itself is runners.json in the repo
const ACTIONS = ["workout", "plan", "race", "refresh", "check", "coach", "join", "approve", "setkey", "resetkey"];
const JOIN_ID = /^u[a-z0-9]{5,12}$/;      // ids for runners who sign up from the phone

function cors(env) {
  return {
    "Access-Control-Allow-Origin": env.ALLOWED_ORIGIN || "*",
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
    "Access-Control-Max-Age": "86400",
  };
}
const reply = (env, status, obj) =>
  new Response(JSON.stringify(obj), { status, headers: { "Content-Type": "application/json; charset=utf-8", ...cors(env) } });

async function same(a, b) {
  // compare hashes so the check takes the same time for every guess
  const enc = new TextEncoder();
  const [x, y] = await Promise.all([crypto.subtle.digest("SHA-256", enc.encode(a)), crypto.subtle.digest("SHA-256", enc.encode(b))]);
  const u = new Uint8Array(x), v = new Uint8Array(y);
  let d = 0; for (let i = 0; i < u.length; i++) d |= u[i] ^ v[i];
  return d === 0;
}

export default {
  async fetch(request, env) {
    if (request.method === "OPTIONS") return new Response(null, { headers: cors(env) });
    if (request.method !== "POST") return reply(env, 405, { ok: false, error: "POST only" });
    const origin = request.headers.get("Origin") || "";
    if (env.ALLOWED_ORIGIN && origin !== env.ALLOWED_ORIGIN) return reply(env, 403, { ok: false, error: "origin" });

    let body;
    try { body = await request.json(); } catch { return reply(env, 400, { ok: false, error: "bad json" }); }
    const { password = "", action = "", runner = "", payload = "", coach = "", sig = "" } = body || {};
    if (!(await same(String(password), String(env.DASH_PASSWORD || "")))) return reply(env, 401, { ok: false, error: "password" });
    if (!ACTIONS.includes(action)) return reply(env, 400, { ok: false, error: "action" });
    if (action === "check") return reply(env, 200, { ok: true });
    const coachOk = !!env.COACH_CODE && (await same(String(coach), String(env.COACH_CODE)));
    if (action === "coach") return coachOk ? reply(env, 200, { ok: true }) : reply(env, 403, { ok: false, error: "coach" });
    if (action === "join" && (!JOIN_ID.test(runner) || payload.length > 4000)) return reply(env, 400, { ok: false, error: "join" });
    if ((action === "approve" || action === "resetkey") && !coachOk) return reply(env, 403, { ok: false, error: "coach" });
    if (typeof sig !== "string" || sig.length > 100 || !/^[A-Za-z0-9+/=]*$/.test(sig)) return reply(env, 400, { ok: false, error: "sig" });
    const list = String(runner).split(",");
    if (action !== "refresh" && (!list.length || list.length > 8 || !list.every((x) => RUNNER_ID.test(x)))) return reply(env, 400, { ok: false, error: "runner" });
    if (list.length > 1 && !(["workout", "plan"].includes(action) && coachOk)) return reply(env, 403, { ok: false, error: "coach" });
    if (typeof payload !== "string" || payload.length > (action === "plan" ? 60000 : 6000) || !/^[A-Za-z0-9+/=]*$/.test(payload)) return reply(env, 400, { ok: false, error: "payload" });

    const r = await fetch(`https://api.github.com/repos/${env.GH_REPO}/actions/workflows/actions.yml/dispatches`, {
      method: "POST",
      headers: {
        "Authorization": `Bearer ${env.GH_TOKEN}`,
        "Accept": "application/vnd.github+json",
        "User-Agent": "marathon-dashboard",
        "X-GitHub-Api-Version": "2022-11-28",
      },
      body: JSON.stringify({ ref: "main", inputs: { action, runner, payload, sig, coach: coachOk ? "yes" : "" } }),
    });
    if (r.status !== 204) return reply(env, 502, { ok: false, error: "github " + r.status });
    return reply(env, 200, { ok: true });
  },
};
