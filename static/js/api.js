// Helpers de API compartidos por las pantallas internas.
//
// Sprint 7: la sesion la lleva una cookie del servidor. sessionStorage solo
// guarda el nombre y el rol para pintar la barra; el servidor no lo usa.

// Escapa texto antes de meterlo en innerHTML (evita XSS con nombres de
// proyecto, promotores, motivos, etc.).
// La palabra en singular si la cantidad es 1 y en plural en cualquier otro caso: palabra(n, 'día', 'días').
function palabra(n, uno, varios) {
  return Number(n) === 1 ? uno : varios;
}

function esc(valor) {
  return String(valor ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

// Cabeceras para cualquier fetch propio: el servidor rechaza los POST sin
// X-Requested-With (proteccion contra CSRF).
function cabecerasApi(extra) {
  return Object.assign({ 'X-Requested-With': 'fetch' }, extra || {});
}

function getUsuario() {
  try { return JSON.parse(sessionStorage.getItem('usuario') || 'null'); }
  catch { return null; }
}

function requireAuth() {
  const u = getUsuario();
  if (!u || !u.email) { window.location.href = paginaDeAcceso(); return null; }
  // Sprint 9: con una contraseña temporal, solo "Mi cuenta" está disponible.
  if (u.debe_cambiar_clave && !window.location.pathname.endsWith('cuenta.html')) {
    window.location.href = 'cuenta.html?obligatorio=1';
    return null;
  }
  // La consultora exige dos pasos y esta persona aun no los activo: solo puede ir a activarlos.
  if (u.debe_activar_2fa && !window.location.pathname.endsWith('cuenta.html')) {
    window.location.href = 'cuenta.html?obligatorio2fa=1';
    return null;
  }
  if (u.rol === 'admin' && !PAGINAS_DEL_ADMIN.some(p => window.location.pathname.endsWith(p))) {
    window.location.href = '/admin/panel';
    return null;
  }
  return u;
}

function esPromotor() {
  const u = getUsuario();
  return u && u.rol === 'promotor';
}

function esConsultor() {
  const u = getUsuario();
  return u && u.rol === 'consultor';
}

// HU-13: el director de proyectos ve todo y es quien aprueba internamente.
function esJefe() {
  const u = getUsuario();
  return u && u.rol === 'jefe';
}

const ROL_TEXTO = { promotor: 'Cliente', consultor: 'Consultor ambiental', jefe: 'Director de proyectos', admin: 'Administración de la plataforma' };

// Administrador de la plataforma: crea empresas, ve el estado y los respaldos. No ve expedientes.
function esAdmin() {
  const u = getUsuario();
  return u && u.rol === 'admin';
}

// Paginas que el administrador puede abrir; cualquier otra lo lleva a la plataforma.
const PAGINAS_DEL_ADMIN = ['/admin/panel', 'cuenta.html', 'ayuda.html', 'estado.html'];

// A donde se manda a quien no tiene sesion: la administracion tiene su propia entrada (/admin).
function paginaDeAcceso(rol) {
  return (rol === 'admin' || window.location.pathname.startsWith('/admin')) ? '/admin' : 'login.html';
}

// HU-07/HU-13: etiqueta corta del plazo para las listas.
const PLAZO_ETIQUETA = {
  en_plazo:   ['status status-ok',   'En plazo'],
  por_vencer: ['status status-warn', 'Por vencer'],
  vencido:    ['status status-bad',  'Vencido'],
  resuelto:   ['status status-neutral', 'Resuelto'],
};

function etiquetaPlazo(plazo) {
  if (!plazo) return '—';
  const [clase, texto] = PLAZO_ETIQUETA[plazo.estado_semaforo] || ['status status-info', '—'];
  const n = plazo.dias_restantes_legales;
  let dias = '';
  if (plazo.estado_semaforo !== 'resuelto' && n != null) {
    dias = n < 0 ? ` · hace ${esc(-n)} d` : n === 0 ? ' · vence hoy' : ` · ${esc(n)} d`;
  }
  return `<span class="${clase}">${texto}${dias}</span>`;
}

// HU-15: etiqueta del Indice de Preparacion (0 a 100) con su banda.
const IPE_CLASE = { listo: 'status status-ok', en_preparacion: 'status status-warn', en_riesgo: 'status status-bad' };

function etiquetaIpe(ipe) {
  if (!ipe) return '—';
  return `<span class="${IPE_CLASE[ipe.banda] || 'status status-info'}">${esc(ipe.valor)} · ${esc(ipe.banda_texto)}</span>`;
}

// Nuevo UI/UX: color de cada banda del IPE (listo, en preparacion, en riesgo).
const IPE_COLOR = { listo: '#1f9d67', en_preparacion: '#e09a1a', en_riesgo: '#e04b3f' };

// Anillo pequeño con el valor del IPE, para tablas y listas.
function anilloIpe(valor, banda, tam = 34) {
  const v = Math.max(0, Math.min(100, Number(valor) || 0));
  const color = IPE_COLOR[banda] || '#8a929b';
  const largo = (87.96 * v / 100).toFixed(1);
  return `<svg width="${tam}" height="${tam}" viewBox="0 0 34 34" role="img" aria-label="IPE ${v} de 100">`
    + '<circle cx="17" cy="17" r="14" fill="none" stroke="#f1f3f2" stroke-width="4.5"/>'
    + `<circle cx="17" cy="17" r="14" fill="none" stroke="${color}" stroke-width="4.5" stroke-linecap="round" stroke-dasharray="${largo} 88" transform="rotate(-90 17 17)"/>`
    + '</svg>';
}

// Celda de IPE: anillo + numero + banda.
function celdaIpe(ipe) {
  if (!ipe) return '—';
  return `<span class="ipe-celda">${anilloIpe(ipe.valor, ipe.banda)}`
    + `<span class="val"><b>${esc(ipe.valor)}</b><span class="banda-${esc(ipe.banda)}">${esc(ipe.banda_texto)}</span></span></span>`;
}

// Medidor de media luna (0 a 100) con el tramo de cada banda tintado al fondo.
function medidorIpe(valor, banda, textoBanda) {
  const v = Math.max(0, Math.min(100, Number(valor) || 0));
  const color = IPE_COLOR[banda] || '#8a929b';
  const ang = Math.PI * (1 - v / 100);
  const x = (120 + 100 * Math.cos(ang)).toFixed(1);
  const y = (112 - 100 * Math.sin(ang)).toFixed(1);
  const arco = 'M20 112 A100 100 0 0 1 220 112';
  const clase = IPE_CLASE[banda] || 'status status-info';
  return `<div class="medidor"><svg viewBox="0 0 240 132" role="img" aria-label="Índice ${v} de 100">`
    + `<path d="${arco}" fill="none" stroke="#fbe3e0" stroke-width="14" stroke-dasharray="155 400"/>`
    + `<path d="${arco}" fill="none" stroke="#fbebd0" stroke-width="14" stroke-dasharray="0 159 92 400"/>`
    + `<path d="${arco}" fill="none" stroke="#dcf0e5" stroke-width="14" stroke-dasharray="0 253 62 400"/>`
    + (v > 0 ? `<path d="${arco}" fill="none" stroke="${color}" stroke-width="14" stroke-linecap="round" stroke-dasharray="${(314.16 * v / 100).toFixed(1)} 400"/>` : '')
    + `<circle cx="${x}" cy="${y}" r="9" fill="#fff" stroke="${color}" stroke-width="4"/></svg>`
    + `<div class="cifra"><b>${v}<small>/100</small></b>`
    + (textoBanda ? `<span class="${clase}">${esc(textoBanda)}</span>` : '') + '</div></div>';
}

async function apiFetch(url, opciones = {}) {
  const esFormulario = opciones.body instanceof FormData;
  const headers = cabecerasApi(Object.assign(
    esFormulario ? {} : { 'Content-Type': 'application/json' },
    opciones.headers || {}
  ));
  const r = await fetch(url, Object.assign({}, opciones, { headers, credentials: 'same-origin' }));
  if (r.status === 401) {
    const previo = getUsuario();
    sessionStorage.removeItem('usuario');
    window.location.href = paginaDeAcceso(previo && previo.rol);
    throw new Error('No autenticado');
  }
  const cuerpo = await r.json();
  if (r.status === 403 && cuerpo.activar_2fa_obligatorio) {
    const u2 = getUsuario();
    if (u2) { u2.debe_activar_2fa = true; sessionStorage.setItem('usuario', JSON.stringify(u2)); }
    // Ya en "Mi perfil" no se recarga (seria un bucle): la peticion bloqueada simplemente falla.
    if (!window.location.pathname.endsWith('cuenta.html')) window.location.href = 'cuenta.html?obligatorio2fa=1';
    throw new Error('Dos pasos obligatorios');
  }
  if (r.status === 403 && cuerpo.cambio_clave_obligatorio) {
    const u = getUsuario();
    if (u) { u.debe_cambiar_clave = true; sessionStorage.setItem('usuario', JSON.stringify(u)); }
    if (!window.location.pathname.endsWith('cuenta.html')) window.location.href = 'cuenta.html?obligatorio=1';
    throw new Error('Cambio de contraseña obligatorio');
  }
  if (r.status === 402 && cuerpo.solo_lectura) {
    // La consultora quedo en solo lectura: el aviso de arriba debe decirlo ya.
    pintarAvisoPlan();
  }
  return cuerpo;
}

async function cerrarSesion(ev) {
  if (ev) ev.preventDefault();
  const previo = getUsuario();
  try {
    await fetch('/logout', { method: 'POST', headers: cabecerasApi(), credentials: 'same-origin' });
  } catch (e) { /* aunque falle la red, se limpia la sesion local */ }
  sessionStorage.removeItem('usuario');
  sessionStorage.removeItem('tour_ok');
  window.location.href = paginaDeAcceso(previo && previo.rol);
}

function claseEstado(estado) {
  if (estado === 'aprobado') return 'status status-ok';
  if (estado === 'evaluacion') return 'status status-info';
  if (estado === 'aprobado_interno') return 'status status-violet';
  if (estado === 'pendiente') return 'status status-warn';
  if (estado === 'rechazado') return 'status status-bad';
  return 'status status-info';
}

// HU-07: el cliente y el publico ven solo tres estados (Aprobado, En
// evaluacion, Pendiente de subsanacion). La consultora ve ademas el paso
// interno "Aprobado internamente".
const ESTADO_PUBLICO = {
  pendiente: 'Pendiente de subsanación',
  aprobado_interno: 'Pendiente de subsanación',
  evaluacion: 'En evaluación',
  aprobado: 'Aprobado',
  rechazado: 'Rechazado',
};

function textoEstado(estado) {
  const u = getUsuario();
  const interno = u && (u.rol === 'consultor' || u.rol === 'jefe');
  if (interno && estado === 'aprobado_interno') return 'Aprobado internamente';
  return ESTADO_PUBLICO[estado] || esc(estado);
}

function fichaTier(cat) {
  const t = { 'I': 'Bajo impacto', 'II': 'Impacto moderado', 'III': 'Alto impacto' };
  return `<span class="tier"><b>${esc(cat)}</b> ${t[cat] || ''}</span>`;
}

// Iniciales para el avatar: "Mariela Quintero" -> "MQ".
function iniciales(nombre) {
  const partes = String(nombre || '').trim().split(/\s+/).filter(Boolean);
  if (!partes.length) return '?';
  const primera = partes[0][0] || '';
  const ultima = partes.length > 1 ? partes[partes.length - 1][0] : (partes[0][1] || '');
  return (primera + ultima).toUpperCase();
}

function pintarTopbar() {
  const u = getUsuario();
  const who = document.querySelector('.who');
  if (u && who) {
    // Menu de usuario: avatar con iniciales, nombre y rol; abre "Mi perfil" y "Salir".
    const rolTexto = ROL_TEXTO[u.rol] || u.rol;
    who.innerHTML = `
      <div class="menu-usuario">
        <button type="button" class="menu-usuario-boton" aria-haspopup="menu" aria-expanded="false" aria-controls="menu-usuario-lista">
          <span class="avatar">${esc(iniciales(u.nombre || u.email))}</span>
          <span class="menu-usuario-texto"><b>${esc(u.nombre || u.email)}</b><span>${esc(rolTexto)}</span></span>
          <svg class="chevron" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>
        </button>
        <div class="menu-usuario-lista" id="menu-usuario-lista" role="menu" hidden>
          <div class="menu-usuario-cabecera"><b>${esc(u.nombre || '')}</b><span>${esc(u.email)}</span></div>
          <a href="cuenta.html" role="menuitem">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/></svg>
            Mi perfil</a>
          <a href="login.html" id="link-salir" role="menuitem">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M9 4H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h3"/><path d="M14 17l5-5-5-5M19 12H9"/></svg>
            Salir</a>
        </div>
      </div>`;
    const boton = who.querySelector('.menu-usuario-boton');
    const lista = who.querySelector('.menu-usuario-lista');
    const abrir = (si) => {
      lista.hidden = !si;
      boton.setAttribute('aria-expanded', si ? 'true' : 'false');
      if (si) lista.querySelector('a').focus();
    };
    boton.addEventListener('click', () => abrir(lista.hidden));
    document.addEventListener('click', (e) => { if (!who.contains(e.target)) abrir(false); });
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !lista.hidden) { abrir(false); boton.focus(); } });
    who.querySelector('#link-salir').addEventListener('click', cerrarSesion);
  }
  pintarRail();
  if (u && u.rol !== 'admin') {
    agregarBotonBuscar();
    iniciarPaleta();
  }
  revisarTerminos();
  pintarAvisoPlan();
}

