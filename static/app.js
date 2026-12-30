"use strict";
const $ = id => document.getElementById(id);
const root = $("app"), modal = $("modal");
const titles = {home:"Overview",products:"Products",stock:"Stock history",orders:"Orders",
  customers:"Customers",suppliers:"Suppliers",team:"Team",logs:"Activity log"};
const paths = {
 home:"M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
 products:"M3 7l9-5 9 5v10l-9 5-9-5zM3 7l9 5 9-5M12 22V12M7.5 4.5l9 5",
 stock:"M3 7h18l-4-4M21 17H3l4 4",
 orders:"M5 3h14v18l-3-2-4 2-4-2-3 2zM9 8h6M9 12h6",
 customers:"M15 21v-2a5 5 0 00-5-5H7a5 5 0 00-5 5v2M12 7a4 4 0 11-8 0 4 4 0 018 0M16 3a4 4 0 010 8m1 4q5 0 5 6",
 suppliers:"M1 17V5h13v12H7m7-9h5l4 5v4h-3M7 18a2 2 0 11-4 0 2 2 0 014 0m14 0a2 2 0 11-4 0 2 2 0 014 0",
 team:"M12 2l9 4v6q0 6-9 10Q3 18 3 12V6zM8 12l3 3 5-6",
 logs:"M2 12h5l3-8 4 16 3-8h5", plus:"M12 5v14M5 12h14", close:"M6 6l12 12M6 18L18 6",
 menu:"M3 6h18M3 12h18M3 18h18", search:"M17 10a7 7 0 11-14 0 7 7 0 0114 0M15 15l6 6",
 out:"M10 4H4v16h6m-1-8h12m-5-5 5 5-5 5", export:"M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5",
 trend:"M3 18l7-8 4 4 7-9M14 5h7v7", money:"M6 4h12M6 9h12M6 4h4a5 5 0 010 10H7l8 7",
 moon:"M21 14a9 9 0 01-11-11 9.4 9.4 0 1011 11z", bell:"M4 17q2-3 2-8a6 6 0 1112 0q0 5 2 8zM10 21h4",
 alert:"M12 3L2 21h20zM12 10v4M12 17v.2", arrow:"M4 12h16m-6-6 6 6-6 6",
 edit:"M4 16L17 3l4 4L8 20l-5 1zM14 6l4 4", bag:"M4 7h16l1 14H3zM9 10V6a3 3 0 016 0v4"
};
const icon = k => `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[k]}"/></svg>`;
const esc = x => String(x ?? "").replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");
const cash = n => "₹"+(n/100).toLocaleString("en-IN",{minimumFractionDigits:n%100?2:0,maximumFractionDigits:2});
const money = v => Math.round(Number(v)*100);
const sum = (list,key) => list.reduce((s,o)=>s+Number(o[key]),0);
const initials = name => esc(name.trim().split(/\s+/).slice(0,2).map(w=>w[0]).join("").toUpperCase());
const brand = '<div class="brand"><img src="/static/logo.svg" width="35" height="35" alt="">StockFlow</div>';
const btn = (label,cmd,id="",kind="light") => `<button type="button" class="${kind}" data-do="${cmd}" data-id="${id}">${label}</button>`;
const field = (label,name,value="",type="text",attr="required") => `<label>${label}<input name="${name}" value="${esc(value)}" type="${type}" ${attr}></label>`;
const options = (rows,value) => rows.map(r=>`<option value="${r.id}" ${r.id==value?"selected":""}>${esc(r.name)}</option>`).join("");
const date = d => new Date(d.slice(0,10)+"T12:00:00").toLocaleDateString("en-GB",{day:"numeric",month:"short",year:"numeric"});
const badge = (txt,kind="")=>`<span class="badge ${kind}">${txt}</span>`;
const orderNo = n=>"#SF-"+String(n).padStart(4,"0");
let data, owner, tab="home", page=0, filter="", query="", period=7, timer, cart, ref;
const low = p=>p.stock<=p.minimum;
const product = id=>data.products.find(p=>p.id==id);
const contacts = kind=>data.contacts.filter(c=>c.kind===kind);
const photo = p=>p.photo?`<img class="thumb" src="/api/images/${p.id}" alt="" loading="lazy">`:`<span class="thumb tint${p.id%4}">${icon("products")}</span>`;
const productName = (p,codes=false)=>`<div class="inline">${photo(p)}<div><strong>${esc(p.name)}</strong><small>${esc(p.sku || p.category)}${codes&&p.barcode?" · "+esc(p.barcode):""}</small></div></div>`;
function notify(msg){
  clearTimeout(timer); $("notice").textContent=msg; $("notice").hidden=false;
  timer=setTimeout(()=>$("notice").hidden=true,4200);
}
async function api(path,body){
  const response = await fetch("/api/"+path,body===undefined?{}:{
    method:"POST",headers:{"Content-Type":"application/json","X-StockFlow":"1"},body:JSON.stringify(body)});
  if(!response.ok){
    const {detail}=await response.json().catch(()=>({}));
    if(response.status===401 && path!=="login"){
      modal.close(); history.replaceState(null,"","/login"); accountPage("login");
    }
    throw Error(Array.isArray(detail)?detail[0].loc.at(-1)+" — "+detail[0].msg:detail || "Request failed. Refresh and try again.");
  }
  return response.json();
}
let settings;
function accountPage(mode,email="",notice=""){
  data=null;
  const signup=mode==="signup", login=mode==="login", forgot=mode==="forgot-password", reset=mode==="reset-password";
  const byEmail=settings.email_reset;
  const titles={login:"Welcome back",signup:"Create your store","forgot-password":"Forgot password?","reset-password":"Reset password"};
  const subtitle=signup?"Register as an owner. Your store has its own team, inventory and orders.":
    login?"Sign in to manage your store.":forgot?"Enter the email you use to sign in.":"Enter your one-time code and a new password.";
  const action=signup?"Sign up":login?"Sign in":reset?"Reset password":byEmail?"Send reset code":"Continue";
  const localHint="On the store computer, open Get reset code.bat in your StockFlow folder and enter your registered email. Copy the code here within 15 minutes.";
  const pwd=(label,name)=>field(label,name,"","password",`required minlength="10" maxlength="128" autocomplete="${login?"current-password":"new-password"}" placeholder="At least 10 characters"`);
  document.title=titles[mode]+" · StockFlow";
  root.innerHTML=`<main class="auth"><form id="${mode}" class="panel">
    ${brand}
    ${login||signup?`<div class="auth-tabs"><a href="/login" class="${login?"selected":""}">Sign in</a><a href="/signup" class="${signup?"selected":""}">Sign up</a></div>`:""}
    <div><h1>${titles[mode]}</h1><p>${subtitle}</p></div>
    ${notice?`<div class="hint" role="status">${notice}</div>`:""}
    ${signup?`<div class="pair">${field("Store name","shop","","text",'required maxlength="70" autocomplete="organization"')}${field("Your name","name","","text",'required maxlength="65" autocomplete="name"')}</div>`:""}
    ${field("Email","email",email,"email",'required autocomplete="username" maxlength="150"')}
    ${reset&&!byEmail?`<div class="hint">${settings.offline_reset?localHint:"Email delivery is unavailable. Contact your server administrator."}</div>`:""}
    ${reset?field("Reset code","code","","text",'required autocomplete="one-time-code"'):""}
    ${forgot?"":pwd(reset?"New password":"Password","password")}
    ${reset||signup?pwd("Confirm password","confirm"):""}
    ${signup&&settings.key?field("Registration key","key","","password"):""}
    ${signup?'<label class="check"><input name="sample" type="checkbox"> Include 30 days of example sales and products</label><small>Leave unchecked to start with an empty store.</small>':""}
    ${login?'<a href="/forgot-password">Forgot password?</a>':""}
    <p class="error" role="alert"></p><button class="primary">${action} ${icon("arrow")}</button>
    <div class="auth-foot">${login?'New to StockFlow? <a href="/signup">Create an account</a>':signup?'Already have an account? <a href="/login">Sign in</a>':'<a href="/login">Back to sign in</a>'}</div>
    </form></main>`;
}
async function refresh(){
  data=await api("store"); owner=data.user.role==="admin";
  if(!owner && !["products","customers","orders"].includes(tab)) tab="orders";
  shell();
}
function go(name,selection=""){
  tab=name; page=0; query=""; filter=selection; shell(); window.scrollTo(0,0);
}
function shell(){
  const link=k=>btn(icon(k)+titles[k],"go",k,tab===k?"nav active":"nav");
  const nav=(keys)=>keys.map(link).join("");
  root.innerHTML=`<aside>${brand}<div class="shop">${icon("bag")} <b>${esc(data.shop)}</b></div>
    <nav><small>Workspace</small>${nav(owner?["home","products","stock","orders","customers","suppliers"]:["orders","products","customers"])}
    ${owner?"<small>Administration</small>"+nav(["team","logs"]):""}</nav>
    <div class="profile"><span class="avatar">${initials(data.user.name)}</span><div><strong>${esc(data.user.name)}</strong><small>${owner?"Store owner":"Employee"}</small></div>${btn(icon("out")+"<span>Sign out</span>","logout","","plain")}</div>
  </aside><div class="shade" data-do="menu"></div>
  <main class="workspace"><header><div class="inline">${btn(icon("menu"),"menu","","plain mobile")}<span class="crumb">Workspace &nbsp; / &nbsp;</span><b>${titles[tab]}</b></div>
  <div class="inline"><span class="today">${date(data.today)}</span>${btn(icon("moon"),"theme","","plain")}${btn(icon("bell")+(data.products.some(low)?"<i></i>":""),"alerts","","plain")}<span class="avatar">${initials(data.user.name)}</span></div></header>
  <div class="content" id="content"></div></main>`;
  document.querySelectorAll(".plain").forEach(b=>b.setAttribute("aria-label",({menu:"Toggle navigation",theme:"Toggle color theme",alerts:"Low stock",logout:"Sign out"})[b.dataset.do]));
  if(tab==="home") overview(); else listPage();
}
const newOrder = ()=>btn(icon("plus")+"New order","sale","","primary");
const exportBtn = ()=>btn(icon("export")+"Export CSV","export");
const heading = (title,desc,actions)=>`<div class="between heading"><div><h1>${title}</h1><p>${desc}</p></div><div class="inline">${actions}</div></div>`;
function table(head,rows){
  if(!rows.length)return '<div class="empty">No records to display</div>';
  return `<div class="scroll"><table><thead><tr>${head.map(h=>"<th>"+h+"</th>").join("")}</tr></thead><tbody>${rows.map(r=>"<tr>"+r.map(v=>"<td>"+v+"</td>").join("")+"</tr>").join("")}</tbody></table></div>`;
}
function orderTable(orders,mini=false){
  return table(["Order","Customer",...mini?[]:["Date","Sold by"],"Status","Total",""],
    orders.map(o=>[btn(orderNo(o.id),"invoice",o.id,"text"),esc(o.buyer),...mini?[]:[date(o.created),esc(o.seller)],
    o.status==="Completed"?badge("Completed"):badge("Cancelled","grey"),cash(o.total),btn("View","invoice",o.id,"text")]));
}
function overview(){
  const orders=data.orders.filter(o=>o.status==="Completed"), alerts=data.products.filter(low).sort((a,b)=>a.stock-b.stock);
  const today=orders.filter(o=>o.created.startsWith(data.today)), month=orders.filter(o=>o.created.startsWith(data.today.slice(0,7)));
  const revenue=rows=>sum(rows,"total")-sum(rows,"tax");
  const kpi=(i,t,v,sub,tint)=>`<article class="panel metric"><div class="inline"><span class="thumb tint${tint}">${icon(i)}</span>${t}</div><h2>${v}</h2><small>${sub}</small></article>`;
  $("content").innerHTML=heading("Overview","A snapshot of your store’s sales and inventory.",exportBtn()+newOrder())+
    `<div class="metrics">
    ${kpi("money","Today’s sales",cash(revenue(today)),today.length+" completed orders",0)}
    ${kpi("trend","Monthly revenue",cash(revenue(month)),"After discounts, before GST",1)}
    ${kpi("bag","Gross profit",cash(sum(month,"profit")),"This month",2)}
    ${kpi("products","Products",data.products.length,sum(data.products,"stock").toLocaleString("en-IN")+" units in stock",3)}
    </div><div class="dashboard">
    <section class="panel chart"><div class="between"><h3>Sales trend</h3><select aria-label="Chart range" id="range"><option value="7">Last 7 days</option><option value="30" ${period===30?"selected":""}>Last 30 days</option></select></div><div id="graph"></div></section>
    <section class="panel"><div class="between pad"><h3>Stock alerts <em>${alerts.length}</em></h3>${btn("View all","alerts","","text")}</div>
    ${alerts.slice(0,4).map(p=>`<div class="between rank">${productName(p)}${btn(p.stock?p.stock+" left":"Out of stock","adjust",p.id,p.stock?"badge amber":"badge red")}</div>`).join("")||'<div class="empty">All products above minimum</div>'}</section>
    <section class="panel"><div class="between pad"><h3>Recent orders</h3>${btn("View all","go","orders","text")}</div>${orderTable(data.orders.slice(0,5),true)}</section>
    <section class="panel"><div class="between pad"><h3>Top sellers</h3><small>All time</small></div>${data.top.map(p=>`<div class="rank between">${productName(product(p.id)||p)}<b>${p.units} sold</b></div>`).join("")||'<div class="empty">Complete your first order</div>'}</section>
    </div>`;
  drawChart(orders); $("range").onchange=e=>{period=+e.target.value;drawChart(orders)};
}
function drawChart(orders){
  const dates=Array.from({length:period},(_,i)=>{let d=new Date(data.today);d.setUTCDate(d.getUTCDate()+i-period+1);return d.toISOString().slice(0,10)});
  const values=dates.map(day=>orders.reduce((s,o)=>s+(o.created.startsWith(day)?o.total-o.tax:0),0));
  const max=Math.max(40000,Math.ceil(Math.max(...values)/40000)*40000);
  const x=i=>66+490*i/(period-1), y=v=>180-160*v/max;
  const line=values.map((v,i)=>x(i)+","+y(v)).join(" ");
  $("graph").innerHTML=`<h2>${cash(values.reduce((a,b)=>a+b,0))}</h2>
    <svg viewBox="0 0 580 216" role="img" aria-label="Daily sales in rupees">
    <defs><linearGradient id="fill" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#12b589" stop-opacity=".24"/><stop offset="1" stop-color="#12b589" stop-opacity=".01"/></linearGradient></defs>
    ${[0,1,2,3,4].map(i=>`<path d="M66 ${180-40*i}H562" stroke="var(--line)" stroke-dasharray="4 4"/><text x="55" y="${184-40*i}" text-anchor="end">${cash(max*i/4)}</text>`).join("")}
    <polygon points="66,180 ${line} 556,180" fill="url(#fill)"/><polyline points="${line}" fill="none" stroke="#0aaa80" stroke-width="3" stroke-linejoin="round"/>
    ${values.map((v,i)=>`<circle cx="${x(i)}" cy="${y(v)}" r="${period===7?4:2.4}" stroke="#0aaa80" stroke-width="2" fill="var(--panel)"><title>${dates[i]} · ${cash(v)}</title></circle>${period===7||i%6===0||i===29?`<text x="${x(i)}" y="206" text-anchor="middle">${date(dates[i]).slice(0,-5)}</text>`:""}`).join("")}</svg>`;
}

