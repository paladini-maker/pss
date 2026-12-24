/* ES5-only client code for the PS3 browser. */
(function () {
  var catalog = [];
  var downloads = [];
  var filtered = [];
  var page = 0;
  var pageSize = 25;

  function byId(id) { return document.getElementById(id); }
  function text(node, value) { node.appendChild(document.createTextNode(value)); }
  function clear(node) { while (node.firstChild) { node.removeChild(node.firstChild); } }
  function setStatus(id, value) { byId(id).innerHTML = ""; text(byId(id), value); }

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

  function renderCatalog() {
    var body = byId("catalogRows");
    var start = page * pageSize;
    var end = Math.min(start + pageSize, filtered.length);
    var i, item, row, titleCell, idCell, formatCell;
    clear(body);

    if (!filtered.length) {
      row = document.createElement("tr");
      titleCell = document.createElement("td");
      titleCell.colSpan = 3;
      text(titleCell, "No hay resultados. Probá otra búsqueda.");
      row.appendChild(titleCell);
      body.appendChild(row);
    } else {
      for (i = start; i < end; i += 1) {
        item = filtered[i];
        row = document.createElement("tr");
        titleCell = document.createElement("td");
        idCell = document.createElement("td");
        formatCell = document.createElement("td");
        text(titleCell, item.title);
        text(idCell, String(item.vimm_id));
        text(formatCell, item.file_format || "No inspeccionado");
        row.appendChild(titleCell);
        row.appendChild(idCell);
        row.appendChild(formatCell);
        body.appendChild(row);
      }
    }
    byId("pageStatus").innerHTML = "";
    text(byId("pageStatus"), "Página " + (filtered.length ? page + 1 : 0) +
      " / " + Math.max(1, Math.ceil(filtered.length / pageSize)));
    byId("prevPage").disabled = page <= 0;
    byId("nextPage").disabled = end >= filtered.length;
  }

  function applySearch() {
    var query = byId("searchBox").value.toLowerCase().replace(/^\s+|\s+$/g, "");
    var i, haystack;
    filtered = [];
    for (i = 0; i < catalog.length; i += 1) {
      haystack = (catalog[i].title + " " + catalog[i].vimm_id).toLowerCase();
      if (!query || haystack.indexOf(query) !== -1) { filtered.push(catalog[i]); }
    }
    page = 0;
    renderCatalog();
    setStatus("catalogStatus", filtered.length + " resultados · " + catalog.length + " títulos cargados.");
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
    var i, item, box, title, meta, link, sizeText;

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
      sizeText = item.size ? (Math.round(Number(item.size) / 1048576 * 10) / 10) + " MB" : "Tamaño no indicado";
      text(meta, "PKG · " + sizeText + (item.description ? " · " + item.description : ""));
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
      var empty = document.createElement("p");
      text(empty, "Todavía no hay paquetes autorizados publicados.");
      host.appendChild(empty);
    }
    setStatus("downloadStatus", shown + " paquetes directos disponibles.");
  }

  function bind() {
    byId("searchForm").onsubmit = function () {
      applySearch();
      return false;
    };
    byId("clearSearch").onclick = function () {
      byId("searchBox").value = "";
      applySearch();
      return false;
    };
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
    requestJson("data/vimm-ps3-catalog.json", function (error, data) {
      if (error) {
        setStatus("catalogStatus", error + " Ejecutá el importador desde una PC y publicá el JSON en /data.");
        return;
      }
      catalog = data && data.items instanceof Array ? data.items.filter(validVimmEntry) : [];
      filtered = catalog.slice(0);
      applySearch();
    });
    requestJson("data/authorized-downloads.json", function (error, data) {
      if (error) {
        setStatus("downloadStatus", error);
        return;
      }
      renderDownloads(data);
    });
  }

  if (window.addEventListener) { window.addEventListener("load", start, false); }
  else if (window.attachEvent) { window.attachEvent("onload", start); }
  else { window.onload = start; }
}());