// ============== NOTIFICACIONES TOAST ==============
// Aviso del plan (cobro simulado): solo aparece cuando hay algo que hacer: la prueba por terminar, un pago pendiente o
// la cuenta en solo lectura. Con el plan al dia no se ve nada.
async function pintarAvisoPlan() {
  const u = getUsuario();
  if (!u || u.rol === 'admin' || u.debe_cambiar_clave || u.debe_activar_2fa) return;
  const contenido = document.querySelector('.content');
  if (!contenido) return;
  let resumen = null;
  try {
    // Siempre se pregunta de nuevo: el estado del plan puede cambiar en cualquier momento (un cobro, la administracion).
    const sesion = await apiFetch('/sesion');
    resumen = sesion.suscripcion || null;
  } catch (e) { return; }
  const previo = document.getElementById('aviso-plan');
  if (previo) previo.remove();
  if (!resumen) return;
  const dias = resumen.dias_restantes;
  const jefe = u.rol === 'jefe';
  let nivel = null;
  let texto = '';
  let enlace = '';
  if (resumen.estado === 'prueba' && dias !== null && dias <= 7) {
    nivel = 'info';
    texto = `Le ${palabra(dias, 'queda', 'quedan')} ${dias} ${palabra(dias, 'día', 'días')} de prueba gratuita. Después la consultora pasa a solo lectura (sus datos no se borran).`;
    enlace = 'Elegir un plan';
  } else if (resumen.estado === 'gracia') {
    nivel = 'warn';
    texto = `No se pudo cobrar la suscripción de la consultora. ${dias === 1 ? 'Queda 1 día' : `Quedan ${dias} días`} para corregir el pago antes de pasar a solo lectura.`;
    enlace = 'Corregir el pago';
  } else if (resumen.estado === 'suspendida') {
    nivel = 'bad';
    texto = 'La consultora está en solo lectura: se puede consultar y descargar todo, pero no crear ni cambiar nada. Sus datos están intactos.';
    enlace = 'Reactivar la suscripción';
  }
  if (!nivel) return;
  const caja = document.createElement('div');
  caja.id = 'aviso-plan';
  caja.className = 'aviso-plan aviso-plan-' + nivel;
  caja.setAttribute('role', 'status');
  caja.innerHTML = `<span>${esc(texto)}${jefe ? '' : ' Avise al director de proyectos.'}</span>`
    + (jefe ? `<a href="empresa.html#plan" class="btn btn-ghost">${esc(enlace)}</a>` : '');
  contenido.prepend(caja);
}

