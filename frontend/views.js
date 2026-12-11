import {h, tag, intro, empty, datum, field, stamp} from "./ui.js";

export function timelinePanel(notices, selector, institution) {
  return intro("Institution registry","Trust Timeline","Approved versions and their history.") + selector +
    (notices.length ? '<div class="stack">'+notices.map(n => `<section class="panel pad">
      <div class="panelhead"><h2>${h(n.id)} · version ${h(n.version)}</h2>${tag(n.status)}</div>
      <p>${h(n.change || n.category)}</p><dl class="metadata">
      ${datum("Amount",n.currency+" "+n.amount)}${datum("Recipient",n.recipient)}
      ${datum("Deadline",n.deadline)}${datum("Registered",stamp(n.registered))}
      ${datum("Signature",n.signature_valid?"Verified":"Could not verify")}</dl>
      </section>`).join("")+'</div>' : empty("No notices are registered."));
}
export function adminPanel(notices, selector, institution, role) {
  return intro("Institution tools","Notice administration","Register drafts and review each version before approval.")+
    selector+`<div class="grid"><section class="panel pad"><h2>Register a notice</h2>
    <form id="noticeform" class="stack">
      ${field("id","Notice reference")}${field("category","Fee category")}
      ${field("amount","Amount","text")}${field("currency","Currency","text","INR")}
      ${field("recipient","Recipient handle")}${field("issued","Issue date","date")}
      ${field("deadline","Deadline","date")}${field("change","Change summary","text","","maxlength=250")}
      <label class="field"><span>Original document</span><input type="file" name="document" accept=".pdf,.png,.jpg,.jpeg,.txt"></label>
      <button class="primary" type="submit">Register draft</button></form></section>
    <div class="stack"><section class="panel pad"><h2>Official contact</h2>
      <form id="contactform" class="stack">
      ${field("website","Official website","url",institution?.website||"")}
      ${field("contact","Official contact","text",institution?.contact||"")}
      <button type="submit">Save contact</button></form></section>
    <section class="panel pad"><h2>Notice decisions</h2>${notices.length?notices.map(n=>`<div class="record">
      <strong>${h(n.id)} · v${h(n.version)}</strong>${tag(n.status)}
      <p>${h(n.category)} · ${h(n.currency)} ${h(n.amount)}</p>
      <div class="actions">${role==="verifier"&&n.status==="draft"?`<button data-decision="approve" data-institution="${h(n.institution)}" data-id="${h(n.id)}" data-version="${h(n.version)}">Approve</button>`:""}
      ${["approved","superseded"].includes(n.status)?`<button data-decision="revoke" data-institution="${h(n.institution)}" data-id="${h(n.id)}" data-version="${h(n.version)}">Revoke</button>`:""}</div></div>`).join(""):empty("No notices registered.")}</section></div></div>`;
}
export function renderHistory(history) {
  return intro("Student workspace","My history","Your recent comparisons.")+
  (history.length?'<div class="stack">'+history.map(r=>`<a class="panel pad record" href="#result/${encodeURIComponent(r.id)}">
    <strong>${h(r.outcome)}</strong><p>${h(stamp(r.created))} · ${h(r.institution)} · ${h(r.source)}</p></a>`).join("")+'</div>':empty("Your verification history is empty."));
}
export function radarPanel(incidents,selector,canReview) {
  return intro("Community reports","Scam Radar","Repeated reports are signals for review.")+selector+
    (incidents.length?'<div class="stack">'+incidents.map(i=>`<section class="panel pad">
    <div class="panelhead"><h2>${h(i.pattern)} discrepancy</h2>${tag(i.status)}</div>
    <p>${h(i.count)} distinct reporter${i.count===1?"":"s"} · updated ${h(stamp(i.updated))}</p>
    ${canReview?`<form data-review-id="${h(i.id)}" class="actions"><label>Status
      <select name="status"><option value="reviewing">Reviewing</option><option value="confirmed">Confirmed</option><option value="resolved">Resolved</option></select></label>
      <button type="submit">Update</button></form>`:""}</section>`).join("")+'</div>':empty("No community reports yet."));
}
export function resultPanel(result, institutions, preview) {
  const rows=result.fields.map(f=>`<div class="record comparison">
    <div><strong>${h(f.key)}</strong><br>${tag(f.status)}</div>
    <div><small>Registered</small><br>${h(f.expected)}</div>
    <div><small>Received</small><br>${h(f.observed||"Missing")}</div>
    <div><small>Evidence</small><br>${h(f.snippet||"No extract")} ${f.page?" · page "+h(f.page):""}<br><small>Confidence ${Math.round(f.confidence*100)}%</small></div>
    </div>`).join("");
  const notice=result.notice;
  return intro("Scam X-Ray",result.outcome,"Inspect each field against the registered institutional notice.")+
    `<div class="grid"><section class="panel pad"><h2>Received request</h2>
      ${preview?`<img src="${h(preview)}" alt="Uploaded request preview" style="max-width:100%">`:""}
      ${rows||empty("No comparable fields could be extracted.")}
      </section><aside class="stack"><section class="panel pad"><h2>Registered notice</h2>
      ${notice?`<p><strong>${h(notice.id)} · version ${h(notice.version)}</strong></p>
      ${tag(notice.status)} <p>Signature ${notice.signature_valid?"verified":"could not be verified"}</p>
      <dl class="metadata">${datum("Amount",notice.currency+" "+notice.amount)}
      ${datum("Recipient",notice.recipient)}${datum("Deadline",notice.deadline)}</dl>`:empty("No registered notice matched.")}
      </section><section class="panel pad"><h2>Next step</h2>
      <p>Confirm with ${h(result.contact?.contact||"the institution")} before paying. A comparison cannot guarantee a safe transaction.</p>
      ${result.warnings.map(w=>`<p class="notice">${h(w)}</p>`).join("")}
      <div class="actions"><a href="/api/history/${encodeURIComponent(result.id)}/report">Download report</a>
      <button data-suspicion="${h(result.id)}">Report concern</button></div></section></aside></div>`;
}
