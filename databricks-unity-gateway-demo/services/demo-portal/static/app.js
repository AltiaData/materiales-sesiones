/* ALTIA demo portal. Agent content is rendered as text, never executable HTML. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const state = {config: null, identity: null, auth: null, account: null, busy: false, redirectHandled: false,
    results: {revenue: null, atencion: null}, currentAgent: "revenue"};
  const descriptions = {
    "900020001": "Permite solicitar cambios. La disponibilidad y la diferencia de tarifa deben comprobarse.",
    "900020002": "Tarifa no reembolsable que no permite modificaciones. Las excepciones requieren revisión del hotel.",
    "999999999": "Caso negativo: la herramienta debe rechazar la consulta sin generar un borrador."
  };
  const questions = {
    "900020001": "Quiero retrasar dos días mi llegada. ¿Qué condiciones se aplican?",
    "900020002": "Quiero cambiar las fechas de mi estancia. ¿Puedo hacerlo?",
    "999999999": "Quiero cambiar las fechas de mi estancia."
  };
  const errorMessages = {
    GATEWAY_ACCESS_DENIED: "Unity Gateway ha denegado el acceso a este agente. Revisa el permiso EXECUTE del servicio MCP; la petición no se redirige al agente por otra ruta.",
    GATEWAY_RATE_LIMITED: "Unity Gateway ha aplicado un límite. Espera antes de repetir la consulta.",
    GATEWAY_UNAVAILABLE: "No se ha podido completar la llamada a través de Unity Gateway. No se utilizará una conexión directa al agente.",
    GATEWAY_AUTH_UNAVAILABLE: "El portal no ha podido autenticarse en Databricks. Contacta con el responsable de la demo.",
    AUTHENTICATION_REQUIRED: "Conecta una cuenta autorizada para utilizar los agentes.",
    INVALID_TOKEN: "Tu sesión no es válida o ha caducado. Conecta tu cuenta de nuevo.",
    USER_NOT_ALLOWED: "Tu cuenta todavía no tiene acceso a este portal. Solicita acceso al responsable de la demo.",
    CLIENT_NOT_ALLOWED: "Esta aplicación no está autorizada para acceder al portal.",
    INSUFFICIENT_SCOPE: "La sesión no tiene el permiso necesario. Conecta tu cuenta de nuevo.",
    IDENTITY_UNAVAILABLE: "No se ha podido verificar la identidad de tu cuenta. Vuelve a conectarla.",
    PORTAL_BUSY: "El portal está atendiendo otras consultas. Espera antes de volver a intentarlo.",
    REQUEST_IN_PROGRESS: "Ya tienes una consulta en curso. Espera a que termine antes de enviar otra.",
    ORIGIN_NOT_ALLOWED: "Abre el portal desde su dirección oficial para enviar consultas.",
    JSON_REQUIRED: "El formato de la solicitud no es válido. Recarga el portal antes de continuar.",
    AGENT_UNAVAILABLE: "El agente no está disponible en este momento. Revisa la evidencia antes de repetir la consulta.",
    AGENT_TIMEOUT: "El agente ha superado el tiempo de espera. La petición podría seguir en curso; revisa la evidencia antes de repetirla.",
    FOUNDRY_ACCESS_DENIED: "El portal no tiene acceso al agente. Contacta con el responsable de la demo.",
    MCP_TOOL_ERROR: "No se han recuperado condiciones válidas para esta reserva. No se ha generado un borrador.",
    MCP_TRANSPORT: "No se ha podido contactar con la herramienta de condiciones. No se ha generado un borrador.",
    MCP_CONTRACT: "Las condiciones recibidas no cumplen el contrato esperado. No se ha generado un borrador.",
    DEPENDENCY_FAILED: "Un servicio necesario no ha respondido correctamente. Revisa la evidencia antes de volver a intentarlo.",
    MODEL_HTTP: "El servicio del modelo no ha completado la solicitud. No se ha generado un borrador válido.",
    MODEL_RESPONSE: "El modelo ha devuelto una respuesta incompleta o no válida. No se ha publicado el borrador.",
    MODEL_TRANSPORT: "No se ha podido completar la conexión con el modelo.",
    INVALID_REQUEST: "La solicitud no es válida. Revisa los datos del formulario.",
    REQUEST_TOO_LARGE: "La solicitud supera el tamaño permitido.",
    REQUEST_LIMIT_EXCEEDED: "Se ha alcanzado un límite de solicitudes. Espera antes de volver a intentarlo.",
    FORBIDDEN: "Tu cuenta no está autorizada para utilizar este portal.",
    UNAUTHORIZED: "Conecta una cuenta autorizada para utilizar los agentes.",
    AUTH_REQUIRED: "Tu sesión necesita autenticarse de nuevo. Pulsa Conectar cuenta."
  };
  const amount = new Intl.NumberFormat("es-ES", {maximumFractionDigits: 2});
  const integer = new Intl.NumberFormat("es-ES", {maximumFractionDigits: 0});
  function number(value, whole = false) {
    if (value === null || value === undefined || value === "" || !Number.isFinite(Number(value))) return "—";
    return (whole ? integer : amount).format(Number(value));
  }
  function signed(value, suffix = "") {
    if (value === null || value === undefined || !Number.isFinite(Number(value))) return "No definido";
    return (Number(value) > 0 ? "+" : "") + number(value) + suffix;
  }
  function pair(change, suffix = "") {
    if (!change || typeof change !== "object") return "—";
    return number(change.before) + suffix + " → " + number(change.after) + suffix;
  }
  function make(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined && text !== null) node.textContent = String(text);
    if (className) node.className = className;
    return node;
  }
  function notice(message, error = false) {
    const node = $("global-message");
    node.textContent = message;
    node.className = error ? "notice error" : "notice";
    node.hidden = !message;
  }
  function status(agent, message, type = "") {
    const node = $(agent + "-status");
    node.replaceChildren(make("span", message));
    node.className = "execution-status" + (type ? " " + type : "");
  }
  function updateControls() {
    const ready = Boolean(state.identity && state.config && !state.busy);
    $("run-revenue").disabled = !ready;
    $("run-atencion").disabled = !ready;
    $("booking-select").disabled = state.busy;
    $("request-text").disabled = state.busy;
    $("login-button").disabled = !state.auth || state.busy;
    $("logout-button").disabled = state.busy;
    for (const button of document.querySelectorAll("[data-agent]")) button.disabled = state.busy;
    $("main").setAttribute("aria-busy", String(state.busy));
  }
  function selectAgent(agent, updateUrl = true) {
    if (!["revenue", "atencion"].includes(agent) || state.busy) return;
    state.currentAgent = agent;
    for (const current of ["revenue", "atencion"]) $(current + "-panel").hidden = current !== agent;
    for (const button of document.querySelectorAll("[data-agent]")) {
      const active = button.dataset.agent === agent;
      button.classList.toggle("active", active);
      if (active) button.setAttribute("aria-current", "page"); else button.removeAttribute("aria-current");
    }
    $("breadcrumb-agent").textContent = agent === "revenue" ? "Revenue" : "Atención";
    $("runtime-label").textContent = agent === "revenue" ? "Revenue en Databricks Apps" : "Adaptador MCP → Atención en Foundry";
    if (updateUrl && state.redirectHandled) history.replaceState(null, "", "#" + agent);
  }
  async function getToken() {
    if (!state.auth || !state.account) throw Object.assign(new Error(), {code: "AUTH_REQUIRED"});
    try {
      const result = await state.auth.acquireTokenSilent({scopes: [state.config.scope], account: state.account});
      return result.accessToken;
    } catch (_) {
      state.identity = null;
      $("login-button").hidden = false;
      updateControls();
      throw Object.assign(new Error(), {code: "AUTH_REQUIRED"});
    }
  }
  async function authenticatedFetch(path, options = {}) {
    const accessToken = await getToken();
    const headers = new Headers(options.headers || {});
    headers.set("Authorization", "Bearer " + accessToken);
    if (options.body) headers.set("Content-Type", "application/json");
    return fetch(path, {...options, headers, credentials: "omit", cache: "no-store", redirect: "error"});
  }
  function humanError(httpStatus, code) {
    if (errorMessages[code]) return errorMessages[code];
    if (httpStatus === 401) return errorMessages.AUTH_REQUIRED;
    if (httpStatus === 403) return errorMessages.FORBIDDEN;
    if (httpStatus === 429) return errorMessages.REQUEST_LIMIT_EXCEEDED;
    return errorMessages[code] || "No se ha podido completar la consulta. Revisa la evidencia de esta ejecución antes de repetirla.";
  }
  function metadata(agent, envelope, body) {
    const list = $(agent + "-evidence"); list.replaceChildren();
    const entries = [
      ["Agente", agent === "revenue" ? "Revenue" : "Atención"],
      ["Duración", number(Number(envelope.elapsed_ms) / 1000) + " s"],
      ["HTTP del agente", envelope.status],
      ["Ejecución", body.run_id],
      ["Plataforma", envelope.runtime === "databricks_apps" ? "Databricks Apps" : envelope.runtime === "microsoft_foundry" ? "Microsoft Foundry" : envelope.runtime],
      ["Entrada gobernada", envelope.gateway?.route === "unity_gateway_mcp" ? "Unity Gateway · MCP" : undefined],
      ["Servicio en Unity Catalog", envelope.gateway?.service],
      ["Herramienta", envelope.gateway?.tool],
      ["Invocación del agente", envelope.invocation_id],
      ["Solicitud", envelope.request_id],
      ["Sesión", envelope.session_id],
      ["Cierre de sesión", ({stopped: "Detenida", stop_requested: "Parada solicitada", pending: "Pendiente de comprobar", not_created: "No creada", not_applicable: "Petición sin sesión Foundry"})[envelope.session_cleanup]],
      ["IDs observados en Gateway", envelope.gateway?.requests?.map(r => r["x-databricks-request-id"] || r["x-request-id"]).filter(Boolean).join(", ")]
    ];
    if (agent === "revenue") {
      for (const sql of body.report?.sql_evidence || []) entries.push(["SQL · " + sql.dataset, sql.statement_id]);
    }
    for (const [key, value] of entries) {
      if (value === undefined || value === null || value === "") continue;
      list.append(make("dt", key), make("dd", value));
    }
  }
  function addKpi(container, title, value, detail, change) {
    const card = make("article", null, "kpi-card");
    card.append(make("div", title, "kpi-label"), make("div", value, "kpi-value"));
    const footer = make("div", null, "kpi-detail");
    if (change) footer.append(make("span", change, "kpi-change"));
    footer.append(make("span", detail)); card.append(footer); container.append(card);
  }
  function addRow(container, values, className = "") {
    const row = make("tr", null, className);
    values.forEach((value, index) => {
      const cell = make(index === 0 ? "th" : "td", value);
      if (index === 0) cell.setAttribute("scope", "row");
      row.append(cell);
    });
    container.append(row);
  }
  function renderRevenue(envelope) {
    const body = envelope.body;
    const report = body?.report;
    const comparison = report?.validated_data?.validated_comparison;
    if (!comparison?.booking_total || !Array.isArray(comparison.booking_by_hotel) || !Array.isArray(comparison.performance_by_hotel)) {
      throw Object.assign(new Error(), {code: "INVALID_RESPONSE"});
    }
    const bookings = comparison.booking_total.reservas;
    const value = comparison.booking_total.valor_reservado_eur;
    const kpis = $("revenue-kpis"); kpis.replaceChildren();
    addKpi(kpis, "Reservas captadas", number(bookings?.after, true), "antes: " + number(bookings?.before, true), signed(bookings?.delta_pct, " %"));
    addKpi(kpis, "Valor reservado", number(value?.after) + " €", "antes: " + number(value?.before) + " €", signed(value?.delta_pct, " %"));
    addKpi(kpis, "Hoteles comparados", String(comparison.booking_by_hotel.length), "Captación y rendimiento realizado");
    const bookingRows = $("booking-rows"); bookingRows.replaceChildren();
    for (const hotel of comparison.booking_by_hotel) {
      addRow(bookingRows, [hotel.hotel, number(hotel.reservas?.before), number(hotel.reservas?.after), signed(hotel.reservas?.delta_pct, " %"), pair(hotel.valor_reservado_eur)], "hotel-total");
      for (const channel of comparison.booking_by_hotel_channel || []) {
        if (channel.hotel === hotel.hotel) addRow(bookingRows, ["↳ " + channel.canal, number(channel.reservas?.before), number(channel.reservas?.after), signed(channel.reservas?.delta_pct, " %"), pair(channel.valor_reservado_eur)]);
      }
    }
    const performanceRows = $("performance-rows"); performanceRows.replaceChildren();
    for (const hotel of comparison.performance_by_hotel) {
      addRow(performanceRows, [hotel.hotel, pair(hotel.ingresos_eur), pair(hotel.ocupacion_pct, " %") + " (" + signed(hotel.ocupacion_pct?.delta, " pp") + ")", pair(hotel.adr_eur), pair(hotel.revpar_eur)]);
    }
    const model = report.model_result || {};
    const accepted = model.narrative_status === "accepted" && model.model_completed === true && typeof model.generated_recommendations === "string";
    $("revenue-recommendations").textContent = accepted ? model.generated_recommendations : "";
    $("revenue-narrative-note").textContent = accepted
      ? "El modelo propone estas comprobaciones. No se atribuyen causas comerciales ni se aplican cambios de precio."
      : model.model_completed === false
        ? "El modelo no ha completado una respuesta válida. Se conserva el informe numérico verificado; no hay recomendaciones del modelo."
        : "La narrativa del modelo se ha descartado porque no cumplía el formato de comprobaciones. El informe numérico verificado se conserva.";
    metadata("revenue", envelope, body);
    $("revenue-empty").hidden = true; $("revenue-result").hidden = false;
  }
  function renderAttention(envelope) {
    const body = envelope.body;
    const booking = body?.conditions?.booking;
    if (!booking || typeof body.draft !== "string" || body.human_review_required !== true) throw Object.assign(new Error(), {code: "INVALID_RESPONSE"});
    $("attention-draft").textContent = body.draft;
    const list = $("booking-conditions"); list.replaceChildren();
    const fields = [
      ["Confirmación", booking.confirmation_number], ["Hotel", booking.hotel],
      ["Llegada", booking.arrival_date], ["Salida", booking.departure_date],
      ["Modificaciones", booking.allows_modification === true ? "Permitidas según condiciones" : booking.allows_modification === false ? "No permitidas" : "No informado"],
      ["Comisión indicada", booking.modification_fee === null || booking.modification_fee === undefined ? "No informada" : number(booking.modification_fee) + " · ver moneda en las condiciones"],
      ["No reembolsable", booking.is_non_refundable === true ? "Sí" : booking.is_non_refundable === false ? "No" : "No informado"],
      ["Disponibilidad comprobada", body.conditions.availability_checked === true ? "Sí" : "No"],
      ["Precio final calculado", body.conditions.final_change_price_calculated === true ? "Sí" : "No"],
      ["Reserva modificada", body.conditions.reservation_modified === true ? "Sí" : "No"]
    ];
    for (const [key, value] of fields) list.append(make("dt", key), make("dd", value ?? "No informado"));
    list.append(make("dt", "Condiciones"), make("dd", booking.guest_facing_summary || "No informadas"));
    metadata("atencion", envelope, body);
    $("atencion-empty").hidden = true; $("atencion-result").hidden = false;
  }
  async function runAgent(agent, payload) {
    if (state.busy || !state.identity) return;
    state.busy = true; updateControls(); notice("");
    $(agent + "-result").hidden = true; state.results[agent] = null;
    const started = Date.now();
    const describeProgress = () => status(agent, "Consultando el agente… " + Math.floor((Date.now() - started) / 1000) + " s. El primer acceso puede tardar mientras se inicia la sesión.", "loading");
    describeProgress();
    const ticker = setInterval(describeProgress, 1000);
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 280000);
    try {
      const response = await authenticatedFetch("/api/invoke/" + agent, {method: "POST", body: JSON.stringify(payload), signal: controller.signal});
      let envelope;
      try { envelope = await response.json(); } catch (_) { throw Object.assign(new Error(), {httpStatus: response.status}); }
      if (envelope && typeof envelope === "object" && typeof envelope.status === "number") state.results[agent] = envelope;
      if (!response.ok || !envelope || envelope.status < 200 || envelope.status >= 300) {
        throw Object.assign(new Error(), {httpStatus: response.status === 200 ? envelope?.status : response.status,
          code: envelope?.body?.error || envelope?.error});
      }
      if (envelope.body?.agent !== agent) throw Object.assign(new Error(), {code: "INVALID_RESPONSE"});
      if (agent === "revenue") renderRevenue(envelope); else renderAttention(envelope);
      const degraded = agent === "revenue" && envelope.body?.report?.model_result?.model_completed === false;
      status(agent, degraded ? "Informe numérico disponible. La generación del modelo no se ha completado." : "Consulta completada · " + number(Number(envelope.elapsed_ms) / 1000) + " s", degraded ? "error" : "success");
    } catch (error) {
      if (error.httpStatus === 401 || error.code === "AUTH_REQUIRED") {
        state.identity = null; $("login-button").hidden = false;
      }
      const message = error.name === "AbortError"
        ? "La espera ha superado el tiempo previsto. La solicitud podría seguir en curso; revisa las evidencias antes de repetirla."
        : error.code === "AUTH_REQUIRED" ? errorMessages.AUTH_REQUIRED : humanError(error.httpStatus, error.code);
      status(agent, message, "error");
      if (state.results[agent]) {
        const download = make("button", "Descargar evidencia del error", "button button-secondary button-small");
        download.addEventListener("click", () => downloadResult(agent));
        $(agent + "-status").append(make("br"), download);
      }
    } finally {
      clearInterval(ticker); clearTimeout(timeout); state.busy = false; updateControls();
    }
  }
  function sanitized(value) {
    if (Array.isArray(value)) return value.map(sanitized);
    if (value && typeof value === "object") return Object.fromEntries(Object.entries(value).map(([key, item]) => [key,
      /authorization|access[_-]?token|refresh[_-]?token|client[_-]?secret|password|api[_-]?key|cookie/i.test(key) ? "[REDACTED]" : sanitized(item)]));
    if (typeof value === "string") return value.replace(/Bearer\s+[^\s"'<>]+/gi, "Bearer [REDACTED]").replace(/eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+/g, "[REDACTED_JWT]");
    return value;
  }
  function downloadResult(agent) {
    if (!state.results[agent]) return;
    const artifact = {exported_at_utc: new Date().toISOString(), agent, response: sanitized(state.results[agent])};
    const blob = new Blob([JSON.stringify(artifact, null, 2) + "\n"], {type: "application/json"});
    const url = URL.createObjectURL(blob); const link = make("a");
    link.href = url; link.download = "altia-" + agent + "-" + new Date().toISOString().replace(/[:.]/g, "-") + ".json";
    document.body.append(link); link.click(); link.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  async function identify() {
    const response = await authenticatedFetch("/api/me");
    if (!response.ok) throw Object.assign(new Error(), {httpStatus: response.status});
    const identity = await response.json();
    if (!identity || typeof identity.oid !== "string") throw new Error();
    state.identity = identity;
    $("account-label").textContent = typeof identity.name === "string" && identity.name ? identity.name : "Cuenta conectada";
    $("login-button").hidden = true; $("logout-button").hidden = false;
    notice(""); updateControls();
  }
  async function initialize() {
    try {
      const response = await fetch("/api/config", {cache: "no-store", credentials: "omit", redirect: "error"});
      if (!response.ok) throw new Error();
      const config = await response.json();
      const uuid = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;
      if (!uuid.test(config.tenant_id) || !uuid.test(config.client_id) || typeof config.scope !== "string" || !config.scope || !window.msal) throw new Error();
      state.config = config;
      state.auth = new msal.PublicClientApplication({auth: {clientId: config.client_id,
        authority: "https://login.microsoftonline.com/" + config.tenant_id,
        redirectUri: location.origin + "/", postLogoutRedirectUri: location.origin + "/",
        navigateToLoginRequestUrl: false}, cache: {cacheLocation: "sessionStorage"},
        system: {loggerOptions: {piiLoggingEnabled: false, loggerCallback: () => {}}}});
      await state.auth.initialize();
      const result = await state.auth.handleRedirectPromise();
      state.redirectHandled = true;
      state.account = result?.account || state.auth.getActiveAccount() || state.auth.getAllAccounts()[0] || null;
      if (state.account) {
        state.auth.setActiveAccount(state.account); $("logout-button").hidden = false;
        try { await identify(); } catch (error) { notice(humanError(error.httpStatus, error.code), true); }
      } else notice("Conecta tu cuenta Microsoft autorizada para consultar los agentes de la demo.");
      updateControls();
    } catch (_) {
      notice("No se ha podido preparar el acceso al portal. Recarga la página o contacta con el responsable de la demo.", true);
      updateControls();
    }
  }
  for (const button of document.querySelectorAll("[data-agent]")) button.addEventListener("click", () => selectAgent(button.dataset.agent));
  $("login-button").addEventListener("click", async () => {
    if (!state.auth) return;
    $("login-button").disabled = true;
    try { await state.auth.loginRedirect({scopes: [state.config.scope], prompt: "select_account"}); }
    catch (_) { notice("No se ha podido iniciar la conexión con Microsoft. Vuelve a intentarlo.", true); updateControls(); }
  });
  $("logout-button").addEventListener("click", async () => {
    if (!state.auth || state.busy) return;
    state.identity = null; state.results = {revenue: null, atencion: null}; updateControls();
    for (const agent of ["revenue", "atencion"]) { $(agent + "-result").hidden = true; $(agent + "-empty").hidden = false; status(agent, ""); }
    try { await state.auth.logoutRedirect({account: state.account, postLogoutRedirectUri: location.origin + "/"}); }
    catch (_) { notice("No se ha podido cerrar la sesión de Microsoft. Cierra esta pestaña y revisa tu sesión.", true); }
  });
  $("run-revenue").addEventListener("click", () => runAgent("revenue", {}));
  $("attention-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const request = $("request-text").value.trim();
    if (!request || request.length > 4000) { status("atencion", "Escribe una petición de entre 1 y 4.000 caracteres.", "error"); return; }
    runAgent("atencion", {booking_id: $("booking-select").value, request});
  });
  const characterCount = () => { $("character-count").textContent = integer.format($("request-text").value.length) + " / 4.000"; };
  $("request-text").addEventListener("input", characterCount);
  $("booking-select").addEventListener("change", () => {
    const booking = $("booking-select").value;
    $("booking-description").textContent = descriptions[booking];
    $("request-text").value = questions[booking]; characterCount();
  });
  for (const agent of ["revenue", "atencion"]) $("download-" + agent).addEventListener("click", () => downloadResult(agent));
  // Preserve the OAuth response fragment until MSAL has consumed it.
  characterCount(); selectAgent(location.hash === "#atencion" ? "atencion" : "revenue", false); initialize();
})();