function mostrarToast(mensaje, tipo = 'exito') {
  let container = document.getElementById('toast-container');
  
  // Si no existe el contenedor, lo creamos
  if (!container) {
    container = document.createElement('div');
    container.id = 'toast-container';
    document.body.appendChild(container);
  }

  const toast = document.createElement('div');
  toast.className = `toast ${tipo}`;
  
  const icono = tipo === 'exito'
    ? '<path d="M5 12l5 5 9-10"/>'
    : '<path d="M12 7v6M12 17h.01"/>';
  toast.setAttribute('role', 'status');
  toast.innerHTML = '<span class="ico"><svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="3" '
    + `stroke-linecap="round">${icono}</svg></span> <span>${esc(mensaje)}</span>`;
  
  container.appendChild(toast);

  // Desaparece después de 3 segundos
  setTimeout(() => {
    toast.classList.add('fade-out');
    setTimeout(() => toast.remove(), 300);
  }, 3000);
}

// ============== Menu lateral: hamburguesa en celular y en escritorio ==============
// En pantallas de 820 px o menos el menu se oculta y se abre con el boton de la barra de arriba; se cierra
// con el fondo, con Escape o al elegir una opcion. En escritorio el mismo boton oculta o muestra el menu
// y recuerda la eleccion en este navegador.
function iniciarMenuMovil() {
  const rail = document.querySelector('.rail');
  const topbar = document.querySelector('.topbar');
  if (!rail || !topbar || document.querySelector('.btn-menu')) return;
  rail.id = rail.id || 'menu-lateral';

  const boton = document.createElement('button');
  boton.type = 'button';
  boton.className = 'btn-menu';
  boton.setAttribute('aria-controls', rail.id);
  boton.setAttribute('aria-label', 'Mostrar u ocultar el menú');
  boton.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">'
    + '<path d="M4 7h16M4 12h16M4 17h16"/></svg><span class="btn-menu-texto">Menú</span>';
  topbar.insertBefore(boton, topbar.firstChild);

  // Escritorio: menu visible u oculto, recordado entre pantallas y visitas (solo en este navegador).
  const esEscritorio = () => window.innerWidth > 820;
  const sincronizar = () => boton.setAttribute('aria-expanded',
    esEscritorio() ? String(!document.body.classList.contains('menu-oculto')) : String(document.body.classList.contains('menu-abierto')));
  let oculto = false;
  try { oculto = localStorage.getItem('menu_oculto') === '1'; } catch (e) { /* sin almacenamiento: queda visible */ }
  document.body.classList.toggle('menu-oculto', oculto);
  sincronizar();

  const fondo = document.createElement('div');
  fondo.className = 'menu-fondo';
  document.body.appendChild(fondo);

  const abrir = (si) => {
    document.body.classList.toggle('menu-abierto', si);
    sincronizar();
  };
  boton.addEventListener('click', () => {
    if (!esEscritorio()) { abrir(!document.body.classList.contains('menu-abierto')); return; }
    const ocultar = !document.body.classList.contains('menu-oculto');
    document.body.classList.toggle('menu-oculto', ocultar);
    try { localStorage.setItem('menu_oculto', ocultar ? '1' : '0'); } catch (e) { /* no se pudo recordar */ }
    sincronizar();
  });
  fondo.addEventListener('click', () => abrir(false));
  rail.querySelectorAll('a').forEach(a => a.addEventListener('click', () => abrir(false)));
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') abrir(false); });
  window.addEventListener('resize', () => { if (esEscritorio()) abrir(false); else sincronizar(); });
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', iniciarMenuMovil);
} else {
  iniciarMenuMovil();
}

// ============== MENU LATERAL, MARCA DE LA EMPRESA ==============
// El menu se arma segun el rol (asi todas las pantallas comparten el mismo y no se
// desfasan) y muestra el nombre y el logo de la consultora a la que pertenece el usuario.
const ICONOS = {
  panel: '<rect x="3.5" y="3.5" width="7" height="7"/><rect x="13.5" y="3.5" width="7" height="7"/><rect x="3.5" y="13.5" width="7" height="7"/><rect x="13.5" y="13.5" width="7" height="7"/>',
  carpeta: '<path d="M4 6.5a1.5 1.5 0 0 1 1.5-1.5H10l2 2.5h6.5A1.5 1.5 0 0 1 20 9v9a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 18z"/>',
  nuevo: '<path d="M6 3.5h9l4 4V20a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V4.5a1 1 0 0 1 1-1z"/><path d="M12 11v6M9 14h6"/>',
  historial: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
  equipo: '<circle cx="9" cy="8.5" r="3.2"/><path d="M3.5 19c.6-3.2 2.8-5 5.5-5s4.9 1.8 5.5 5"/><circle cx="17" cy="9.5" r="2.4"/><path d="M15.8 14.2c2.3.2 4 1.8 4.6 4.8"/>',
  empresa: '<path d="M4 20V6.5L12 3l8 3.5V20"/><path d="M9 20v-5h6v5M8 9.5h.01M12 9.5h.01M16 9.5h.01"/>',
  buscar: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M19.5 19.5 15 15"/>',
  ayuda: '<circle cx="12" cy="12" r="8.5"/><path d="M9.6 9.4a2.5 2.5 0 1 1 3.6 2.2c-.8.5-1.2 1-1.2 1.9M12 16.8h.01"/>',
  plataforma: '<rect x="3.5" y="4" width="17" height="6" rx="1.5"/><rect x="3.5" y="14" width="17" height="6" rx="1.5"/><path d="M7 7h.01M7 17h.01"/>',
  estado: '<path d="M3 12h4l2.5-6 4 12 2.5-6H21"/>',
  persona: '<circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/>',
};

