import { adminPanel, timelinePanel, radarPanel, renderHistory, resultPanel } from "./views.js";
import { h, tag, intro, empty, field, routeTo, label, datum } from "./ui.js";

const root = document.querySelector("#root");
const state = {
  user: null, demo: false, institutions: [], institution: "", notices: [], history: [],
  mode: "text", draft: "", file: null, preview: "", latest: null, routeTick: 0
};
const nav = [
  ["verify", "Verify a request", "⌕"], ["history", "My history", "◷"],
  ["timeline", "Trust Timeline", "≣"], ["radar", "Scam Radar", "◎"],
  ["admin", "Administration", "▦"]
];
const roleNames = { student: "Student", admin: "Institution administrator", verifier: "Verification administrator" };
const samples = {
  mismatch: "Institution: Northbridge Institute\nReference: WIN-26\nFee category: Winter hostel fee\nAmount: INR 2400\nRecipient: winter@northbrldge.demo\nDue: 2026-12-31",
  matching: "Institution: Northbridge Institute\nReference: WIN-26\nFee category: Winter hostel fee\nAmount: INR 2400\nRecipient: winter@northbridge.demo\nDue: 2026-12-31"
};
const $ = s => document.querySelector(s);
const currentInstitution = () => state.institutions.find(i => i.id === state.institution);
const isAdmin = () => ["admin", "verifier"].includes(state.user?.role);
function note(message, error = false) {
  const box = $("#feedback");
  if (box) {
    box.className = "notice" + (error ? " error" : "");
    box.textContent = message;
  }
  $("#announce").textContent = message;
}
async function api(path, options = {}) {
  const request = { credentials: "same-origin", ...options };
  if (options.body && !(options.body instanceof FormData)) {
    request.headers = {"Content-Type": "application/json"};
    request.body = JSON.stringify(options.body);
  }
  let response;
  try { response = await fetch("/api/" + path, request); }
  catch { throw new Error("Could not reach PayProof. Check the local server and try again."); }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401 && state.user) {
      clearPrivateState();
      loginPage();
    }
    const details = Array.isArray(body.detail) ? body.detail.map(e => e.msg || String(e)).join(". ") : body.detail;
    throw new Error(details || "The request could not be completed (" + response.status + ").");
  }
  return body;
}
function clearFile() {
  if (state.preview) URL.revokeObjectURL(state.preview);
  state.preview = ""; state.file = null;
}
function clearPrivateState() {
  clearFile();
  Object.assign(state, {user:null, latest:null, history:[], institutions:[], notices:[], institution:"", draft:"", mode:"text"});
  state.routeTick++;
}
const brand = '<span class="brand"><span class="mark" aria-hidden="true">✓</span>PayProof</span>';
function loginPage() {
  document.title = "Sign in · PayProof";
  root.innerHTML = `<main id="main" class="login" tabindex="-1">
  <section class="loginhero">${brand}
    <div><p class="eyebrow">Payment verification</p><h1>Check a fee request before you pay.</h1>
    <p>Compare a message, document or QR code with a signed institutional notice. Inspect each difference and find the official contact.</p></div>
    <p class="credit">Verify the source. See the evidence. Protect the community.</p></section>
  <section class="loginformwrap"><div class="loginform">
    <h2>Open your workspace</h2>
    <p class="subtle">Sign in to review notices and verification evidence.</p>
    <form id="loginform">
      <label class="field"><span>Username</span><input name="username" autocomplete="username" required maxlength="128"></label>
      <label class="field"><span>Password</span><input name="password" type="password" autocomplete="current-password" required maxlength="256"></label>
      <button type="submit" class="primary">Sign in <span aria-hidden="true">→</span></button>
    </form>
    ${state.demo ? `<hr class="divider"><p class="label">Explore with a demo account</p>
    <p class="small">These shared roles use fictional Northbridge Institute records. Use synthetic requests only.</p>
    <div class="actions"><button data-demo="student">Student</button><button data-demo="admin">Institution admin</button><button data-demo="verifier">Verifier</button></div>` : ""}
    <div id="feedback" class="notice" role="status"></div>
  </div></section></main>`;
}
async function start() {
  const session = await api("session");
  state.user = session.user;
  state.demo = Boolean(session.demo);
  if (!state.user) { loginPage(); return; }
  state.institutions = await api("institutions");
  if (!state.institutions.some(i => i.id === state.institution)) {
    state.institution = state.user.institution || state.institutions[0]?.id || "";
  }
  await render();
}
function selector() {
  return `<label class="field"><span>Institution</span><select id="institution" required>${state.institutions.map(i =>
    `<option value="${h(i.id)}" ${i.id === state.institution ? "selected" : ""}>${h(i.name)}</option>`).join("")}</select></label>`;
}
function contactPanel() {
  const i = currentInstitution();
  if (!i) return "";
  return `<section class="panel pad hero-aside"><p class="eyebrow">Institution registry</p><h2>${h(i.name)}</h2>
    <dl class="metadata">${datum("Official contact", i.contact)}${datum("Website", i.website)}</dl></section>`;
}
function verifyPanel() {
  const picked = state.mode;
  const names = [["text","Paste message"],["document","Upload file"],["qr","Scan QR"]];
  const notice = state.notices.find(n => n.status === "approved") || state.notices[0];
  return `${intro("Student workspace","Verify a payment request","Select the institution, then compare your request with its registered payment instructions.")}
  <div class="grid"><div class="stack"><section class="panel">
    <div class="panelhead"><h2>Payment request</h2></div><form class="pad" id="verifyform">
      ${selector()}<div class="seg" role="group" aria-label="Request type">${names.map(([key,title]) =>
        `<button type="button" data-mode="${key}" aria-pressed="${picked === key}">${title}</button>`).join("")}</div>
      ${picked === "text" ? `<label class="field"><span>Payment message</span><textarea name="text" maxlength="20000" required placeholder="Paste the request, including the reference, recipient, amount and deadline.">${h(state.draft)}</textarea></label>` :
        `<label class="field"><span>${picked === "qr" ? "QR code image" : "Document or screenshot"}</span><input name="file" type="file" accept="${picked === "qr" ? ".png,.jpg,.jpeg" : ".pdf,.png,.jpg,.jpeg"}" ${state.file ? "" : "required"}><small>${picked === "qr" ? "Upload a PNG or JPG. Decoded links stay closed." : "Upload a PDF, JPG or PNG with readable payment instructions."}</small></label>`}
      ${state.file && picked !== "text" ? `<p class="small" id="fileinfo">Selected: ${h(state.file.name)}</p>` : ""}
      <p class="small">Leave out passwords, PINs, one-time codes and private bank details.</p>
      <div class="actions"><button class="primary" type="submit">Verify request <span aria-hidden="true">→</span></button></div>
    </form></section>
    ${state.demo ? `<section class="panel pad"><h3>Try a sample request</h3><p class="small">Explore the fictional winter hostel fee notice.</p>
    <div class="actions">${picked === "text" ? '<button data-sample="mismatch">Changed recipient</button><button data-sample="matching">Matching request</button>' :
    '<p>Choose a local image or PDF with synthetic payment details.</p>'}</div></section>` : ""}</div>
    <aside class="stack">${contactPanel()}<section class="panel pad"><p class="eyebrow">Notice reference</p>
    ${notice ? `<h2>${h(notice.category)}</h2><dl class="metadata">${datum("Reference",notice.id)}${datum("Version",notice.version)}${datum("Status",label(notice.status))}</dl>
    <div class="actions"><a href="#timeline">View Trust Timeline →</a></div>` : empty("No notices are registered for this institution.")}</section></aside></div>`;
}
function shell(route, body) {
  const active = route === "result" ? "verify" : route;
  const title = route === "result" ? "Scam X-Ray" : nav.find(([key]) => active === key)?.[1] || "Workspace";
  const links = items => items.map(([key,title,glyph]) => `<a href="#${key}" ${key === active ? 'aria-current="page"' : ""}><span class="glyph" aria-hidden="true">${glyph}</span>${title}</a>`).join("");
  document.title = title + " · PayProof";
  root.innerHTML = `<div class="frame"><aside class="side"><div class="sidebarhead">${brand}<button class="mobiletoggle" data-menu aria-expanded="false" aria-controls="workspace-nav">Menu</button></div>
    <nav id="workspace-nav" aria-label="Workspace"><p class="workspace-name">Workspace</p><div class="navlinks">${links(nav.slice(0,4))}</div></nav>
    ${isAdmin() ? `<nav aria-label="Administration"><p class="workspace-name">Institution tools</p><div class="navlinks">${links(nav.slice(4))}</div></nav>` : ""}
    <div class="sidefooter"><div><strong>${h(state.user.username)}</strong><br><small>${h(roleNames[state.user.role] || state.user.role)}</small></div><button data-logout>Sign out</button></div>
    </aside><div class="surface"><header class="topbar"><span class="crumb">Workspace &nbsp;/&nbsp; <b>${h(title)}</b></span>
    ${state.demo ? '<span class="mode">Local demo</span>' : ""}</header>
    <main class="workspace" id="main" tabindex="-1"><div id="feedback" class="notice" role="status"></div>${body}</main></div></div>`;
}
async function render() {
  if (!state.user) return loginPage();
  let [route, id] = location.hash.slice(1).split("/");
  if (!route || (!nav.some(n => n[0] === route) && route !== "result")) route = "verify";
  if (route === "admin" && !isAdmin()) route = "verify";
  const tick = ++state.routeTick;
  shell(route, '<p class="empty" role="status">Loading workspace…</p>');
  try {
    const query = "?institution=" + encodeURIComponent(state.institution);
    let body;
    if (["admin","verify","timeline"].includes(route)) {
      state.notices = state.institution ? await api("notices"+query) : [];
      if (route === "verify") body = verifyPanel();
      if (route === "timeline") body = timelinePanel(state.notices, selector(), currentInstitution());
      if (route === "admin") body = adminPanel(state.notices, selector(), currentInstitution(), state.user.role);
    } else if (route === "history") {
      state.history = await api("history");
      body = renderHistory(state.history, state.institutions);
    } else if (route === "result" && id) {
      const result = await api("history/"+encodeURIComponent(id));
      const preview = state.latest === result.id ? state.preview : "";
      body = resultPanel(result, state.institutions, preview);
    } else if (route === "radar") {
      const incidents = await api("radar"+query);
      body = radarPanel(incidents, selector(), isAdmin());
    } else { routeTo("history"); return; }
    if (tick !== state.routeTick) return;
    shell(route,body);
    for (const overlay of document.querySelectorAll("[data-box]")) {
      const [x,y,w,hh] = overlay.dataset.box.split(",").map(Number);
      if ([x,y,w,hh].every(v => Number.isFinite(v) && v >= 0 && v <= 1)) {
        Object.assign(overlay.style,{left:x*100+"%",top:y*100+"%",width:w*100+"%",height:hh*100+"%"});
      }
    }
    $("#main").focus({preventScroll:true});
  } catch (err) {
    if (tick !== state.routeTick) return;
    shell(route, '<button data-retry>Try again</button>');
    note(err.message, true);
  }
}
async function act(element, task) {
  if (element?.disabled) return;
  if (element) { element.disabled = true; element.setAttribute("aria-busy","true"); }
  try { await task(); }
  catch (err) { note(err.message,true); }
  finally { if (element) {element.disabled = false; element.removeAttribute("aria-busy");} }
}
function selectFile(file) {
  clearFile(); state.file = file;
  if (file && ["image/png","image/jpeg"].includes(file.type)) state.preview = URL.createObjectURL(file);
}
root.addEventListener("input", event => {
  if (event.target.name === "text") state.draft = event.target.value;
});
root.addEventListener("change", event => {
  if (event.target.id === "institution") {
    state.institution = event.target.value;
    render();
  }
  if (event.target.name === "file" && event.target.closest("#verifyform")) {
    selectFile(event.target.files[0]);
    const info = $("#fileinfo");
    if (info) info.textContent = state.file ? "Selected: "+state.file.name : "";
  }
});
root.addEventListener("click", event => {
  const el = event.target.closest("button");
  if (!el || el.type === "submit" && el.form) return;
  const d = el.dataset;
  act(el, async () => {
    if ("menu" in d) { el.setAttribute("aria-expanded", $(".side").classList.toggle("open")); return; }
    if ("retry" in d) { await render(); return; }
    if ("demo" in d) {
      await api("demo-login",{method:"POST",body:{role:d.demo}});
      history.replaceState(null,"","#"+(d.demo==="student" ? "verify" : "admin"));
      await start(); return;
    }
    if ("logout" in d) {
      await api("logout",{method:"POST",body:{}});
      clearPrivateState(); history.replaceState(null,"",location.pathname); loginPage(); return;
    }
    if ("mode" in d) {
      if (state.mode !== d.mode) { clearFile(); state.mode = d.mode; await render(); }
      return;
    }
    if ("sample" in d) { state.draft = samples[d.sample]; const area = $('textarea[name="text"]'); area.value = state.draft; area.focus(); return; }
    if ("sampleFile" in d) {
      const response = await fetch("/api/demo-files/"+encodeURIComponent(d.sampleFile));
      if (!response.ok) throw new Error("This sample could not be loaded.");
      const blob = await response.blob();
      const file = new File([blob],d.sampleFile,{type:d.sampleFile.endsWith(".pdf") ? "application/pdf" : "image/png"});
      selectFile(file); await render(); note("Sample selected. Choose Verify request to compare it."); return;
    }
    if ("suspicion" in d) {
      const response = await api("history/"+encodeURIComponent(d.suspicion)+"/report-suspicion",{method:"POST",body:{}});
      note(response.message || "Report received for institutional review."); return;
    }
    if ("decision" in d) {
      if (d.decision === "revoke" && !confirm("Revoke this notice version? Students will see its revoked status.")) return;
      const parts = [d.institution,d.id,d.version].map(encodeURIComponent).join("/");
      await api("notices/"+parts+"/"+d.decision,{method:"POST",body:{}});
      await render(); note(d.decision === "approve" ? "Notice approved." : "Notice revoked."); return;
    }
    if ("review" in d) {
      const status = el.closest("form").elements.status.value;
      await api("radar/"+encodeURIComponent(d.review)+"/review",{method:"POST",body:{status}});
      await render(); note("Review status updated.");
    }
  });
});
root.addEventListener("submit", event => {
  event.preventDefault();
  const form = event.target;
  const data = new FormData(form);
  act(event.submitter || form.querySelector("button"), async () => {
    if (form.getAttribute("id") === "loginform") {
      await api("login",{method:"POST",body:Object.fromEntries(data)});
      history.replaceState(null,"","#verify"); await start(); return;
    }
    if (form.getAttribute("id") === "verifyform") {
      data.set("institution",state.institution);
      data.set("mode",state.mode === "qr" ? "qr" : "document");
      if (state.mode !== "text") {
        if (!state.file) throw new Error("Choose a document or image to verify.");
        data.set("file",state.file);
      }
      note("Comparing the request with signed records…");
      const result = await api("verify",{method:"POST",body:data});
      state.latest = result.id; routeTo("result/"+encodeURIComponent(result.id)); return;
    }
    if (form.getAttribute("id") === "noticeform") {
      data.set("institution",state.institution);
      await api("notices",{method:"POST",body:data}); await render(); note("Draft registered for verifier approval."); return;
    }
    if (form.getAttribute("id") === "contactform") {
      await api("institutions/"+encodeURIComponent(state.institution),{method:"PUT",body:Object.fromEntries(data)});
      state.institutions = await api("institutions"); await render(); note("Institution contact updated."); return;
    }
    if (form.dataset.reviewId) {
      await api("radar/"+encodeURIComponent(form.dataset.reviewId)+"/review",{method:"POST",body:Object.fromEntries(data)});
      await render(); note("Review status updated.");
    }
  });
});
window.addEventListener("hashchange", () => { if (state.user) render(); });
start().catch(err => { loginPage(); note(err.message,true); });
