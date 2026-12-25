const ITEM_URL_RE = /^https:\/\/vimm\.net\/vault\/(\d+)\/?$/i;
const OFFLINE_RE = /downloads?\s+in\s+(?:the\s+)?vault[\s\S]{0,240}?\boffline\b/i;
const CHALLENGE_RE = /cf-chl-|challenge-platform|<title[^>]*>\s*just a moment|verify you are human|checking your browser/i;
const UNAVAILABLE_RE = /download\s+unavailable|downloads?\s+in\s+(?:the\s+)?vault[\s\S]{0,240}?offline/i;
const MAX_HTML_BYTES = 2 * 1024 * 1024;
const MAX_FORM_FIELDS = 16;
const MAX_FIELD_VALUE = 4096;

function decodeHtml(value) {
  return String(value || "")
    .replace(/&amp;/gi, "&")
    .replace(/&quot;/gi, '"')
    .replace(/&#0*39;/gi, "'")
    .replace(/&#x0*27;/gi, "'")
    .replace(/&lt;/gi, "<")
    .replace(/&gt;/gi, ">");
}

function parseAttributes(source) {
  const result = Object.create(null);
  const re = /([^\s=/>]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?/g;
  let match;
  while ((match = re.exec(source || "")) !== null) {
    const key = match[1].toLowerCase();
    if (key === "form" || key === "input") continue;
    const raw = match[2] !== undefined ? match[2] :
      (match[3] !== undefined ? match[3] :
      (match[4] !== undefined ? match[4] : ""));
    result[key] = decodeHtml(raw);
  }
  return result;
}

function isVimmHost(url) {
  return url.protocol === "https:" &&
    (url.hostname === "vimm.net" || url.hostname.endsWith(".vimm.net")) &&
    !url.username && !url.password &&
    (url.port === "" || url.port === "443");
}

const RESTORED_RE = /the vault has been scrubbed and all files are back online|all files (?:are )?back online|vault downloads? (?:are |is )?back online/i;

export function isVimmOffline(html) {
  const source = String(html || "");
  const updates = source.match(/\\bupdate\\s*:/gi);
  const latestUpdateIndex = updates && updates.length ?
    source.toLowerCase().lastIndexOf("update:") : -1;
  const currentBlock = latestUpdateIndex >= 0 ?
    source.slice(latestUpdateIndex) : source;

  if (RESTORED_RE.test(currentBlock)) return false;
  if (OFFLINE_RE.test(currentBlock)) return true;
  if (RESTORED_RE.test(source)) return false;
  return OFFLINE_RE.test(source);
}

export function isChallenge(html) {
  return CHALLENGE_RE.test(String(html || ""));
}

export function parseDownloadForm(html, itemUrl) {
  const source = String(html || "");
  const forms = /<form\b([^>]*)>([\s\S]*?)<\/form\s*>/gi;
  let formMatch;
  let selected = null;

  while ((formMatch = forms.exec(source)) !== null) {
    const attrs = parseAttributes(formMatch[1]);
    if (String(attrs.id || "").toLowerCase() === "dl-form") {
      selected = { attrs, body: formMatch[2] };
      break;
    }
  }

  if (!selected) return { ok: false, reason: "no-download-form" };
  if (String(selected.attrs.method || "").toLowerCase() !== "post") {
    return { ok: false, reason: "unexpected-method" };
  }

  let action;
  try {
    action = new URL(selected.attrs.action || "", itemUrl);
  } catch (_error) {
    return { ok: false, reason: "invalid-action" };
  }
  if (!isVimmHost(action) || action.hostname !== "dl3.vimm.net" ||
      action.pathname !== "/" || action.search || action.hash) {
    return { ok: false, reason: "untrusted-action" };
  }

  const fields = [];
  const seen = Object.create(null);
  const inputRe = /<input\b([^>]*)>/gi;
  let inputMatch;
  while ((inputMatch = inputRe.exec(selected.body)) !== null) {
    const input = parseAttributes(inputMatch[1]);
    if (String(input.type || "").toLowerCase() !== "hidden") continue;

    const name = String(input.name || "");
    const value = String(input.value || "");
    if (!name || !/^[A-Za-z0-9_.-]{1,64}$/.test(name)) continue;
    if (value.length > MAX_FIELD_VALUE) {
      return { ok: false, reason: "field-too-large" };
    }
    if (/^(cf-turnstile-response|g-recaptcha-response)$/i.test(name)) {
      return { ok: false, reason: "human-verification-required" };
    }
    if (seen[name]) return { ok: false, reason: "duplicate-field" };
    seen[name] = true;
    fields.push([name, value]);
    if (fields.length > MAX_FORM_FIELDS) {
      return { ok: false, reason: "too-many-fields" };
    }
  }

  const mediaId = fields.find(entry => entry[0].toLowerCase() === "mediaid");
  const token = fields.find(entry => entry[0].toLowerCase() === "token");
  if (!mediaId || !/^\d{1,12}$/.test(mediaId[1]) || !token || !token[1]) {
    return { ok: false, reason: "missing-required-fields" };
  }

  return { ok: true, action: action.toString(), fields };
}

function parseCookies(headers) {
  let cookies = [];
  if (typeof headers.getSetCookie === "function") {
    cookies = headers.getSetCookie();
  } else {
    const combined = headers.get("set-cookie") || "";
    cookies = combined.split(/,(?=\s*[^;,\s=]+=[^;,]*)/g);
  }
  return cookies.map(value => String(value).split(";", 1)[0].trim())
    .filter(value => /^[A-Za-z0-9!#$%&'*+.^_`|~-]+=.*/.test(value));
}

function cookieHeader(jar) {
  return Array.from(jar.entries()).map(entry => entry[0] + "=" + entry[1]).join("; ");
}

async function readLimited(response, maxBytes) {
  const length = Number(response.headers.get("content-length") || 0);
  if (length > maxBytes) throw new Error("html-too-large");
  if (!response.body) return "";
  const reader = response.body.getReader();
  const chunks = [];
  let total = 0;
  while (true) {
    const result = await reader.read();
    if (result.done) break;
    total += result.value.byteLength;
    if (total > maxBytes) {
      try { await reader.cancel(); } catch (_error) {}
      throw new Error("html-too-large");
    }
    chunks.push(result.value);
  }
  const bytes = new Uint8Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    bytes.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return new TextDecoder("utf-8").decode(bytes);
}

function safeMessage(status, title, detail, itemUrl) {
  const escape = value => String(value || "").replace(/[&<>"']/g, char => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[char]));
  const link = itemUrl ? '<p><a href="' + escape(itemUrl) +
    '">Abrir la ficha oficial de Vimm</a></p>' : "";
  const html = '<!doctype html><html lang="es"><meta charset="utf-8">' +
    '<meta name="viewport" content="width=device-width,initial-scale=1">' +
    '<title>' + escape(title) + '</title>' +
    '<body style="font:18px Arial,sans-serif;max-width:720px;margin:32px auto;padding:0 18px;line-height:1.5">' +
    '<h1>' + escape(title) + '</h1><p>' + escape(detail) + '</p>' + link +
    '<p>PSS usa únicamente el formulario oficial que Vimm publica en cada ficha.</p>' +
    '</body></html>';
  return new Response(html, {
    status,
    headers: {
      "content-type": "text/html; charset=utf-8",
      "cache-control": "no-store",
      "x-content-type-options": "nosniff",
      "referrer-policy": "strict-origin-when-cross-origin",
      "x-robots-tag": "noindex"
    }
  });
}

function getItemUrl(requestUrl) {
  const pathMatch = requestUrl.pathname.match(/^\/download\/(\d{1,12})\/?$/);
  const queryId = requestUrl.searchParams.get("id");
  const id = pathMatch ? pathMatch[1] : queryId;
  if (!id || !/^\d{1,12}$/.test(id)) return null;
  return "https://vimm.net/vault/" + id;
}

function responseHeaders(upstream) {
  const headers = new Headers();
  const names = [
    "content-type", "content-length", "content-disposition",
    "content-range", "accept-ranges", "last-modified", "etag"
  ];
  for (const name of names) {
    const value = upstream.headers.get(name);
    if (value) headers.set(name, value);
  }
  headers.set("cache-control", "no-store");
  headers.set("x-content-type-options", "nosniff");
  headers.set("content-security-policy", "default-src 'none'; sandbox");
  headers.set("referrer-policy", "no-referrer");
  headers.set("x-robots-tag", "noindex");
  return headers;
}

async function handleDownload(request, itemUrl) {
  const jar = new Map();

  let homeResponse;
  let homepage;
  try {
    homeResponse = await fetch("https://vimm.net/", {
      method: "GET",
      headers: { "accept": "text/html" },
      cache: "no-store",
      redirect: "follow"
    });
    if (!homeResponse.ok || !isVimmHost(new URL(homeResponse.url))) {
      return safeMessage(503, "Vimm no disponible",
        "No se pudo confirmar el estado del Vault en la portada oficial.", itemUrl);
    }
    for (const cookie of parseCookies(homeResponse.headers)) {
      const split = cookie.indexOf("=");
      jar.set(cookie.slice(0, split), cookie.slice(split + 1));
    }
    homepage = await readLimited(homeResponse, MAX_HTML_BYTES);
  } catch (_error) {
    return safeMessage(503, "Vimm no disponible",
      "No se pudo consultar la portada oficial. No se generó ningún enlace temporal.", itemUrl);
  }

  if (isChallenge(homepage)) {
    return safeMessage(503, "Verificación oficial requerida",
      "Vimm devolvió una página de verificación. Abrí la ficha en Vimm y completá allí cualquier verificación que el sitio solicite.", itemUrl);
  }
  if (isVimmOffline(homepage)) {
    return safeMessage(503, "Descargas de Vimm fuera de servicio",
      "La portada oficial informa que las descargas de The Vault siguen suspendidas. PSS no puede iniciar una descarga hasta que Vimm reactive el servicio.", itemUrl);
  }

  let itemResponse;
  let itemHtml;
  try {
    const cookie = cookieHeader(jar);
    const headers = { "accept": "text/html" };
    if (cookie) headers.cookie = cookie;
    itemResponse = await fetch(itemUrl, {
      method: "GET",
      headers,
      cache: "no-store",
      redirect: "follow"
    });
    if (!itemResponse.ok || !isVimmHost(new URL(itemResponse.url))) {
      return safeMessage(503, "Ficha de Vimm no disponible",
        "Vimm no entregó la ficha del título. Abrí la ficha oficial para comprobar su estado.", itemUrl);
    }
    for (const value of parseCookies(itemResponse.headers)) {
      const split = value.indexOf("=");
      jar.set(value.slice(0, split), value.slice(split + 1));
    }
    itemHtml = await readLimited(itemResponse, MAX_HTML_BYTES);
  } catch (_error) {
    return safeMessage(503, "Ficha de Vimm no disponible",
      "No se pudo leer la ficha del título. No se intentó ningún método alternativo.", itemUrl);
  }

  if (isChallenge(itemHtml)) {
    return safeMessage(503, "Verificación oficial requerida",
      "Vimm respondió con una página de verificación. Abrí la ficha oficial en el navegador y continuá allí.", itemUrl);
  }
  if (UNAVAILABLE_RE.test(itemHtml)) {
    return safeMessage(503, "Este título no está disponible",
      "La ficha oficial no publica un formulario de descarga para este título.", itemUrl);
  }

  const form = parseDownloadForm(itemHtml, itemUrl);
  if (!form.ok) {
    return safeMessage(503, "Formulario oficial no disponible",
      "No se encontró un formulario POST de descarga válido en la ficha. No se inventaron campos ni tokens.", itemUrl);
  }

  const postHeaders = {
    "accept": "*/*",
    "content-type": "application/x-www-form-urlencoded",
    "origin": "https://vimm.net",
    "referer": itemUrl
  };
  const cookie = cookieHeader(jar);
  if (cookie) postHeaders.cookie = cookie;

  let upstream;
  try {
    upstream = await fetch(form.action, {
      method: "POST",
      headers: postHeaders,
      body: new URLSearchParams(form.fields).toString(),
      cache: "no-store",
      redirect: "manual"
    });
  } catch (_error) {
    return safeMessage(502, "Vimm rechazó la solicitud",
      "No se pudo enviar el POST oficial. Abrí la ficha y usá el control de Vimm directamente.", itemUrl);
  }

  if ([301, 302, 303].indexOf(upstream.status) !== -1) {
    const location = upstream.headers.get("location");
    if (!location) {
      return safeMessage(502, "Respuesta incompleta de Vimm",
        "Vimm respondió con una redirección sin destino. Abrí la ficha oficial.", itemUrl);
    }
    let destination;
    try { destination = new URL(location, form.action); } catch (_error) {}
    if (!destination || !isVimmHost(destination)) {
      return safeMessage(502, "Destino de descarga no validado",
        "La respuesta no apunta a un host HTTPS de Vimm. PSS detuvo la redirección por seguridad.", itemUrl);
    }
    return Response.redirect(destination.toString(), 302);
  }

  if (!upstream.ok || !upstream.body) {
    return safeMessage(502, "Vimm no inició la descarga",
      "El formulario oficial no devolvió un archivo ni una redirección de descarga.", itemUrl);
  }

  const type = (upstream.headers.get("content-type") || "").toLowerCase();
  const disposition = upstream.headers.get("content-disposition") || "";
  if (type.indexOf("text/html") !== -1 && !/attachment/i.test(disposition)) {
    let body = "";
    try { body = await readLimited(upstream, MAX_HTML_BYTES); } catch (_error) {}
    if (isChallenge(body)) {
      return safeMessage(503, "Verificación oficial requerida",
        "Vimm solicitó una verificación en el paso de descarga. Abrí la ficha oficial y continuá allí.", itemUrl);
    }
    return safeMessage(502, "Vimm no devolvió un archivo",
      "La respuesta POST fue una página HTML, no un archivo descargable.", itemUrl);
  }

  return new Response(upstream.body, {
    status: upstream.status,
    headers: responseHeaders(upstream)
  });
}

export default {
  async fetch(request) {
    const url = new URL(request.url);
    if (request.method !== "GET" && request.method !== "HEAD") {
      return safeMessage(405, "Método no permitido", "Usá un enlace GET de PSS.", null);
    }
    if (url.pathname === "/health") {
      return new Response(JSON.stringify({
        ok: true,
        service: "PSS Vimm official-form gateway",
        mode: "live-form-post",
        upstream: "https://vimm.net",
        note: "No token generation, challenge solving, or URL guessing."
      }, null, 2), {
        headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" }
      });
    }
    const itemUrl = getItemUrl(url);
    if (!itemUrl) {
      return safeMessage(400, "Falta el ID de Vimm",
        "Usá /download/148091 o /?id=148091.", null);
    }
    if (request.method === "HEAD") {
      return new Response(null, { status: 405, headers: { "allow": "GET", "cache-control": "no-store" } });
    }
    return handleDownload(request, itemUrl);
  }
};

export { getItemUrl, parseAttributes };
