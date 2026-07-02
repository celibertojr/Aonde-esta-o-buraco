/* ===================================================================
   "Onde está o buraco" — frontend (conectado à API).
   Privacidade: a foto NUNCA é enviada. Lemos a coordenada do EXIF no
   próprio navegador e descartamos a imagem; ao servidor vai só lat/lon.
   =================================================================== */

const API = "";   // mesmo host (o FastAPI serve este frontend). Ex. dev separado: "http://127.0.0.1:8000"
const cores = { reportado:"#f4c430", confirmado:"#e63946", consertado:"#3a9d6e" };
const FOTO_MAX_DIAS = 30;   // idade máxima da foto (EXIF) para aceitar o relato (anti-fake)

// ---- sessão (o token pode ficar no localStorage fora do sandbox) ----
let token = localStorage.getItem("token") || null;
let email = localStorage.getItem("email") || null;
let gravSel = "pequeno";
let pendente = null;      // ponto aguardando envio
let modoCalor = false;
let modoCadastro = false;
let layerPinos, layerCalor;

// camada de renda (choropleth por município)
let modoRenda = false;
let rendaDados = null;        // {codigo_ibge: renda}
let rendaQuebras = null;      // 4 limites (quintis) -> 5 faixas de cor
let layerRenda = null;        // grupo com as malhas já desenhadas
let ufsRenda = new Set();     // UFs já baixadas/desenhadas
let _rendaTimer = null, _ultimoCentroGeo = null;

// relatos em memória + filtros + marcadores (deep link / compartilhar)
let todosBuracos = [];
let marcadores = {};
let deepLinkFeito = false;
let filtroStatus = "todos";     // todos|reportado|confirmado|consertado
let filtroPeriodo = 0;          // 0 = sempre; senão em dias (7, 30)

// ---- mapa ----
const map = L.map("map", { zoomControl:true }).setView([-23.665, -46.54], 13);
L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
  { maxZoom:19, attribution:"&copy; OpenStreetMap" }).addTo(map);
layerPinos = L.layerGroup().addTo(map);
layerCalor = L.layerGroup();

function pinIcon(status){
  return L.divIcon({ className:"", html:`<div class="map-pin" style="background:${cores[status]||"#888"}"></div>`,
    iconSize:[22,22], iconAnchor:[11,22], popupAnchor:[0,-20] });
}

// escapa texto vindo de terceiros antes de inserir em innerHTML (anti-XSS):
// municipio/uf/gravidade são digitados/derivados por usuários, nunca confiar.
function esc(s){
  return String(s ?? "").replace(/[&<>"']/g, c=>(
    { "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;" }[c]));
}

// datas da API são UTC; se vierem sem fuso ("...T12:00:00"), anexa "Z" para o
// navegador não interpretar como hora local (desviaria o filtro de período).
function tsUTC(s){
  if(!s) return NaN;
  return new Date(/([Zz]|[+-]\d{2}:?\d{2})$/.test(s) ? s : s + "Z").getTime();
}

// ---- chamadas à API ----
async function api(rota, opcoes = {}){
  opcoes.headers = opcoes.headers || {};
  if(token) opcoes.headers["Authorization"] = "Bearer " + token;
  const r = await fetch(API + rota, opcoes);
  if(r.status === 401 && token){
    // token inválido/expirado: encerra a sessão local e pede login de novo
    token = null; email = null;
    localStorage.removeItem("token"); localStorage.removeItem("email");
    mostrarSessao();
    document.getElementById("modalBg").classList.add("open");
    throw new Error("Sua sessão expirou — entre novamente.");
  }
  if(!r.ok){
    let msg = "Erro na requisição";
    try { msg = (await r.json()).detail || msg; } catch(_){}
    throw new Error(msg);
  }
  return r.status === 204 ? null : r.json();
}

async function carregarBuracos(){
  try{
    todosBuracos = await api("/api/buracos") || [];
    aplicarFiltros();
    if(!deepLinkFeito){ deepLinkFeito = true; abrirDeepLink(); }
  }catch(e){ toast("Não consegui carregar o mapa: " + e.message); }
}

// aplica os filtros (status/período) sobre a lista em memória e redesenha
function aplicarFiltros(){
  const agora = Date.now();
  const filtrados = todosBuracos.filter(b=>{
    if(filtroStatus !== "todos" && b.status !== filtroStatus) return false;
    if(filtroPeriodo > 0){
      const t = tsUTC(b.criado_em);
      if(isFinite(t) && (agora - t) > filtroPeriodo*86400000) return false;
    }
    return true;
  });
  desenhar(filtrados);
}