function itemsDeMenu(rol) {
  const panel = { href: 'dashboard.html', icono: 'panel', texto: 'Panel' };
  const ayuda = { href: 'ayuda.html', icono: 'ayuda', texto: 'Ayuda' };
  if (rol === 'admin') {
    return [{ href: '/admin/panel', icono: 'plataforma', texto: 'Plataforma' },
            { href: 'estado.html', icono: 'estado', texto: 'Estado del servicio' }, ayuda];
  }
  if (rol === 'promotor') {
    return [panel, { href: 'expedientes.html', icono: 'carpeta', texto: 'Mis expedientes' },
            { href: 'consulta-publica.html', icono: 'buscar', texto: 'Consulta de estado' }, ayuda];
  }
  const items = [panel,
    { href: 'expedientes.html', icono: 'carpeta', texto: rol === 'jefe' ? 'Expedientes' : 'Mis expedientes' },
    { href: 'expediente-nuevo.html', icono: 'nuevo', texto: 'Nuevo expediente' },
    { href: 'historial.html', icono: 'historial', texto: 'Historial' }];
  if (rol === 'jefe') {
    items.push({ href: 'equipo.html', icono: 'equipo', texto: 'Equipo' },
               { href: 'empresa.html', icono: 'empresa', texto: 'Mi consultora' });
  }
  items.push({ href: 'consulta-publica.html', icono: 'buscar', texto: 'Consulta de estado' }, ayuda);
  return items;
}

// Las pantallas de detalle pertenecen a "Expedientes".
const PAGINA_PADRE = { 'expediente-detalle.html': 'expedientes.html', 'panel': '/admin/panel' };

function pintarRail() {
  const rail = document.querySelector('.rail');
  const u = getUsuario();
  if (!rail || !u) return;
  const nav = rail.querySelector('nav');
  const pagina = window.location.pathname.split('/').pop() || 'index.html';
  const activa = PAGINA_PADRE[pagina] || pagina;
  if (nav) {
    nav.innerHTML = itemsDeMenu(u.rol).map(i =>
      `<a href="${i.href}"${i.href === activa ? ' class="active" aria-current="page"' : ''}>`
      + `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">${ICONOS[i.icono]}</svg>${esc(i.texto)}</a>`).join('');
  }
  const e = u.empresa;
  const marca = rail.querySelector('.rail-brand');
  if (e && marca) {
    document.documentElement.style.setProperty('--empresa', e.color || '#17805a');
    const sello = e.logo
      ? `<div class="seal seal-logo"><img src="${esc(e.logo)}" alt=""></div>`
      : `<div class="seal seal-iniciales" aria-hidden="true">${esc(iniciales(e.nombre))}</div>`;
    marca.innerHTML = `${sello}<div><b>${esc(e.nombre)}</b><span>Apto</span></div>`;
    marca.classList.add('con-empresa');
  } else if (u.rol === 'admin' && marca) {
    marca.innerHTML = marca.innerHTML.replace('Expedientes ambientales', 'Administración');
  }
  pintarEspacios(rail, u);
}

// Colores de las letras de los "espacios" (vistas guardadas): el mismo nombre, siempre el mismo color.
const COLORES_ESPACIO = ['#7c5ac8', '#2563a8', '#17805a', '#c2410c', '#0e7c86', '#b4261c', '#9a5b00', '#3e4650'];
function colorDe(texto) {
  let h = 0;
  for (const ch of String(texto)) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return COLORES_ESPACIO[h % COLORES_ESPACIO.length];
}

// Las vistas guardadas de la persona, como atajos en el menu (abren Expedientes con esa vista).
async function pintarEspacios(rail, u) {
  // Con una obligacion pendiente (contraseña temporal, dos pasos) el servidor solo deja ir a "Mi perfil".
  if (!u || u.rol === 'admin' || u.debe_cambiar_clave || u.debe_activar_2fa || !rail.querySelector('nav')) return;
  try {
    const d = await apiFetch('/vistas');
    const vistas = d.vistas || [];
    let cont = rail.querySelector('.rail-espacios');
    if (!vistas.length) { if (cont) cont.remove(); return; }
    if (!cont) {
      cont = document.createElement('div');
      cont.className = 'rail-espacios';
      rail.querySelector('nav').after(cont);
    }
    const actual = new URLSearchParams(window.location.search).get('vista');
    cont.innerHTML = '<h4>Vistas guardadas</h4>' + vistas.map(v =>
      `<a href="expedientes.html?vista=${esc(v.id)}"${String(v.id) === actual ? ' class="activa"' : ''}>`
      + `<span class="espacio-ico" style="background:${colorDe(v.nombre)};">${esc((v.nombre || '?')[0].toUpperCase())}</span>`
      + `<span class="espacio-nombre">${esc(v.nombre)}</span></a>`).join('');
  } catch (e) { /* sin vistas: el menu queda como esta */ }
}

// ============== VENTANAS (confirmaciones, avisos que se muestran una vez) ==============
// abrirModal({ titulo, html, acciones: [{ texto, clase, alHacerClic }], cerrable })
// Devuelve { cerrar, el }. Escape cierra si es cerrable; el foco queda dentro mientras esta abierta.
// Si alHacerClic devuelve false, la ventana no se cierra.
function abrirModal({ titulo, html, acciones = [], cerrable = true }) {
  const previo = document.activeElement;
  const fondo = document.createElement('div');
  fondo.className = 'modal-fondo';
  fondo.innerHTML = `<div class="modal" role="dialog" aria-modal="true" aria-labelledby="modal-titulo">
      <h3 id="modal-titulo">${esc(titulo)}</h3><div class="modal-cuerpo">${html || ''}</div>
      <div class="modal-acciones"></div></div>`;
  const caja = fondo.querySelector('.modal');
  const barra = fondo.querySelector('.modal-acciones');
  const cerrar = () => {
    document.removeEventListener('keydown', teclas, true);
    fondo.remove();
    if (previo && previo.focus) previo.focus();
  };
  acciones.forEach(a => {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = a.clase || 'btn btn-ghost';
    b.textContent = a.texto;
    b.addEventListener('click', async () => {
      if (a.alHacerClic) {
        const resultado = await a.alHacerClic({ cerrar, el: caja });
        if (resultado === false) return;
      }
      cerrar();
    });
    barra.appendChild(b);
  });
  function teclas(ev) {
    if (ev.key === 'Escape' && cerrable) { ev.stopPropagation(); cerrar(); return; }
    if (ev.key !== 'Tab') return;
    const foco = caja.querySelectorAll('button, a[href], input, select, textarea, [tabindex]:not([tabindex="-1"])');
    if (!foco.length) return;
    const primero = foco[0], ultimo = foco[foco.length - 1];
    if (ev.shiftKey && document.activeElement === primero) { ev.preventDefault(); ultimo.focus(); }
    else if (!ev.shiftKey && document.activeElement === ultimo) { ev.preventDefault(); primero.focus(); }
  }
  document.addEventListener('keydown', teclas, true);
  if (cerrable) fondo.addEventListener('mousedown', (ev) => { if (ev.target === fondo) cerrar(); });
  document.body.appendChild(fondo);
  (caja.querySelector('input, select, textarea') || barra.querySelector('button') || caja).focus();
  return { cerrar, el: caja };
}

