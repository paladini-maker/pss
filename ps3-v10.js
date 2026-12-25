/* ES5-only client code for the PS3 browser. */
(function () {
  var catalog = [];
  var filtered = [];
  var page = 0;
  var pageSize = 30;
  var catalogMeta = null;
  var downloadGatewayBase = "";

  function byId(id) { return document.getElementById(id); }
  function text(node, value) { node.appendChild(document.createTextNode(value)); }
  function clear(node) { while (node.firstChild) { node.removeChild(node.firstChild); } }
  function setText(id, value) {
    var node = byId(id);
    clear(node);
    text(node, String(value));
  }
  function clean(value) { return String(value || "").replace(/^\s+|\s+$/g, ""); }

  function requestJson(url, callback) {
    var xhr = new XMLHttpRequest();
    xhr.open("GET", url, true);
    xhr.onreadystatechange = function () {
      if (xhr.readyState !== 4) { return; }
      if (xhr.status >= 200 && xhr.status < 300) {
        try { callback(null, JSON.parse(xhr.responseText)); }
        catch (e) { callback("El archivo JSON no es válido.", null); }
      } else {
        callback("No se pudo cargar " + url + " (HTTP " + xhr.status + ").", null);
      }
    };
    xhr.onerror = function () { callback("Error de conexión al cargar " + url + ".", null); };
    xhr.send(null);
  }

  function validVimmEntry(item) {
    return item && typeof item.title === "string" &&
      /^[0-9]+$/.test(String(item.vimm_id || "")) &&
      item.pkgi_compatible === false;
  }

  function populateRegionFilter() {
    var known = {};
    var regions = [];
    var i, value, parts, j, option, select = byId("regionFilter");
    clear(select);
    option = document.createElement("option");
    option.value = "";
    text(option, "Todas las regiones");
    select.appendChild(option);

    for (i = 0; i < catalog.length; i += 1) {
      value = String(catalog[i].region || "");
      parts = value.split(",");
      for (j = 0; j < parts.length; j += 1) {
        value = clean(parts[j]);
        if (value && !known[value]) { known[value] = true; regions.push(value); }
      }
    }
    regions.sort();
    for (i = 0; i < regions.length; i += 1) {
      option = document.createElement("option");
      option.value = regions[i];
      text(option, regions[i]);
      select.appendChild(option);
    }
  }

  function rowMatchesRegion(item, selected) {
    var parts = String(item.region || "").split(",");
    var i;
    if (!selected) { return true; }
    for (i = 0; i < parts.length; i += 1) {
      if (clean(parts[i]).toLowerCase() === selected.toLowerCase()) { return true; }
    }
    return false;
  }

  function vimmItemPageUrl(item) {
    var value, match;
    if (!item || typeof item.page_url !== "string") { return ""; }
    value = clean(item.page_url);
    match = value.match(/^https:\/\/vimm\.net\/vault\/([0-9]+)\/?$/i);
    if (!match || match[1] !== String(item.vimm_id)) { return ""; }
    return value;
  }

  function normalizeGatewayUrl(value) {
    var raw = clean(value);
    var anchor = document.createElement("a");
    if (!raw || /[?#]/.test(raw)) { return ""; }
    anchor.href = raw;
    if (anchor.protocol !== "https:" || !anchor.hostname ||
        anchor.username || anchor.password) { return ""; }
    return String(anchor.href).replace(/\/+$/, "");
  }

  function renderCatalog() {
    var body = byId("catalogRows");
    var start = page * pageSize;
    var end = Math.min(start + pageSize, filtered.length);
    var i, item, row, titleCell, regionCell, versionCell, languagesCell, ratingCell;
    var downloadCell, downloadLink, titleLink, officialUrl, downloadUrl, direct;
    clear(body);

    if (!filtered.length) {
      row = document.createElement("tr");
      titleCell = document.createElement("td");
      titleCell.colSpan = 6;
      text(titleCell, "No hay resultados. Probá otra búsqueda o región.");
      row.appendChild(titleCell);
      body.appendChild(row);
    } else {
      for (i = start; i < end; i += 1) {
        item = filtered[i];
        row = document.createElement("tr");
        titleCell = document.createElement("td");
        regionCell = document.createElement("td");
        versionCell = document.createElement("td");
        languagesCell = document.createElement("td");
        ratingCell = document.createElement("td");
        downloadCell = document.createElement("td");
        officialUrl = vimmItemPageUrl(item);
        direct = !!(officialUrl && downloadGatewayBase &&
          catalogMeta && !catalogMeta.downloads_offline);
        downloadUrl = direct ?
          downloadGatewayBase + "/download/" + String(item.vimm_id) : officialUrl;
        if (officialUrl) {
          titleLink = document.createElement("a");
          titleLink.href = officialUrl;
          text(titleLink, item.title);
          titleCell.appendChild(titleLink);
        } else {
          text(titleCell, item.title);
        }
        text(regionCell, item.region || "—");
        text(versionCell, item.version || "—");
        text(languagesCell, item.languages || "—");
        text(ratingCell, item.rating || "—");
        if (downloadUrl) {
          downloadLink = document.createElement("a");
          downloadLink.className = catalogMeta && catalogMeta.downloads_offline ?
            "downloadLink downloadUnavailable" :
            (direct ? "downloadLink downloadDirect" : "downloadLink");
          if (catalogMeta && catalogMeta.downloads_offline) {
            downloadLink.title = "Vimm mantiene las descargas suspendidas; esta ficha no inicia una descarga.";
          } else if (direct) {
            downloadLink.title = "Enviar el formulario POST oficial de Vimm mediante PSS Gateway.";
          }
          downloadLink.href = downloadUrl;
          text(downloadLink, catalogMeta && catalogMeta.downloads_offline ?
            "FICHA · DESCARGAS OFFLINE" :
            (direct ? "DESCARGA OFICIAL" : "ABRIR FICHA VIMM"));
          downloadCell.appendChild(downloadLink);
        } else {
          text(downloadCell, "SIN FICHA");
        }
        row.appendChild(titleCell);
        row.appendChild(regionCell);
        row.appendChild(versionCell);
        row.appendChild(languagesCell);
        row.appendChild(ratingCell);
        row.appendChild(downloadCell);
        body.appendChild(row);
      }
    }
    setText("pageStatus", "Página " + (filtered.length ? page + 1 : 0) +
      " / " + Math.max(1, Math.ceil(filtered.length / pageSize)));
    byId("prevPage").disabled = page <= 0;
    byId("nextPage").disabled = end >= filtered.length;
  }

  function applySearch() {
    var query = clean(byId("searchBox").value).toLowerCase();
    var selectedRegion = byId("regionFilter").value;
    var i, item, haystack;
    filtered = [];
    for (i = 0; i < catalog.length; i += 1) {
      item = catalog[i];
      haystack = [
        item.title, item.vimm_id, item.region, item.version,
        item.languages, item.rating
      ].join(" ").toLowerCase();
      if ((!query || haystack.indexOf(query) !== -1) &&
          rowMatchesRegion(item, selectedRegion)) {
        filtered.push(item);
      }
    }
    page = 0;
    renderCatalog();
    setText("catalogStatus", filtered.length + " resultados · " +
      catalog.length + " títulos indexados.");
  }

  function validPackageUrl(value) {
    var a = document.createElement("a");
    a.href = value || "";
    return a.protocol === "https:" && a.hostname && /\.pkg$/i.test(a.pathname);
  }

  function renderDownloads(data) {
    var host = byId("downloadList");
    var items = data && data.items instanceof Array ? data.items : [];
    var shown = 0;
    var i, item, box, title, meta, link, sizeText, empty;
    clear(host);
    for (i = 0; i < items.length; i += 1) {
      item = items[i];
      if (!item || item.rights_confirmed !== true ||
          typeof item.name !== "string" || !validPackageUrl(item.pkg_url)) {
        continue;
      }
      box = document.createElement("div");
      box.className = "downloadItem";
      title = document.createElement("div");
      title.className = "downloadTitle";
      text(title, item.name);
      meta = document.createElement("div");
      meta.className = "downloadMeta";
      sizeText = item.size ? (Math.round(Number(item.size) / 1048576 * 10) / 10) +
        " MB" : "Tamaño no indicado";
      text(meta, "PKG · " + sizeText +
        (item.description ? " · " + item.description : ""));
      link = document.createElement("a");
      link.className = "downloadLink";
      link.href = item.pkg_url;
      link.appendChild(document.createTextNode("DESCARGAR PKG"));
      box.appendChild(title);
      box.appendChild(meta);
      box.appendChild(link);
      host.appendChild(box);
      shown += 1;
    }
    if (!shown) {
      empty = document.createElement("p");
      text(empty, "Todavía no hay paquetes homebrew autorizados publicados.");
      host.appendChild(empty);
    }
    setText("downloadStatus", shown + " paquetes directos disponibles.");
  }

  function renderSourceNotice(data) {
    var notice = byId("sourceNotice");
    var date = data && (data.source_checked_at || data.generated_at) ?
      String(data.source_checked_at || data.generated_at).substring(0, 10) : "sin fecha";
    var coverage = data && data.catalog_coverage ? data.catalog_coverage : "";
    clear(notice);
    if (data && data.downloads_offline) {
      notice.className = "notice offline";
      text(notice, "Vimm mantiene las descargas del Vault suspendidas tras el incidente de seguridad del 21/12/2026. Estado comprobado: " + date + ". " + coverage + ". PSS muestra metadatos y abre fichas oficiales; no intenta saltarse Turnstile ni generar descargas mientras el servicio está apagado.");
    } else {
      notice.className = "notice ready";
      text(notice, "Vimm confirmó que The Vault fue limpiado y todos sus archivos están nuevamente online (comprobado " + date + "). La disponibilidad de cada descarga sigue dependiendo de la ficha del título. " +
        (downloadGatewayBase ?
          "El botón usa el gateway para enviar el formulario POST oficial vigente de esa ficha." :
          "Por ahora, ABRIR FICHA VIMM lleva al formulario oficial; configure data/download-config.json para habilitar el envío desde PSS."));
    }
  }

  function bind() {
    byId("searchForm").onsubmit = function () { applySearch(); return false; };
    byId("clearSearch").onclick = function () {
      byId("searchBox").value = "";
      byId("regionFilter").value = "";
      applySearch();
      return false;
    };
    byId("regionFilter").onchange = function () { applySearch(); };
    byId("prevPage").onclick = function () {
      if (page > 0) { page -= 1; renderCatalog(); }
      return false;
    };
    byId("nextPage").onclick = function () {
      if ((page + 1) * pageSize < filtered.length) { page += 1; renderCatalog(); }
      return false;
    };
  }

  function start() {
    bind();
    requestJson("data/vimm-ps3-catalog-v6.json", function (error, data) {
      if (error) {
        setText("catalogStatus", error + " Publicá el JSON de /data para mostrar el catálogo.");
        setText("sourceNotice", "No se pudo leer el estado del catálogo.");
        setText("totalTitles", "--");
        setText("lastUpdated", "--");
        return;
      }
      catalogMeta = data;
      catalog = data && data.items instanceof Array ? data.items.filter(validVimmEntry) : [];
      setText("totalTitles", catalog.length);
      setText("lastUpdated", data.generated_at ? String(data.generated_at).substring(0, 10) : "—");
      renderSourceNotice(data);
      populateRegionFilter();
      filtered = catalog.slice(0);
      applySearch();
    });
    requestJson("data/download-config.json", function (error, config) {
      downloadGatewayBase = error ? "" :
        normalizeGatewayUrl(config && config.vimm_download_gateway);
      if (catalog.length) { renderCatalog(); }
    });
    requestJson("data/authorized-downloads.json", function (error, data) {
      if (error) {
        setText("downloadStatus", error);
        return;
      }
      renderDownloads(data);
    });
  }

  if (window.addEventListener) { window.addEventListener("load", start, false); }
  else if (window.attachEvent) { window.attachEvent("onload", start); }
  else { window.onload = start; }
}());
