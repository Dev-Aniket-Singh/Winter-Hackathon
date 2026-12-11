export const h = value => String(value ?? "").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
export function label(value) { const s=String(value ?? "").replaceAll("_"," "); return s.charAt(0).toUpperCase()+s.slice(1); }
export const routeTo = hash => {location.hash = hash;};
export const empty = s => '<p class="empty">'+h(s)+'</p>';
export const intro = (eyebrow,title,description) => `<header class="intro"><p class="eyebrow">${h(eyebrow)}</p><h1>${h(title)}</h1><p>${h(description)}</p></header>`;
export const datum = (key,value) => `<div><dt>${h(key)}</dt><dd>${h(value ?? "Unavailable")}</dd></div>`;
export function tone(value) {
  const s = String(value || "").toLowerCase();
  if (/mismatch|revoked|invalid|different|tamper|confirmed|conflict/.test(s)) return "bad";
  if (/expired|manual|outdated|insufficient|missing|unregistered|unknown|review|uncertain|incomplete|draft|low|unreadable|superseded/.test(s)) return "warn";
  if (/match|approved|^valid$|resolved/.test(s)) return "good";
  return "";
}
export const tag = value => `<span class="tag ${tone(value)}"><span aria-hidden="true">${({good:"✓",warn:"!",bad:"×"})[tone(value)]||"·"}</span>${h(label(value))}</span>`;
export function field(name,title,type="text",value="",extra="") {
  return `<label class="field"><span>${h(title)}</span><input name="${h(name)}" type="${h(type)}" value="${h(value)}" ${extra} required></label>`;
}
export function stamp(iso) {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? String(iso || "Time unavailable") : date.toLocaleString(undefined,{dateStyle:"medium",timeStyle:"short"});
}