// Confirmacion propia (en lugar de confirm()): devuelve una promesa con true o false.
function confirmar(titulo, mensaje, textoBoton = 'Confirmar', peligro = false) {
  return new Promise(resolver => {
    abrirModal({
      titulo, html: `<p>${esc(mensaje)}</p>`,
      acciones: [
        { texto: 'Cancelar', clase: 'btn btn-ghost', alHacerClic: () => resolver(false) },
        { texto: textoBoton, clase: peligro ? 'btn btn-peligro' : 'btn btn-brass', alHacerClic: () => resolver(true) },
      ],
    });
  });
}

// Copia texto al portapapeles y lo avisa.
async function copiarTexto(texto, aviso = 'Copiado.') {
  try { await navigator.clipboard.writeText(texto); mostrarToast(aviso, 'exito'); }
  catch (e) { mostrarToast('No se pudo copiar; selecciónelo y copie a mano.', 'error'); }
}

// ============== TERMINOS Y POLITICA DE PRIVACIDAD ==============
// Quien aun no los acepto (cuentas anteriores) los ve una vez al entrar.
async function revisarTerminos() {
  const u = getUsuario();
  // Con una obligacion pendiente (contraseña temporal, dos pasos) todavia no es momento de ventanas ni recorridos.
  if (!u || u.debe_cambiar_clave || u.debe_activar_2fa) return;
  if (sessionStorage.getItem('terminos_ok') === '1' && sessionStorage.getItem('tour_ok') === '1') return;
  try {
    const s = await apiFetch('/sesion');
    if (!s.terminos_pendientes) {
      sessionStorage.setItem('terminos_ok', '1');
      ofrecerTour(s);
      return;
    }
    abrirModal({
      titulo: 'Términos y privacidad',
      html: '<p>Para seguir usando la plataforma, confirme que leyó y acepta los '
        + '<a href="terminos.html" target="_blank" rel="noopener">términos de uso</a> y la '
        + '<a href="privacidad.html" target="_blank" rel="noopener">política de privacidad</a>.</p>',
      cerrable: false,
      acciones: [{
        texto: 'Acepto', clase: 'btn btn-brass',
        alHacerClic: async () => {
          const r = await apiFetch('/cuenta/terminos', { method: 'POST', body: '{}' });
          if (!r.ok) { mostrarToast(r.mensaje || 'No se pudo registrar.', 'error'); return false; }
          sessionStorage.setItem('terminos_ok', '1');
          ofrecerTour(s);   // el recorrido llega justo despues de aceptar
        },
      }],
    });
  } catch (e) { /* sin red: se vuelve a intentar en la proxima pantalla */ }
}

// ============== BUSQUEDA GLOBAL (Ctrl+K) ==============
function agregarBotonBuscar() {
  const topbar = document.querySelector('.topbar');
  if (!topbar || topbar.querySelector('.btn-buscar')) return;
  const b = document.createElement('button');
  b.type = 'button';
  b.className = 'btn-buscar';
  b.setAttribute('aria-label', 'Buscar en la plataforma (Control K)');
  b.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">'
    + `${ICONOS.buscar}</svg><span>Buscar</span><kbd>Ctrl K</kbd>`;
  b.addEventListener('click', abrirPaleta);
  const who = topbar.querySelector('.who');
  topbar.insertBefore(b, who || null);
}

let paletaIniciada = false;
function iniciarPaleta() {
  if (paletaIniciada) return;
  paletaIniciada = true;
  document.addEventListener('keydown', (ev) => {
    const escribiendo = /^(INPUT|TEXTAREA|SELECT)$/.test((ev.target.tagName || '')) || ev.target.isContentEditable;
    if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 'k') { ev.preventDefault(); abrirPaleta(); }
    else if (ev.key === '/' && !escribiendo && !document.querySelector('.paleta-fondo')) { ev.preventDefault(); abrirPaleta(); }
  });
}

function abrirPaleta() {
  if (document.querySelector('.paleta-fondo')) return;
  const u = getUsuario();
  if (!u) return;
  const previo = document.activeElement;
  const paginas = itemsDeMenu(u.rol).map(i => ({ grupo: 'Ir a', texto: i.texto, href: i.href, icono: i.icono }));
  const acciones = [];
  if (u.rol !== 'promotor') {
    acciones.push({ grupo: 'Acciones', texto: 'Crear un expediente', href: 'expediente-nuevo.html', icono: 'nuevo' });
  }
  acciones.push({ grupo: 'Acciones', texto: 'Descargar la cartera en Excel', href: '/exportar/cartera.xlsx', icono: 'carpeta' });
  acciones.push({ grupo: 'Acciones', texto: 'Mi perfil y seguridad', href: 'cuenta.html', icono: 'persona' });
  const comandos = [...acciones, ...paginas];

  const fondo = document.createElement('div');
  fondo.className = 'paleta-fondo';
  fondo.innerHTML = `<div class="paleta" role="dialog" aria-modal="true" aria-label="Buscar en la plataforma">
      <div class="paleta-campo">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">${ICONOS.buscar}</svg>
        <input type="text" id="paleta-q" role="combobox" aria-expanded="true" aria-controls="paleta-lista" aria-autocomplete="list"
               placeholder="Código, proyecto, cliente o una acción…" autocomplete="off" maxlength="80">
        <kbd>Esc</kbd>
      </div>
      <ul id="paleta-lista" role="listbox"></ul>
      <div class="paleta-pie"><span><kbd>↑</kbd><kbd>↓</kbd> moverse</span><span><kbd>Enter</kbd> abrir</span></div>
    </div>`;
  document.body.appendChild(fondo);
  const campo = fondo.querySelector('#paleta-q');
  const lista = fondo.querySelector('#paleta-lista');
  let filas = [];
  let sel = 0;
  let temporizador = null;
  let consulta = 0;

  const cerrar = () => { document.removeEventListener('keydown', teclas, true); fondo.remove(); if (previo && previo.focus) previo.focus(); };
  const ir = (f) => { if (!f) return; cerrar(); window.location.href = f.href; };

  function pintar() {
    let grupo = '';
    lista.innerHTML = filas.length ? filas.map((f, i) => {
      const cab = f.grupo !== grupo ? `<li class="paleta-grupo" role="presentation">${esc(f.grupo)}</li>` : '';
      grupo = f.grupo;
      return `${cab}<li role="option" id="paleta-op-${i}" data-i="${i}" aria-selected="${i === sel}" class="${i === sel ? 'sel' : ''}">`
        + `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true">${ICONOS[f.icono] || ICONOS.carpeta}</svg>`
        + `<span class="paleta-texto"><b>${esc(f.texto)}</b>${f.detalle ? `<small>${esc(f.detalle)}</small>` : ''}</span></li>`;
    }).join('') : '<li class="paleta-vacio" role="presentation">Sin resultados.</li>';
    campo.setAttribute('aria-activedescendant', filas.length ? `paleta-op-${sel}` : '');
    const activo = lista.querySelector('li.sel');
    if (activo) activo.scrollIntoView({ block: 'nearest' });
  }

  function filtrarComandos(q) {
    const n = q.toLowerCase();
    return comandos.filter(c => !n || c.texto.toLowerCase().includes(n));
  }

  async function buscar() {
    const q = campo.value.trim();
    const mio = ++consulta;
    let encontrados = [];
    if (q.length >= 2) {
      try {
        const d = await apiFetch('/buscar?q=' + encodeURIComponent(q));
        if (mio !== consulta) return;  // llego una busqueda mas nueva
        encontrados = (d.expedientes || []).map(e => ({
          grupo: 'Expedientes', texto: `${e.codigo} · ${e.proyecto}`, detalle: `${e.promotor} — ${e.estado}`,
          href: 'expediente-detalle.html?codigo=' + encodeURIComponent(e.codigo), icono: 'carpeta' }));
        encontrados.push(...(d.personas || []).map(p => ({
          grupo: 'Equipo', texto: p.nombre, detalle: p.email, href: 'equipo.html', icono: 'equipo' })));
      } catch (e) { /* sin red: quedan los comandos */ }
    }
    filas = [...encontrados, ...filtrarComandos(q)];
    sel = 0;
    pintar();
  }

  function teclas(ev) {
    if (ev.key === 'Escape') { ev.stopPropagation(); cerrar(); }
    else if (ev.key === 'ArrowDown') { ev.preventDefault(); sel = Math.min(filas.length - 1, sel + 1); pintar(); }
    else if (ev.key === 'ArrowUp') { ev.preventDefault(); sel = Math.max(0, sel - 1); pintar(); }
    else if (ev.key === 'Enter') { ev.preventDefault(); ir(filas[sel]); }
    else if (ev.key === 'Tab') { ev.preventDefault(); }
  }
  document.addEventListener('keydown', teclas, true);
  fondo.addEventListener('mousedown', (ev) => { if (ev.target === fondo) cerrar(); });
  lista.addEventListener('click', (ev) => { const li = ev.target.closest('li[data-i]'); if (li) ir(filas[Number(li.dataset.i)]); });
  lista.addEventListener('mousemove', (ev) => {
    const li = ev.target.closest('li[data-i]');
    if (li && Number(li.dataset.i) !== sel) { sel = Number(li.dataset.i); pintar(); }
  });
  campo.addEventListener('input', () => { clearTimeout(temporizador); temporizador = setTimeout(buscar, 180); });
  filas = comandos;
  pintar();
  campo.focus();
}