function listPage(){
  const actions={products:owner?btn(icon("plus")+"Add product","product","","primary"):newOrder(),
    orders:newOrder(),team:btn("Add employee","employee","","primary"),customers:btn("Add customer","contact","customer","primary"),
    suppliers:btn("Add supplier","contact","supplier","primary")};
  const choices={products:["Low stock","Out of stock","In stock"],orders:["Completed","Cancelled"]}[tab];
  const descriptions={products:"Manage your catalog and stock levels.",orders:owner?"View sales and print invoices.":"Your sales and invoices.",stock:"Latest 1,000 stock movements.",logs:"Latest 500 actions in your store.",team:"Manage employee access."};
  $("content").innerHTML=heading(titles[tab],descriptions[tab]||"Your store directory.",exportBtn()+(actions[tab]||""))+
  `<div class="panel"><div class="tools"><label class="search">${icon("search")}<input id="query" aria-label="Search records" placeholder="Search ${titles[tab].toLowerCase()}…" value="${esc(query)}"></label>
   ${choices?`<select id="filter" aria-label="Filter"><option value="">All statuses</option>${choices.map(c=>`<option ${filter===c?"selected":""}>${c}</option>`).join("")}</select>`:""}</div>
   <div id="results"></div></div>`;
  $("query").oninput=e=>{query=e.target.value;page=0;results()};
  if($("filter"))$("filter").onchange=e=>{filter=e.target.value;page=0;results()};
  results();
}
function records(){
  const items=tab==="customers"||tab==="suppliers"?contacts(tab.slice(0,-1)):tab==="home"?data.orders:data[tab==="stock"?"moves":tab];
  return items.filter(r=>{
    if(filter && tab==="products" && !(filter==="Low stock"?low(r):filter==="Out of stock"?r.stock===0:!low(r)))return false;
    if(filter && tab==="orders" && r.status!==filter)return false;
    return (Object.values(r).join(" ")+" "+(tab==="orders"?orderNo(r.id):"")).toLowerCase().includes(query.trim().toLowerCase());
  });
}
function results(){
  const rows=records(),pages=Math.max(1,Math.ceil(rows.length/10));
  page=Math.min(page,pages-1);
  const list=rows.slice(page*10,page*10+10);
  let view;
  if(tab==="products"){
    view=table(["Product","Category","Available","Status",...owner?["Cost"]:[],"Price","Actions"],list.map(p=>[
      productName(p,true),esc(p.category),p.stock,!p.stock?badge("Out of stock","red"):low(p)?badge("Low stock","amber"):badge("In stock"),
      ...owner?[cash(p.cost)]:[],cash(p.price),owner?btn("Adjust","adjust",p.id,"text")+btn("Edit","product",p.id,"text"):btn("Sell","sale",p.id,"text")]));
  }else if(tab==="orders")view=orderTable(list);
  else if(tab==="stock")view=table(["Product","Change","Balance","Reason","By","Date · IST"],list.map(m=>[productName(m),badge((m.change_qty>0?"+":"")+m.change_qty,m.change_qty<0?"amber":""),m.balance,esc(m.reason),esc(m.staff),m.created]));
  else if(tab==="team")view=table(["Name","Email","Role","Access",""],list.map(m=>[esc(m.name),esc(m.email),m.role,m.active?badge("Active"):badge("Disabled","grey"),m.role==="admin"?"":btn(m.active?"Disable":"Enable","toggle",m.id,"text")]));
  else if(tab==="logs")view=table(["Date · IST","User","Action","Details"],list.map(m=>[m.created,esc(m.name),esc(m.event),esc(m.detail)]));
  else view=table(["Name","Phone","Email"],list.map(c=>[esc(c.name),esc(c.phone||"—"),esc(c.email||"—")]));
  $("results").innerHTML=view+`<div class="between pad"><small>${rows.length} records · Page ${page+1} of ${pages}</small><div class="inline">${page?btn("Previous","prev"):""}${page+1<pages?btn("Next","next"):""}</div></div>`;
}
function exportCsv(){
  const rows=records();
  if(!rows.length)return notify("There are no records to export.");
  const keys=Object.keys(rows[0]), prices=["price","cost","total","tax","discount","profit"];
  const quote=x=>'"'+String(x??"").replace(/^\s*[=+@-]/,s=>typeof x==="number"?s:"'"+s).replaceAll('"','""')+'"';
  const lines=[keys.map(k=>prices.includes(k)?k+"_INR":k),...rows.map(r=>keys.map(k=>prices.includes(k)?r[k]/100:r[k]))];
  const url=URL.createObjectURL(new Blob(["\ufeff"+lines.map(line=>line.map(quote).join(",")).join("\r\n")],{type:"text/csv"}));
  const a=document.createElement("a");a.href=url;a.download=`stockflow-${tab==="home"?"orders":tab}-${data.today}.csv`;a.click();
  setTimeout(()=>URL.revokeObjectURL(url),3000);
}
function popup(title,content){
  modal.innerHTML=`<div class="between dialog-top"><h2>${title}</h2>${btn(icon("close")+'<span>Close</span>',"close","","plain")}</div>${content}`;
  if(!modal.open) modal.showModal();
  modal.scrollTop=0;
}
function form(kind,title,content,submit="Save",id=""){
  popup(title,`<form id="${kind}" data-id="${id}">${content}<p class="error" role="alert"></p><div class="inline end">${btn("Back","close")}<button class="primary">${submit}</button></div></form>`);
}
function barcodeLabel(code){
  if(!/^04\d{11}$/.test(code))return "";
  const digits=Array.from(code,Number);
  if(digits.reduce((sum,n,i)=>sum+n*(i%2?3:1),0)%10)return "";
  // Internal EAN-13 codes start with zero, so all six left digits use odd parity.
  const odd=["0001101","0011001","0010011","0111101","0100011","0110001","0101111","0111011","0110111","0001011"];
  const encode=part=>part.map(n=>odd[n]).join("");
  const right=encode(digits.slice(7)).replace(/[01]/g,b=>b==="1"?"0":"1");
  const bits="101"+encode(digits.slice(1,7))+"01010"+right+"101";
  const bars=Array.from(bits,(bit,i)=>bit==="1"?`<rect x="${i+12}" y="3" width="1" height="44"/>`:"").join("");
  const svg=`<svg xmlns="http://www.w3.org/2000/svg" width="357" height="180" viewBox="0 0 119 60"><rect width="119" height="60" fill="white"/><g fill="black" shape-rendering="crispEdges">${bars}</g><text x="59.5" y="56" font-family="monospace" font-size="8" text-anchor="middle">${code}</text></svg>`;
  return `<a class="code-label" download="${code}.svg" href="data:image/svg+xml,${encodeURIComponent(svg)}">${svg}Download barcode</a>`;
}
function editProduct(id){
  const p=product(id)||{};
  const auto=id?"":'placeholder="Auto on save" aria-describedby="code-hint"';
  const number=(s,k,v,min=0,step=1)=>field(s,k,v,"number",`required min="${min}" step="${step}"`);
  form("product",id?"Edit product":"Add product",
    field("Product name","name",p.name)+`<div class="pair">
    ${field("SKU","sku",p.sku,"text",'maxlength="36" '+(id?"required":auto))}
    ${field("Barcode","barcode",p.barcode,"text",'maxlength="60" autocomplete="off" '+auto)}</div>
    ${id?barcodeLabel(p.barcode):'<small id="code-hint">Leave both blank to generate codes on save, or enter your own SKU and scan the package barcode.</small>'}
    <div class="pair">
    ${field("Category","category",p.category||"","text",'required list="categories"')}<label>Supplier<select name="supplier"><option value="">No supplier</option>${options(contacts("supplier"),p.supplier)}</select></label>
    ${number("Purchase cost (₹)","cost",p.cost/100||0,0,.01)}${number("Selling price (₹)","price",p.price/100||"",.01,.01)}
    ${id?"":number("Opening stock","stock",0)}${number("Alert at or below","minimum",p.minimum??5)}</div>
    <datalist id="categories">${[...new Set(data.products.map(p=>p.category))].map(v=>`<option value="${esc(v)}">`).join("")}</datalist>
    <label>Product photo · up to 1 MB<input type="file" name="photo" accept="image/jpeg,image/png,image/webp"></label>
    ${p.photo?'<label class="check"><input type="checkbox" name="remove"> Remove current photo</label>':""}
    ${id&&p.stock===0?btn("Archive empty product","archive",id,"danger"):""}`,"Save product",id);
  const fields=$("product").elements;
  fields.barcode.onkeydown=e=>{if(e.key==="Enter")e.preventDefault()};
  if(id){
    fields.barcode.oninput=()=>modal.querySelector(".code-label")?.remove();
  }else{
    api("products/next-codes").then(codes=>{
      fields.sku.placeholder=codes.sku;
      fields.barcode.placeholder=codes.barcode;
    }).catch(()=>{}); // Saving still generates both codes if the preview is unavailable.
  }
}
function startOrder(id){
  cart={};ref=crypto.randomUUID();
  form("sale","New order",`<label>Customer<select name="customer"><option value="">Walk-in customer</option>${options(contacts("customer"))}</select></label>
    <label>Find by product, SKU or barcode<input id="find" placeholder="Search available stock…" autocomplete="off"></label>
    <div id="matches"></div><div id="cart"></div>
    <div class="pair">${field("Discount (₹)","discount",0,"number",'min="0" step=".01" required')}${field("GST (%)","tax",0,"number",'min="0" max="100" required')}</div>
    <div id="totals"></div>`,"Complete sale");
  $("find").oninput=matches;
  $("find").onkeydown=e=>{if(e.key==="Enter"){e.preventDefault();$("matches").querySelector("button")?.click()}};
  $("sale").oninput=totals;
  matches(); if(id) change(id,1);else basket();
}
function matches(){
  const q=$("find").value.toLowerCase().trim();
  const exact=q&&data.products.find(p=>[p.sku,p.barcode].some(code=>code?.toLowerCase()===q));
  const found=exact?[exact]:data.products.filter(p=>[p.name,p.sku,p.barcode].join(" ").toLowerCase().includes(q));
  $("matches").innerHTML=found.filter(p=>p.stock).slice(0,6)
    .map(p=>btn(esc(p.name)+" · "+esc(p.sku)+"<small>"+cash(p.price)+" · "+p.stock+" left</small>"+icon("plus"),"add",p.id,"choice")).join("")||"<p>No matching products in stock</p>";
}
function change(id,n){
  const amount=(cart[id]||0)+n;
  if(amount>product(id).stock){$("sale").querySelector(".error").textContent="No more units available.";return}
  if(amount<1)delete cart[id];else cart[id]=amount;
  $("sale").querySelector(".error").textContent="";
  basket();
}
function basket(){
  $("cart").innerHTML=Object.entries(cart).map(([id,q])=>`<div class="between line"><strong>${esc(product(id).name)}</strong><div class="inline">${btn("−","minus",id)}${q}${btn("+","add",id)}<b>${cash(q*product(id).price)}</b></div></div>`).join("")||"<p>Select an item to start the cart.</p>";
  totals();
}
function totalRows(subtotal,discount,tax,total){
  return [["Subtotal",subtotal],["Discount", -discount],["GST",tax],["Total",total]].map(([k,v])=>`<div class="between amount"><span>${k}</span><b>${cash(v)}</b></div>`).join("");
}
function totals(){
  const subtotal=Object.entries(cart).reduce((s,[id,q])=>s+product(id).price*q,0);
  const discount=money($("sale").elements.discount.value), net=subtotal-discount;
  const tax=Math.round(net*Number($("sale").elements.tax.value)/100);
  $("totals").innerHTML=totalRows(subtotal,discount,tax,net+tax);
}
async function invoice(id){
  const o=await api("orders/"+id);
  popup("Invoice "+orderNo(o.id),`<div class="receipt"><h3>${esc(data.shop)}</h3>
    <p>${o.created} IST · ${o.status}</p><p>Bill to <b>${esc(o.buyer)}</b></p>
    ${table(["Product","Qty","Rate","Amount"],o.items.map(i=>[esc(i.name)+"<small>"+esc(i.sku)+"</small>",i.qty,cash(i.price),cash(i.price*i.qty)]))}
    <small>GST rate ${o.tax_rate}%</small>${totalRows(o.subtotal,o.discount,o.tax,o.total)}
    <p>Sales receipt · Amounts in INR</p></div>
    <div class="inline end no-print">${owner&&o.status==="Completed"?btn("Cancel order","cancel",id,"danger"):""}${btn("Print / Save PDF","print","","primary")}</div>`);
}