function desenhar(lista){
  layerPinos.clearLayers(); layerCalor.clearLayers(); marcadores = {};
  lista.forEach(b=>{
    const mk = L.marker([b.lat, b.lon], { icon:pinIcon(b.status) });
    mk.bindPopup(()=>popup(b));      // função => recalcula os dias ao abrir
    layerPinos.addLayer(mk);
    marcadores[b.id] = mk;
    if(b.status !== "consertado"){
      layerCalor.addLayer(L.circle([b.lat, b.lon], {
        radius: 40 + Math.min(b.confirmacoes||1, 15)*22, stroke:false, fillColor:"#e63946", fillOpacity:0.18
      }));
    }
  });
}

function _copiar(txt, msg, rotulo){
  if(navigator.clipboard && navigator.clipboard.writeText)
    navigator.clipboard.writeText(txt).then(()=>toast(msg)).catch(()=>prompt(rotulo, txt));
  else prompt(rotulo, txt);
}
function compartilhar(b){
  _copiar(location.origin + location.pathname + "?b=" + b.id, "Link copiado!", "Copie o link:");
}
function reclamar(b){
  const g = `https://www.google.com/maps?q=${b.lat},${b.lon}`;
  const txt =
    `Solicito o reparo de um buraco em via pública.\n`+
    `Local: ${b.municipio||"(não identificado)"}${b.uf?(" - "+b.uf):""}\n`+
    `Coordenadas: ${b.lat.toFixed(6)}, ${b.lon.toFixed(6)}\n`+
    `Mapa: ${g}\n`+
    `(Registrado na plataforma colaborativa "Onde está o buraco".)`;
  _copiar(txt, "Texto de reclamação copiado.", "Copie o texto da reclamação:");
}

// abre o buraco indicado por ?b=<id> (link compartilhado)
function abrirDeepLink(){
  const id = new URLSearchParams(location.search).get("b");
  if(id && marcadores[id]){
    const mk = marcadores[id];
    map.setView(mk.getLatLng(), 17);
    mk.openPopup();
  }
}

function popup(b){
  const w = document.createElement("div");
  w.innerHTML = `<span class="pop-st" style="color:${cores[b.status]||"#888"}">${esc(b.status)}</span>
    <br><b>${esc(b.municipio||"local não identificado")}</b>${b.uf?(" · "+esc(b.uf)):""}
    <br><small>${b.confirmacoes} confirmação(ões)${b.gravidade&&b.gravidade!=="nao_informado"?(" · "+esc(b.gravidade)):""}</small>
    <div class="pop-acts">
      <button class="pop-ok">Confirmar</button>
      <button class="pop-fix">Consertado</button>
      ${b.status==="reportado" ? '<button class="pop-no">Não existe</button>' : ""}
      <button class="pop-share">Compartilhar</button>
      <button class="pop-rec">Reclamar</button>
    </div>`;
  w.querySelector(".pop-ok").onclick = async (ev)=>{
    if(!exigeLogin()) return;
    const bt = ev.currentTarget; bt.disabled = true;   // evita duplo clique
    try{ await api(`/api/buracos/${b.id}/confirmar`, {method:"POST"}); await carregarBuracos(); toast("Confirmação registrada."); }
    catch(e){ toast(e.message); bt.disabled = false; }
  };
  w.querySelector(".pop-fix").onclick = async (ev)=>{
    if(!exigeLogin()) return;
    const bt = ev.currentTarget; bt.disabled = true;   // evita duplo clique
    try{ await api(`/api/buracos/${b.id}/consertado`, {method:"POST"}); map.closePopup(); await carregarBuracos(); toast("Marcado como consertado."); }
    catch(e){ toast(e.message); bt.disabled = false; }
  };
  const btNo = w.querySelector(".pop-no");   // só existe em buraco "reportado"
  if(btNo) btNo.onclick = async (ev)=>{
    if(!exigeLogin()) return;
    const bt = ev.currentTarget; bt.disabled = true;   // evita duplo clique
    try{ await api(`/api/buracos/${b.id}/contestar`, {method:"POST"}); await carregarBuracos(); toast("Contestação registrada — obrigado por manter o mapa limpo."); }
    catch(e){ toast(e.message); bt.disabled = false; }
  };
  w.querySelector(".pop-share").onclick = ()=>compartilhar(b);
  w.querySelector(".pop-rec").onclick = ()=>reclamar(b);
  return w;
}

