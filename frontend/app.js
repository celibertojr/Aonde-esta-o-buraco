/* ===================================================================
   "Onde está o buraco" — frontend (conectado à API).
   Privacidade: a foto NUNCA é enviada. Lemos a coordenada do EXIF no
   próprio navegador e descartamos a imagem; ao servidor vai só lat/lon.
   =================================================================== */

const API = "";   // mesmo host (o FastAPI serve este frontend). Ex. dev separado: "http://127.0.0.1:8000"
const cores = { reportado:"#f4c430", confirmado:"#e63946", consertado:"#3a9d6e" };

// ---- sessão (o token pode ficar no localStorage fora do sandbox) ----
let token = localStorage.getItem("token") || null;
let email = localStorage.getItem("email") || null;
let gravSel = "pequeno";
let pendente = null;      // ponto aguardando envio
let modoToque = false;
let modoCalor = false;
let modoCadastro = false;
let layerPinos, layerCalor;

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

// ---- chamadas à API ----
async function api(rota, opcoes = {}){
  opcoes.headers = opcoes.headers || {};
  if(token) opcoes.headers["Authorization"] = "Bearer " + token;
  const r = await fetch(API + rota, opcoes);
  if(!r.ok){
    let msg = "Erro na requisição";
    try { msg = (await r.json()).detail || msg; } catch(_){}
    throw new Error(msg);
  }
  return r.status === 204 ? null : r.json();
}

async function carregarBuracos(){
  try{
    const lista = await api("/api/buracos");
    desenhar(lista);
  }catch(e){ toast("Não consegui carregar o mapa: " + e.message); }
}

function desenhar(lista){
  layerPinos.clearLayers(); layerCalor.clearLayers();
  lista.forEach(b=>{
    const mk = L.marker([b.lat, b.lon], { icon:pinIcon(b.status) });
    mk.bindPopup(popup(b));
    layerPinos.addLayer(mk);
    if(b.status !== "consertado"){
      layerCalor.addLayer(L.circle([b.lat, b.lon], {
        radius: 40 + (b.confirmacoes||1)*22, stroke:false, fillColor:"#e63946", fillOpacity:0.18
      }));
    }
  });
}

function popup(b){
  const w = document.createElement("div");
  w.innerHTML = `<span class="pop-st" style="color:${cores[b.status]}">${b.status}</span>
    <br><b>${b.municipio||"local não identificado"}</b>${b.uf?(" · "+b.uf):""}
    <br><small>${b.confirmacoes} confirmação(ões)${b.gravidade&&b.gravidade!=="nao_informado"?(" · "+b.gravidade):""}</small>
    <div class="pop-acts">
      <button class="pop-ok">Confirmar</button>
      <button class="pop-fix">Consertado</button>
    </div>`;
  w.querySelector(".pop-ok").onclick = async ()=>{
    if(!exigeLogin()) return;
    try{ await api(`/api/buracos/${b.id}/confirmar`, {method:"POST"}); await carregarBuracos(); toast("Confirmação registrada."); }
    catch(e){ toast(e.message); }
  };
  w.querySelector(".pop-fix").onclick = async ()=>{
    if(!exigeLogin()) return;
    try{ await api(`/api/buracos/${b.id}/consertado`, {method:"POST"}); map.closePopup(); await carregarBuracos(); toast("Marcado como consertado."); }
    catch(e){ toast(e.message); }
  };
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

// ---- reportar ----
function abrirReportar(){
  if(!exigeLogin()) return;
  pendente = null;
  document.getElementById("detectado").classList.remove("show");
  document.getElementById("btnEnviar").classList.remove("show");
  document.getElementById("sheetBg").classList.add("open");
  document.getElementById("sheet").classList.add("open");
}
function fecharReportar(){
  document.getElementById("sheetBg").classList.remove("open");
  document.getElementById("sheet").classList.remove("open");
  modoToque = false;
}
function usarGps(){
  if(!navigator.geolocation){ toast("Seu navegador não tem GPS."); return; }
  toast("Obtendo localização…");
  navigator.geolocation.getCurrentPosition(
    p => definirPonto(p.coords.latitude, p.coords.longitude, "GPS do aparelho"),
    () => toast("GPS indisponível — use 'tocar no mapa'."),
    { enableHighAccuracy:true, timeout:8000 }
  );
}
function modoToqueMapa(){ modoToque = true; fecharReportar(); toast("Toque no mapa para marcar o buraco."); }
map.on("click", e=>{
  if(modoToque){
    modoToque = false;
    document.getElementById("sheetBg").classList.add("open");
    document.getElementById("sheet").classList.add("open");
    definirPonto(e.latlng.lat, e.latlng.lng, "marcado no mapa");
  }
});

// foto -> lê o GPS do EXIF no navegador e DESCARTA a imagem
document.getElementById("foto").addEventListener("change", async e=>{
  const f = e.target.files[0]; if(!f) return;
  toast("Lendo a localização da foto…");
  try{
    const g = await lerGpsExif(f);
    if(g) definirPonto(g.lat, g.lon, "EXIF da foto");
    else  toast("Foto sem GPS — use 'minha localização' ou 'tocar no mapa'.");
  }catch(_){ toast("Não consegui ler o GPS dessa foto."); }
  e.target.value = "";   // a imagem nunca é guardada nem enviada
});

// define o ponto pendente e busca o município por reverse geocoding (OSM)
async function definirPonto(lat, lon, fonte){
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
      document.getElementById("rank").innerHTML =
        `<div class="rank">` + linhas.map(l=>`
          <div class="rank-l">
            <div class="rank-mun">${l.municipio}<span class="rank-uf">${l.uf||""}</span></div>
            <div class="rank-n">${l.buracos}</div>
            <div class="rank-sub">${l.populacao ? l.populacao.toLocaleString("pt-BR")+" hab · "+l.por_100k+" por 100 mil hab" : "população não disponível"}</div>
            <div class="barra"><div style="width:${l.buracos/maxN*100}%"></div></div>
          </div>`).join("") + `</div>`;
    }
    document.getElementById("fonte").innerHTML =
      `Fonte da população: ${d.fonte_populacao}.<br>`+
      `A normalização por 100 mil habitantes evita confundir <i>mais relatos</i> com <i>mais buracos</i>.`;
  }catch(e){ toast("Não consegui carregar os dados: " + e.message); }
}

function toast(msg){
  const t = document.getElementById("toast");
  t.textContent = msg; t.classList.add("show");
  clearTimeout(t._t); t._t = setTimeout(()=>t.classList.remove("show"), 2600);
}

// ---- leitor de EXIF-GPS em JS puro (JPEG). Para HEIC do iPhone, troque pela
//      biblioteca 'exifr' (https://github.com/MikeKovarik/exifr) ----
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