// ============== GRAFICOS SENCILLOS (SVG, sin librerias) ==============
// graficoDona([{ etiqueta, valor, color }], textoCentro, subtexto) -> HTML con la dona y su leyenda.
function graficoDona(partes, centro, sub) {
  const total = partes.reduce((a, p) => a + p.valor, 0);
  let acumulado = 0;
  const arcos = total ? partes.filter(p => p.valor > 0).map(p => {
    const largo = p.valor / total * 100;
    const arco = `<circle cx="21" cy="21" r="15.915" fill="none" stroke="${p.color}" stroke-width="6" stroke-dasharray="${largo.toFixed(2)} ${(100 - largo).toFixed(2)}" stroke-dashoffset="${(25 - acumulado).toFixed(2)}"><title>${esc(p.etiqueta)}: ${esc(p.valor)}</title></circle>`;
    acumulado += largo;
    return arco;
  }).join('') : '';
  const resumen = partes.map(p => `${p.etiqueta}: ${p.valor}`).join(', ');
  return `<div class="dona-caja"><svg class="dona" viewBox="0 0 42 42" role="img" aria-label="${esc(resumen)}">
      <circle cx="21" cy="21" r="15.915" fill="none" stroke="#eceef2" stroke-width="6"/>${arcos}
      <text x="21" y="21.5" text-anchor="middle" class="dona-num">${esc(centro)}</text>
      ${sub ? `<text x="21" y="27" text-anchor="middle" class="dona-sub">${esc(sub)}</text>` : ''}</svg>
    <ul class="dona-leyenda">${partes.map(p => `<li><i style="background:${p.color};"></i><span>${esc(p.etiqueta)}</span><b>${esc(p.valor)}</b></li>`).join('')}</ul></div>`;
}

// Grafico de area suave con la tendencia diaria: graficoAreaDia([{ dia: '15/11', n: 2 }, ...], texto para lectores de pantalla).
// La curva no se sale de los datos (interpolacion monotona); el pico lleva su valor y el ultimo dia se marca como «hoy».
function trazoSuave(p) {
  const n = p.length;
  if (n < 2) return `M${p[0][0].toFixed(1)} ${p[0][1].toFixed(1)}`;
  const dx = [], m = [], t = [];
  for (let i = 0; i < n - 1; i++) { dx[i] = p[i + 1][0] - p[i][0]; m[i] = (p[i + 1][1] - p[i][1]) / dx[i]; }
  t[0] = m[0]; t[n - 1] = m[n - 2];
  for (let i = 1; i < n - 1; i++) t[i] = m[i - 1] * m[i] <= 0 ? 0 : (m[i - 1] + m[i]) / 2;
  for (let i = 0; i < n - 1; i++) {
    if (m[i] === 0) { t[i] = 0; t[i + 1] = 0; continue; }
    const a = t[i] / m[i], b = t[i + 1] / m[i], q = a * a + b * b;
    if (q > 9) { const k = 3 / Math.sqrt(q); t[i] = k * a * m[i]; t[i + 1] = k * b * m[i]; }
  }
  let d = `M${p[0][0].toFixed(1)} ${p[0][1].toFixed(1)}`;
  for (let i = 0; i < n - 1; i++) {
    const x1 = p[i][0] + dx[i] / 3, y1 = p[i][1] + t[i] * dx[i] / 3;
    const x2 = p[i + 1][0] - dx[i] / 3, y2 = p[i + 1][1] - t[i + 1] * dx[i] / 3;
    d += ` C${x1.toFixed(1)} ${y1.toFixed(1)} ${x2.toFixed(1)} ${y2.toFixed(1)} ${p[i + 1][0].toFixed(1)} ${p[i + 1][1].toFixed(1)}`;
  }
  return d;
}