// ---- navegação ----
function irPara(v){
  document.getElementById("view-mapa").classList.toggle("ativa", v==="mapa");
  document.getElementById("view-dados").classList.toggle("ativa", v==="dados");
  document.getElementById("navMapa").classList.toggle("ativo", v==="mapa");
  document.getElementById("navDados").classList.toggle("ativo", v==="dados");
  if(v==="dados") carregarDados();
  if(v==="mapa") setTimeout(()=>map.invalidateSize(), 60);
}

function alternarCalor(){
  modoCalor = !modoCalor;
  document.getElementById("btnCalor").classList.toggle("on", modoCalor);
  if(modoCalor){ map.removeLayer(layerPinos); map.addLayer(layerCalor); }
  else { map.removeLayer(layerCalor); map.addLayer(layerPinos); }
}

// ---- filtros do mapa (status / período) ----
function alternarFiltros(){
  const aberto = document.getElementById("filtros").classList.toggle("open");
  document.getElementById("btnFiltros").classList.toggle("on", aberto);
}
function setFiltroStatus(s){
  filtroStatus = s;
  document.querySelectorAll("#filStatus .chip").forEach(c=>c.classList.toggle("on", c.dataset.v===s));
  aplicarFiltros();
}
function setFiltroPeriodo(d){
  filtroPeriodo = d;
  document.querySelectorAll("#filPeriodo .chip").forEach(c=>c.classList.toggle("on", (+c.dataset.v)===d));
  aplicarFiltros();
}

// ---- camada de RENDA (choropleth por município, IBGE) ----
// Só dado municipal por API leve (princípio nº 3). A renda vem do backend
// (/api/renda, cacheado da SIDRA) e a malha de municípios da API do IBGE.
const RENDA_CORES = ["#eaf0f6","#bcd0e5","#7fa8cf","#3f7cb5","#1d4e89"]; // pobre -> rico

async function alternarRenda(){
  modoRenda = !modoRenda;
  const btn = document.getElementById("btnRenda");
  const leg = document.getElementById("legRenda");
  btn.classList.toggle("on", modoRenda);
  if(!modoRenda){
    if(layerRenda) map.removeLayer(layerRenda);
    leg.classList.remove("on");
    return;
  }
  try{
    await carregarRendaDados();
  }catch(e){
    toast(e.message); modoRenda = false; btn.classList.remove("on"); return;
  }
  if(!rendaDados || Object.keys(rendaDados).length === 0){
    toast("Camada de renda indisponível. Confira a tabela SIDRA em renda.py.");
    modoRenda = false; btn.classList.remove("on"); return;
  }
  if(!layerRenda) layerRenda = L.layerGroup();
  map.addLayer(layerRenda);
  montarLegendaRenda(); leg.classList.add("on");
  await desenharRendaDoCentro();
}

async function carregarRendaDados(){
  if(rendaDados) return;
  const r = await api("/api/renda");
  if(!r || !r.ok) throw new Error("Renda indisponível: confira a tabela SIDRA em renda.py.");
  rendaDados = r.dados || {};
  rendaQuebras = quintis(Object.values(rendaDados));
}

function quintis(vals){
  const v = vals.filter(x=>isFinite(x)).sort((a,b)=>a-b);
  if(!v.length) return [0,0,0,0];
  const q = p => v[Math.min(v.length-1, Math.floor(p*v.length))];
  return [q(0.2), q(0.4), q(0.6), q(0.8)];
}

function corRenda(val){
  if(val==null || !isFinite(val)) return "#6b7280";     // cinza = sem dado
  const b = rendaQuebras || [0,0,0,0];
  if(val <= b[0]) return RENDA_CORES[0];
  if(val <= b[1]) return RENDA_CORES[1];
  if(val <= b[2]) return RENDA_CORES[2];
  if(val <= b[3]) return RENDA_CORES[3];
  return RENDA_CORES[4];
}

function codMun(f){
  const p = f.properties || {};
  return String(p.codarea || p.CD_MUN || p.geocodigo || f.id || "").trim();
}

async function ufDoCentro(){
  const c = map.getCenter();
  const g = await reverseGeocode(c.lat, c.lng);
  return g ? g.uf : null;
}