async function finish(path,payload){
  const saved=await api(path,payload);
  modal.close();
  await refresh();
  notify(path==="products"?`Saved · ${saved.sku} · Barcode ${saved.barcode}`:"Changes saved");
  return saved;
}
document.addEventListener("click",async e=>{
  const b=e.target.closest("[data-do]");
  if(!b)return;
  const id=b.dataset.id;
  try{
    switch(b.dataset.do){
      case "menu":root.classList.toggle("open");break;
      case "theme":document.body.classList.toggle("dark");localStorage.setItem("dark",document.body.classList.contains("dark"));break;
      case "logout":await api("logout",{});location.replace("/login");break;
      case "go":root.classList.remove("open");go(id);break;
      case "alerts":go("products","Low stock");break;
      case "close":modal.close();break;
      case "prev":page--;results();break;
      case "next":page++;results();break;
      case "product":editProduct(id);break;
      case "contact":form("contact","Add "+id,field("Name","name")+field("Phone","phone","","tel","")+field("Email","email","","email",""),"Save",id);break;
      case "employee":form("employee","Add employee",field("Full name","name")+field("Email","email","","email")+field("Password","password","","password",'required minlength="10" placeholder="At least 10 characters"'));break;
      case "toggle":if(confirm("Change this employee’s access?"))await finish("team/"+id+"/toggle",{});break;
      case "archive":if(confirm("Archive this empty product? Its history will remain."))await finish("products/"+id+"/archive",{});break;
      case "adjust":form("adjust","Adjust stock",`<p>${esc(product(id).name)} · ${product(id).stock} in stock</p><label>Movement<select name="direction"><option value="1">Stock in</option><option value="-1">Stock out</option></select></label>`+field("Units","qty",1,"number",'min="1" required')+field("Reason","reason"),"Update stock",id);break;
      case "sale":startOrder(id);break;
      case "add":change(id,1);break;
      case "minus":change(id,-1);break;
      case "invoice":await invoice(id);break;
      case "print":window.print();break;
      case "cancel":if(confirm("Cancel this sale and restore all items to stock?"))await finish("orders/"+id+"/cancel",{});break;
      case "export":exportCsv();break;
    }
  }catch(err){if(modal.open)alert(err.message);else notify(err.message)}
});
document.addEventListener("submit",async e=>{
  e.preventDefault();
  const f=e.target, v=Object.fromEntries(new FormData(f)), id=f.dataset.id;
  const ok=f.querySelector(".primary"), error=f.querySelector(".error");
  if(ok.disabled)return;ok.disabled=true;error.textContent="";
  try{
    switch(f.id){
      case "forgot-password":{
        const status=await api(f.id,v);
        history.replaceState(null,"","/reset-password");
        accountPage("reset-password",v.email,status.email_reset?"If the account exists, check your inbox for a code. It expires in 15 minutes.":"");
        break;
      }
      case "login":case "signup":case "reset-password":
        if(f.id!=="login" && v.password!==v.confirm)throw Error("The passwords do not match.");
        delete v.confirm;
        if(f.id==="signup")v.sample=!!v.sample;
        await api(f.id,v);
        if(f.id==="reset-password"){
          history.replaceState(null,"","/login");accountPage("login",v.email,"Password updated. Sign in with your new password.");
        }else location.replace("/");
        break;
      case "employee":await finish("team",v);break;
      case "contact":await finish("contacts",{...v,kind:id});break;
      case "product":
        v.supplier=Number(v.supplier)||null;
        v.cost=money(v.cost); v.price=money(v.price);
        if(v.photo.size>1048576)throw Error("Use a photo under 1 MB.");
        if(v.photo.size){
          const bytes=new Uint8Array(await v.photo.arrayBuffer());
          let raw="";for(let i=0;i<bytes.length;i+=8192)raw+=String.fromCharCode(...bytes.slice(i,i+8192));
          v.image=btoa(raw);
        }else if(v.remove)v.image="";
        delete v.photo;delete v.remove;
        await finish("products"+(id?"?pid="+id:""),v);break;
      case "adjust":await finish("stock/"+id,{qty:v.qty*v.direction,reason:v.reason});break;
      case "sale":{
        const items=Object.entries(cart).map(([product,qty])=>({product:Number(product),qty}));
        if(!items.length)throw Error("Select at least one item.");
        const result=await finish("orders",{ref,customer:Number(v.customer)||null,items,discount:money(v.discount),tax_rate:+v.tax});
        await invoice(result.id);break;
      }
    }
  }catch(err){if(error.isConnected&&(!f.closest("dialog")||modal.open))error.textContent=err.message;else notify(err.message)}
  finally{ok.disabled=false}
});
async function start(){
  document.body.classList.toggle("dark",localStorage.getItem("dark")==="true");
  settings=await api("status");
  if(location.pathname!=="/")return accountPage(location.pathname.slice(1));
  if(settings.setup){history.replaceState(null,"","/signup");return accountPage("signup")}
  await refresh();
}
window.addEventListener("pageshow",event=>{if(event.persisted)location.reload()});
start().catch(err=>{if(!document.getElementById("login"))root.textContent=err.message});