function graficoAreaDia(serie, ariaTexto) {
  const ancho = 560, alto = 205, izq = 30, der = 14, arriba = 24, base = 165;
  const max = Math.max(0, ...serie.map(p => p.n));
  const tope = max <= 4 ? 4 : Math.ceil(max / 4) * 4;
  const paso = (ancho - izq - der) / Math.max(1, serie.length - 1);
  const y = (n) => base - (n / tope) * (base - arriba);
  const pts = serie.map((p, i) => [izq + i * paso, y(p.n)]);
  const id = 'ga' + Math.random().toString(36).slice(2, 8);
  const rejilla = [0, 1, 2, 3, 4].map(k => {
    const yy = base - (k / 4) * (base - arriba);
    return `<line x1="${izq}" y1="${yy.toFixed(1)}" x2="${ancho - der}" y2="${yy.toFixed(1)}" stroke="var(--line)"${k ? ' stroke-dasharray="3 5"' : ''}/>`
      + (k % 2 === 0 ? `<text x="${izq - 8}" y="${(yy + 3.5).toFixed(1)}" text-anchor="end" font-size="10" fill="var(--text-faint)">${Math.round(tope * k / 4)}</text>` : '');
  }).join('');
  const etiquetas = serie.map((p, i) => ((serie.length - 1 - i) % 3 === 0)
    ? `<text x="${pts[i][0].toFixed(1)}" y="${base + 20}" text-anchor="middle" font-size="10.5" fill="${i === serie.length - 1 ? 'var(--brand-dark)' : 'var(--text-faint)'}" font-weight="${i === serie.length - 1 ? 700 : 400}">${i === serie.length - 1 ? 'hoy' : esc(p.dia)}</text>` : '').join('');
  const puntos = serie.map((p, i) => `<g><circle cx="${pts[i][0].toFixed(1)}" cy="${pts[i][1].toFixed(1)}" r="13" fill="transparent"><title>${esc(p.dia)}: ${esc(p.n)} ${p.n === 1 ? 'acción' : 'acciones'}</title></circle>`
    + (p.n ? `<circle cx="${pts[i][0].toFixed(1)}" cy="${pts[i][1].toFixed(1)}" r="4.5" fill="#fff" stroke="var(--brand)" stroke-width="2.5" pointer-events="none"/>` : '') + '</g>').join('');
  let pico = '';
  if (max > 0) {
    const i = serie.findIndex(p => p.n === max);
    const [px, py] = pts[i];
    const cx = Math.min(Math.max(px, izq + 14), ancho - der - 14);
    pico = `<g pointer-events="none"><rect x="${(cx - 14).toFixed(1)}" y="${(py - 32).toFixed(1)}" width="28" height="20" rx="10" fill="var(--brand-dark)"/>`
      + `<text x="${cx.toFixed(1)}" y="${(py - 18).toFixed(1)}" text-anchor="middle" font-size="11.5" font-weight="700" fill="#fff">${esc(max)}</text></g>`;
  }
  const curva = trazoSuave(pts);
  const area = `${curva} L${pts[pts.length - 1][0].toFixed(1)} ${base} L${pts[0][0].toFixed(1)} ${base} Z`;
  const vacio = max === 0
    ? `<text x="${ancho / 2}" y="${(base - 36).toFixed(1)}" text-anchor="middle" font-size="12.5" fill="var(--text-faint)">Sin actividad en este período</text>` : '';
  return `<svg viewBox="0 0 ${ancho} ${alto}" width="100%" role="img" aria-label="${esc(ariaTexto || '')}">`
    + `<defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" style="stop-color:var(--brand);stop-opacity:0.34"/><stop offset="1" style="stop-color:var(--brand);stop-opacity:0.02"/></linearGradient></defs>`
    + rejilla + `<path d="${area}" fill="url(#${id})"/>`
    + `<path d="${curva}" fill="none" stroke="var(--brand)" stroke-width="2.75" stroke-linecap="round" stroke-linejoin="round"/>`
    + vacio + puntos + pico + etiquetas + '</svg>';
}

// ============== TOUR DE BIENVENIDA ==============
// Recorrido guiado que cada cuenta ve UNA sola vez: el servidor recuerda que ya lo vio (usuarios.tour_visto_en),
// asi que no vuelve a salir al volver a entrar, ni desde otro equipo. Se puede repetir desde "Ayuda".
function pasosDelTour(u) {
  const nombre = (u.nombre || '').trim().split(/\s+/)[0] || '';
  const nav = (href) => [`.rail nav a[href="${href}"]`];
  const buscar = { sel: ['.btn-buscar'], titulo: 'Búsqueda rápida', texto: 'Pulse Ctrl + K (o la tecla /) desde cualquier pantalla para encontrar un expediente, una persona o una acción en un segundo.' };
  const perfil = { sel: ['.menu-usuario-boton'], titulo: 'Su cuenta', texto: 'Desde aquí abre «Mi perfil»: cambie su contraseña y active la verificación en dos pasos para proteger su acceso.' };
  const menuMovil = { sel: ['.btn-menu'], titulo: 'Menú', texto: 'Con este botón muestra u oculta el menú para moverse entre las secciones de la plataforma.' };
  const fin = { centro: true, titulo: '¡Listo!', texto: 'Cuando quiera repetir este recorrido, lo encuentra en «Ayuda». Que le vaya muy bien.' };
  const intro = (texto) => ({ centro: true, titulo: nombre ? `¡Bienvenido, ${nombre}!` : '¡Bienvenido!', texto });

  if (u.rol === 'admin') {
    return [
      intro('Este es el panel de administración de la plataforma. Le mostramos lo esencial en un minuto.'),
      { sel: ['#tab-resumen'], titulo: 'Resumen', texto: 'Las cifras de toda la plataforma y lo que conviene atender hoy: servicio, respaldos, empresas sin director y más.' },
      { sel: ['#tab-empresas'], titulo: 'Empresas', texto: 'Cree consultoras, genere el enlace de invitación de su director, desactívelas o restablezca el acceso de un director.' },
      { sel: ['#tab-respaldos'], titulo: 'Respaldos', texto: 'Cree, verifique, descargue y restaure respaldos de la base de datos y los documentos.' },
      { sel: ['#tab-servicio'], titulo: 'Servicio y errores', texto: 'El estado de la base de datos y los archivos, y los últimos errores con su código.' },
      perfil, fin,
    ];
  }
  if (u.rol === 'promotor') {
    return [
      intro('Aquí sigue el avance de sus trámites ambientales sin tener que llamar a nadie. Le mostramos cómo.'),
      menuMovil,
      { sel: nav('dashboard.html'), titulo: 'Panel', texto: 'Un resumen de sus proyectos y los avisos cuando un plazo está por vencer.' },
      { sel: nav('expedientes.html'), titulo: 'Mis expedientes', texto: 'El estado de cada proyecto, sus plazos y los documentos recibidos. Puede verlos en lista, tablero, calendario y más.' },
      { sel: nav('consulta-publica.html'), titulo: 'Consulta de estado', texto: 'Busque cualquier proyecto publicado por su código y descargue su resumen.' },
      buscar, perfil, fin,
    ];
  }
  const comun = [
    menuMovil,
    { sel: nav('dashboard.html'), titulo: 'Panel', texto: u.rol === 'jefe'
      ? 'Lo que necesita atención hoy: plazos por vencer, preparación de cada expediente y la carga de su equipo.'
      : 'Lo que necesita atención hoy: sus plazos por vencer y qué expediente está menos preparado.' },
    { sel: nav('expedientes.html'), titulo: u.rol === 'jefe' ? 'Expedientes' : 'Mis expedientes', texto: (u.rol === 'jefe'
      ? 'Toda la cartera de la consultora' : 'Los expedientes que lleva') + ' en lista, tablero, tabla, cronograma o calendario. Filtre, agrupe y guarde sus vistas favoritas: aparecen en el menú.' },
    { sel: nav('expediente-nuevo.html'), titulo: 'Nuevo expediente', texto: 'Elija la categoría del proyecto y la plataforma arma la lista de documentos que le corresponde.' },
    { sel: nav('historial.html'), titulo: 'Historial', texto: 'Quién hizo cada acción y cuándo. Es de solo lectura, así que sirve como evidencia.' },
  ];
  if (u.rol === 'jefe') {
    comun.push(
      { sel: nav('equipo.html'), titulo: 'Equipo', texto: 'Invite a su gente con un enlace de un solo uso, restablezca contraseñas y reasigne expedientes cuando alguien se vaya.' },
      { sel: nav('empresa.html'), titulo: 'Mi consultora', texto: 'La marca, los datos de la empresa, las políticas de seguridad, el uso, la exportación de todos sus datos y los accesos.' });
  }
  return [intro(u.rol === 'jefe' ? 'Esta es su consultora en la plataforma. Le mostramos lo esencial en un minuto.'
    : 'Aquí lleva sus expedientes ambientales, con los plazos siempre a la vista. Le mostramos lo esencial.'), ...comun, buscar, perfil, fin];
}