async function desenharRendaDoCentro(){
  _ultimoCentroGeo = map.getCenter();
  const uf = await ufDoCentro();
  if(!uf){ toast("Não identifiquei o estado no centro do mapa."); return; }
  if(ufsRenda.has(uf)) return;
  toast("Carregando renda de " + uf + "…");
  let geo;
  try{
    const url = `https://servicodados.ibge.gov.br/api/v3/malhas/estados/${uf}`+
                `?formato=application/vnd.geo+json&intrarregiao=municipio&resolucao=2`;
    const r = await fetch(url);
    geo = await r.json();
  }catch(_){ toast("Não consegui baixar a malha de municípios ("+uf+")."); return; }

  const camada = L.geoJSON(geo, {
    style: f => ({ color:"#22262b", weight:0.6, fillColor:corRenda(rendaDados[codMun(f)]), fillOpacity:0.32 }),
    onEachFeature: (f, lyr) => {
      const val = rendaDados[codMun(f)];
      const p = f.properties || {};
      const nome = p.nome || p.NOME || p.NM_MUN || "Município";
      lyr.bindPopup(`<b>${esc(nome)}</b><br>` +
        (val!=null ? "R$ " + Math.round(val).toLocaleString("pt-BR") + " / pessoa (média)" : "sem dado de renda"));
    }
  });
  layerRenda.addLayer(camada);
  ufsRenda.add(uf);
  if(layerRenda.bringToBack) layerRenda.bringToBack();
}

function montarLegendaRenda(){
  const b = rendaQuebras || [0,0,0,0];
  const rs = n => "R$ " + Math.round(n).toLocaleString("pt-BR");
  const faixas = [
    "até " + rs(b[0]),
    rs(b[0]) + "–" + rs(b[1]),
    rs(b[1]) + "–" + rs(b[2]),
    rs(b[2]) + "–" + rs(b[3]),
    "acima de " + rs(b[3]),
  ];
  let html = "<b>Renda média per capita</b>";
  for(let i=4;i>=0;i--) html += `<div><i style="background:${RENDA_CORES[i]}"></i>${faixas[i]}</div>`;
  html += `<div><i style="background:#6b7280"></i>sem dado</div>`;
  html += "<small>IBGE/SIDRA · pobre → rico</small>";
  document.getElementById("legRenda").innerHTML = html;
}

// ao mover/zoom, se a renda estiver ligada, carrega a UF que entrou no centro
map.on("moveend", ()=>{
  if(!modoRenda || !layerRenda) return;
  clearTimeout(_rendaTimer);
  _rendaTimer = setTimeout(()=>{
    const c = map.getCenter();
    if(_ultimoCentroGeo &&
       Math.abs(c.lat-_ultimoCentroGeo.lat) < 0.15 &&
       Math.abs(c.lng-_ultimoCentroGeo.lng) < 0.15) return;   // evita chamar demais o Nominatim
    desenharRendaDoCentro();
  }, 1200);
});

// ---- reportar ----
function abrirReportar(){
  if(!exigeLogin()) return;
  pendente = null;
  ocultarErroFoto();
  document.getElementById("detectado").classList.remove("show");
  document.getElementById("btnEnviar").classList.remove("show");
  document.getElementById("sheetBg").classList.add("open");
  document.getElementById("sheet").classList.add("open");
}
function fecharReportar(){
  document.getElementById("sheetBg").classList.remove("open");
  document.getElementById("sheet").classList.remove("open");
}

// Único caminho de localização: a FOTO. Tirar na hora ou enviar um arquivo.
// Lemos a coordenada do EXIF (JPEG/HEIC) no navegador e DESCARTAMOS a imagem.
document.getElementById("fotoCam").addEventListener("change", e=>{
  const f = e.target.files[0]; e.target.value = ""; processarFoto(f);
});
document.getElementById("fotoArq").addEventListener("change", e=>{
  const f = e.target.files[0]; e.target.value = ""; processarFoto(f);
});

async function processarFoto(arquivo){
  if(!arquivo) return;
  ocultarErroFoto();
  toast("Lendo a localização da foto…");
  let g = null;
  try{ g = await lerGpsFoto(arquivo); }catch(_){ g = null; }
  if(g && isFinite(g.lat) && isFinite(g.lon)){
    // anti-fake: foto muito antiga não vale como relato atual
    const tirada = await lerDataFoto(arquivo);
    if(tirada && (Date.now() - tirada.getTime()) > FOTO_MAX_DIAS*86400000){
      mostrarErroFoto(
        `Esta foto foi tirada há mais de <b>${FOTO_MAX_DIAS} dias</b>, então não serve ` +
        `como relato atual — o buraco pode já ter sido consertado.<br>` +
        `Vá até o local e tire uma <b>foto nova</b> do buraco: é rapidinho e mantém o ` +
        `mapa mostrando só problemas reais.`
      );
      toast("Foto muito antiga para reportar.");
      return;
    }
    definirPonto(g.lat, g.lon, "coordenada da foto");
  }else{
    mostrarErroFoto(
      "Esta foto não tem <b>coordenadas de GPS</b>, então não dá para localizar o buraco.<br>" +
      "Motivos comuns: a <b>localização estava desligada</b> ao tirar a foto; a imagem foi " +
      "<b>reenviada por WhatsApp/Instagram</b> (que apagam o GPS); ou o aparelho não salva a " +
      "localização nas fotos.<br>Ligue a localização da câmera e tire uma foto nova no local do buraco."
    );
    toast("Foto sem coordenadas de GPS.");
  }
}

function mostrarErroFoto(html){
  const el = document.getElementById("erroFoto");
  el.innerHTML = html; el.classList.add("show");
  document.getElementById("detectado").classList.remove("show");
  document.getElementById("btnEnviar").classList.remove("show");
}
function ocultarErroFoto(){
  document.getElementById("erroFoto").classList.remove("show");
}

// define o ponto pendente e busca o município por reverse geocoding (OSM)
async function definirPonto(lat, lon, fonte){
  ocultarErroFoto();
  pendente = { lat, lon, municipio:null, uf:null };
  document.getElementById("detMun").textContent = "Identificando município…";
  document.getElementById("detCoord").textContent = `${lat.toFixed(5)}, ${lon.toFixed(5)} · ${fonte}`;
  document.getElementById("detectado").classList.add("show");
  document.getElementById("btnEnviar").classList.add("show");
  map.setView([lat, lon], 16);

  const mun = await reverseGeocode(lat, lon);
  if(mun){
    pendente.municipio = mun.municipio; pendente.uf = mun.uf;
    document.getElementById("detMun").textContent = `${mun.municipio} · ${mun.uf}`;
  } else {
    document.getElementById("detMun").textContent = "Município não identificado";
  }
}

async function enviarRelato(){
  if(!pendente) return;
  const bt = document.getElementById("btnEnviar");
  bt.disabled = true;   // evita duplo clique (duplicaria o relato)
  try{
    await api("/api/buracos", {
      method:"POST",
      headers:{ "Content-Type":"application/json" },
      body: JSON.stringify({ lat:pendente.lat, lon:pendente.lon,
        municipio:pendente.municipio, uf:pendente.uf, gravidade:gravSel })
    });
    fecharReportar();
    await carregarBuracos();
    irPara("mapa");
    toast("Buraco reportado! Obrigado.");
  }catch(e){ toast(e.message); }
  finally{ bt.disabled = false; }
}

document.querySelectorAll("#grav button").forEach(bt=>bt.addEventListener("click", ()=>{
  document.querySelectorAll("#grav button").forEach(x=>x.classList.remove("sel"));
  bt.classList.add("sel"); gravSel = bt.dataset.g;
}));

// reverse geocoding gratuito (OpenStreetMap/Nominatim). Limite ~1 req/s;
// como só chamamos ao reportar, fica dentro da política de uso.
async function reverseGeocode(lat, lon){
  try{
    const url = `https://nominatim.openstreetmap.org/reverse?format=jsonv2&lat=${lat}&lon=${lon}&accept-language=pt-BR`;
    const r = await fetch(url, { headers:{ "Accept":"application/json" } });
    const j = await r.json();
    const a = j.address || {};
    const municipio = a.city || a.town || a.village || a.municipality || a.county || null;
    const ufSigla = mapaUF[a.state] || null;
    if(municipio) return { municipio, uf: ufSigla || "" };
  }catch(_){}
  return null;
}
const mapaUF = {
  "Acre":"AC","Alagoas":"AL","Amapá":"AP","Amazonas":"AM","Bahia":"BA","Ceará":"CE",
  "Distrito Federal":"DF","Espírito Santo":"ES","Goiás":"GO","Maranhão":"MA","Mato Grosso":"MT",
  "Mato Grosso do Sul":"MS","Minas Gerais":"MG","Pará":"PA","Paraíba":"PB","Paraná":"PR",
  "Pernambuco":"PE","Piauí":"PI","Rio de Janeiro":"RJ","Rio Grande do Norte":"RN",
  "Rio Grande do Sul":"RS","Rondônia":"RO","Roraima":"RR","Santa Catarina":"SC",
  "São Paulo":"SP","Sergipe":"SE","Tocantins":"TO"
};