function elementoVisible(selectores) {
  for (const s of selectores || []) {
    const el = document.querySelector(s);
    if (!el) continue;
    const r = el.getBoundingClientRect();
    const dentro = r.width > 0 && r.height > 0 && r.right > 0 && r.left < window.innerWidth && r.bottom > 0 && r.top < window.innerHeight;
    if (dentro && getComputedStyle(el).visibility !== 'hidden') return el;
  }
  return null;
}

// iniciarTour(): arranca el recorrido. Devuelve false si no hay nada que mostrar en esta pantalla.
function iniciarTour() {
  const u = getUsuario();
  if (!u || document.querySelector('.tour-fondo')) return false;
  // Con el menu oculto en escritorio no habria nada que senalar: se muestra mientras dura el recorrido.
  const menuEstabaOculto = document.body.classList.contains('menu-oculto');
  if (menuEstabaOculto) document.body.classList.remove('menu-oculto');
  const pasos = pasosDelTour(u).map(p => ({ ...p, el: p.centro ? null : elementoVisible(p.sel) })).filter(p => p.centro || p.el);
  if (pasos.length < 3) {
    if (menuEstabaOculto) document.body.classList.add('menu-oculto');
    return false;
  }

  const previo = document.activeElement;
  const fondo = document.createElement('div');
  fondo.className = 'tour-fondo';
  fondo.innerHTML = '<div class="tour-foco" hidden></div>'
    + '<div class="tour-tarjeta" role="dialog" aria-modal="true" aria-labelledby="tour-titulo" aria-describedby="tour-texto">'
    + '<div class="tour-pasos" id="tour-pasos"></div><h3 id="tour-titulo"></h3><p id="tour-texto"></p>'
    + '<div class="tour-acciones"><button type="button" class="tour-saltar">Saltar</button><span class="tour-botones">'
    + '<button type="button" class="btn btn-ghost tour-ant">Anterior</button><button type="button" class="btn btn-brass tour-sig">Siguiente</button></span></div></div>';
  document.body.appendChild(fondo);
  const foco = fondo.querySelector('.tour-foco');
  const tarjeta = fondo.querySelector('.tour-tarjeta');
  const bAnt = fondo.querySelector('.tour-ant');
  const bSig = fondo.querySelector('.tour-sig');
  let i = 0;

  const cerrar = () => {
    document.removeEventListener('keydown', teclas, true);
    window.removeEventListener('resize', colocar);
    fondo.remove();
    if (menuEstabaOculto) document.body.classList.add('menu-oculto');
    if (previo && previo.focus) previo.focus();
  };

  function colocar() {
    const p = pasos[i];
    const ancho = Math.min(360, window.innerWidth - 24);
    tarjeta.style.width = ancho + 'px';
    if (p.centro) {
      foco.hidden = true;
      fondo.classList.add('centrado');
      tarjeta.style.left = Math.max(12, (window.innerWidth - ancho) / 2) + 'px';
      tarjeta.style.top = Math.max(12, (window.innerHeight - tarjeta.offsetHeight) / 2) + 'px';
      return;
    }
    fondo.classList.remove('centrado');
    const r = p.el.getBoundingClientRect();
    const margen = 6;
    foco.hidden = false;
    Object.assign(foco.style, { left: r.left - margen + 'px', top: r.top - margen + 'px', width: r.width + margen * 2 + 'px', height: r.height + margen * 2 + 'px' });
    const alto = tarjeta.offsetHeight;
    let left, top;
    if (r.right + 16 + ancho <= window.innerWidth && r.left < 320) {          // a la derecha (menu lateral)
      left = r.right + 16; top = r.top + r.height / 2 - alto / 2;
    } else {                                                                      // debajo, o encima si no cabe
      left = r.left + r.width / 2 - ancho / 2;
      top = r.bottom + 14;
      if (top + alto > window.innerHeight - 12) top = r.top - alto - 14;
    }
    tarjeta.style.left = Math.min(Math.max(12, left), window.innerWidth - ancho - 12) + 'px';
    tarjeta.style.top = Math.min(Math.max(12, top), window.innerHeight - alto - 12) + 'px';
  }

  function mostrar() {
    const p = pasos[i];
    document.getElementById('tour-pasos').textContent = `${i + 1} de ${pasos.length}`;
    document.getElementById('tour-titulo').textContent = p.titulo;
    document.getElementById('tour-texto').textContent = p.texto;
    bAnt.hidden = i === 0;
    bSig.textContent = i === pasos.length - 1 ? 'Terminar' : 'Siguiente';
    if (p.el) p.el.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    colocar();
    bSig.focus();
  }
  const siguiente = () => { if (i === pasos.length - 1) cerrar(); else { i += 1; mostrar(); } };
  const anterior = () => { if (i > 0) { i -= 1; mostrar(); } };

  function teclas(ev) {
    if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); cerrar(); }
    else if (ev.key === 'ArrowRight') { ev.preventDefault(); siguiente(); }
    else if (ev.key === 'ArrowLeft') { ev.preventDefault(); anterior(); }
    else if (ev.key === 'Tab') {
      const items = [...tarjeta.querySelectorAll('button:not([hidden])')];
      const primero = items[0], ultimo = items[items.length - 1];
      if (ev.shiftKey && document.activeElement === primero) { ev.preventDefault(); ultimo.focus(); }
      else if (!ev.shiftKey && document.activeElement === ultimo) { ev.preventDefault(); primero.focus(); }
    }
  }
  bSig.addEventListener('click', siguiente);
  bAnt.addEventListener('click', anterior);
  fondo.querySelector('.tour-saltar').addEventListener('click', cerrar);
  document.addEventListener('keydown', teclas, true);
  window.addEventListener('resize', colocar);
  mostrar();
  return true;
}

// Despues de los terminos: si la cuenta nunca vio el recorrido, se muestra y se anota YA como visto
// (una sola vez; si lo cierra a medias, puede repetirlo desde "Ayuda").
function ofrecerTour(sesionDatos) {
  if (!sesionDatos || !sesionDatos.tour_pendiente) { sessionStorage.setItem('tour_ok', '1'); return; }
  setTimeout(async () => {
    if (!iniciarTour()) return;           // pantalla sin menu (o muy pequeña): se intenta en la siguiente
    sessionStorage.setItem('tour_ok', '1');
    try { await apiFetch('/cuenta/tour', { method: 'POST', body: '{}' }); } catch (e) { /* se reintentara */ }
  }, 900);
}