// ---- autenticação ----
function cliqueConta(){
  if(token){            // logado -> sair
    token = null; email = null;
    localStorage.removeItem("token"); localStorage.removeItem("email");
    mostrarSessao(); toast("Você saiu.");
    return;
  }
  document.getElementById("modalBg").classList.add("open");
}
function fecharLogin(){ document.getElementById("modalBg").classList.remove("open"); }
function trocarAuth(){
  modoCadastro = !modoCadastro;
  document.getElementById("authTit").textContent = modoCadastro ? "Criar conta" : "Entrar";
  document.getElementById("authBtn").textContent = modoCadastro ? "Cadastrar" : "Entrar";
  document.getElementById("authAlt").innerHTML = modoCadastro
    ? 'Já tem conta? <a onclick="trocarAuth()">Entrar</a>'
    : 'Não tem conta? <a onclick="trocarAuth()">Cadastre-se</a>';
}
async function autenticar(){
  const em = document.getElementById("authEmail").value.trim();
  const senha = document.getElementById("authSenha").value;
  if(!em || !senha){ toast("Preencha e-mail e senha."); return; }
  try{
    let resp;
    if(modoCadastro){
      resp = await api("/api/cadastro", {
        method:"POST", headers:{ "Content-Type":"application/json" },
        body: JSON.stringify({ email:em, senha })
      });
    } else {
      // /api/login usa formulário OAuth2 (campos username e password)
      const form = new URLSearchParams({ username:em, password:senha });
      resp = await api("/api/login", {
        method:"POST", headers:{ "Content-Type":"application/x-www-form-urlencoded" },
        body: form.toString()
      });
    }
    token = resp.token; email = resp.email;
    localStorage.setItem("token", token); localStorage.setItem("email", email);
    fecharLogin(); mostrarSessao();
    toast(modoCadastro ? "Conta criada!" : "Bem-vindo de volta!");
  }catch(e){ toast(e.message); }
}
function mostrarSessao(){
  const elEmail = document.getElementById("email");
  if(token && email){
    elEmail.textContent = email; elEmail.style.display = "inline";
    document.getElementById("btnConta").textContent = "Sair";
  } else {
    elEmail.style.display = "none";
    document.getElementById("btnConta").textContent = "Entrar";
  }
}
function exigeLogin(){
  if(token) return true;
  document.getElementById("modalBg").classList.add("open");
  toast("Entre para reportar ou confirmar.");
  return false;
}

// ---- painel de Dados (estatísticas + IBGE) ----
async function carregarDados(){
  try{
    const d = await api("/api/estatisticas");
    document.getElementById("cards").innerHTML = `
      <div class="card k4"><div class="num">${d.total}</div><div class="lab">buracos no mapa</div></div>
      <div class="card k1"><div class="num">${d.confirmados}</div><div class="lab">confirmados</div></div>
      <div class="card k3"><div class="num">${d.consertados}</div><div class="lab">consertados</div></div>
      <div class="card k2"><div class="num">${d.taxa_conserto}%</div><div class="lab">taxa de conserto</div></div>`;

    const linhas = d.por_municipio || [];
    if(linhas.length === 0){
      document.getElementById("rank").innerHTML =
        `<div class="vazio">Ainda não há buracos reportados.<br>Abra o mapa e seja o primeiro a marcar um.</div>`;
    } else {
      const maxN = Math.max(...linhas.map(l=>l.buracos), 1);
      const brl = n => "R$ " + Number(n).toLocaleString("pt-BR");
      document.getElementById("rank").innerHTML =
        `<div class="rank">` + linhas.map(l=>{
          const p = [l.populacao ? l.por_100k+" por 100 mil hab" : "pop. n/d"];
          if(l.renda != null) p.push("renda " + brl(l.renda));
          return `<div class="rank-l">
            <div class="rank-mun">${esc(l.municipio)}<span class="rank-uf">${esc(l.uf||"")}</span></div>
            <div class="rank-n">${l.buracos}</div>
            <div class="rank-sub">${p.join(" · ")}</div>
            <div class="barra"><div style="width:${l.buracos/maxN*100}%"></div></div>
          </div>`;
        }).join("") + `</div>`;
    }
    document.getElementById("fonte").innerHTML =
      `Fontes: população — ${d.fonte_populacao}; renda — ${d.fonte_renda||"IBGE/SIDRA"}.<br>`+
      `A renda é um dado <i>comparativo</i>: ajuda a investigar se áreas mais pobres esperam mais pelo conserto.`;
  }catch(e){ toast("Não consegui carregar os dados: " + e.message); }
}

function toast(msg){
  const t = document.getElementById("toast");
  t.textContent = msg; t.classList.add("show");
  clearTimeout(t._t); t._t = setTimeout(()=>t.classList.remove("show"), 2600);
}

// ---- leitura de GPS da foto ----
// Primeiro tenta o 'exifr' (cobre JPEG e HEIC do iPhone). Se a biblioteca não
// tiver carregado (ex.: offline), cai no leitor caseiro de JPEG abaixo.
async function lerGpsFoto(arquivo){
  if(window.exifr && typeof window.exifr.gps === "function"){
    try{
      const r = await window.exifr.gps(arquivo);
      if(r && r.latitude != null && r.longitude != null){
        return { lat: r.latitude, lon: r.longitude };
      }
    }catch(_){ /* cai no leitor caseiro abaixo */ }
  }
  // fallback JPEG: roda também quando o exifr falha ou não acha o GPS
  return await lerGpsExif(arquivo);
}

// lê a data em que a foto foi tirada (EXIF); null se não disponível.
// Sem data => não bloqueia (nem toda câmera grava; o GPS já é obrigatório).
async function lerDataFoto(arquivo){
  try{
    if(window.exifr && typeof window.exifr.parse === "function"){
      const meta = await window.exifr.parse(arquivo, ["DateTimeOriginal", "CreateDate"]);
      const d = meta && (meta.DateTimeOriginal || meta.CreateDate);
      if(d instanceof Date && !isNaN(d)) return d;
    }
  }catch(_){}
  return null;
}

// ---- leitor de EXIF-GPS em JS puro (apenas JPEG), usado como fallback ----
async function lerGpsExif(arquivo){
  const v = new DataView(await arquivo.arrayBuffer());
  if(v.getUint16(0) !== 0xFFD8) return null;            // não é JPEG
  let off = 2;
  while(off < v.byteLength){
    const m = v.getUint16(off);
    if(m === 0xFFE1){                                    // APP1 = onde mora o EXIF
      const s = off + 4;
      if(v.getUint32(s) !== 0x45786966) return null;     // confere "Exif"
      return tiffGps(v, s + 6);
    }
    if((m & 0xFF00) !== 0xFF00) break;
    off += 2 + v.getUint16(off + 2);
  }
  return null;
}
function tiffGps(v, t){
  const le = v.getUint16(t) === 0x4949, u16 = o=>v.getUint16(o,le), u32 = o=>v.getUint32(o,le);
  const ifd0 = t + u32(t+4), n = u16(ifd0); let g = null;
  for(let i=0;i<n;i++){ const e = ifd0+2+i*12; if(u16(e)===0x8825){ g = t+u32(e+8); break; } }
  if(!g) return null;
  const gn = u16(g), tg = {};
  for(let i=0;i<gn;i++){ const e = g+2+i*12; tg[u16(e)] = e; }
  const rat = e=>{ const d = t+u32(e+8), o=[]; for(let i=0;i<3;i++){ const num=u32(d+i*8), den=u32(d+i*8+4); o.push(den?num/den:0);} return o; };
  const ref = e=>String.fromCharCode(v.getUint8(e+8));
  if(!tg[2] || !tg[4]) return null;
  const [a,b,c] = rat(tg[2]), [d,e,f] = rat(tg[4]);
  let lat = a+b/60+c/3600, lon = d+e/60+f/3600;
  if(ref(tg[1]) === "S") lat = -lat;
  if(ref(tg[3]) === "W") lon = -lon;
  return { lat, lon };
}

// ---- start ----
mostrarSessao();
carregarBuracos();
