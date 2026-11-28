// Mi consultora: marca, datos, políticas, plan y facturación, uso, exportación, accesos y titularidad. Solo el director de proyectos.
const usuario = requireAuth();
if (usuario) {
  pintarTopbar();
  if (usuario.rol !== 'jefe') {
    window.location.href = 'dashboard.html';
  } else {
    // ---------- Pestañas ----------
    const pestanas = ['marca', 'datos', 'politicas', 'plan', 'uso', 'datos-exportar', 'accesos', 'titularidad'];
    const cargadas = new Set();
    const cargadores = {
      marca: () => cargarMarca(), datos: () => cargarDatos(), politicas: () => cargarPoliticas(), plan: () => cargarPlan(), uso: () => cargarUso(),
      accesos: () => cargarAccesos(), titularidad: () => cargarTitularidad(),
    };
    function abrirPestana(nombre, forzar) {
      pestanas.forEach(p => {
        document.getElementById('tab-' + p).setAttribute('aria-selected', String(p === nombre));
        document.getElementById('sec-' + p).hidden = p !== nombre;
      });
      history.replaceState(null, '', window.location.pathname + '#' + nombre);
      if (cargadores[nombre] && (forzar || !cargadas.has(nombre))) {
        cargadas.add(nombre);
        Promise.resolve(cargadores[nombre]()).catch(console.error);
      }
    }
    pestanas.forEach(p => document.getElementById('tab-' + p).addEventListener('click', () => abrirPestana(p)));

    const num = (n) => Number(n || 0).toLocaleString('es-PA');
    const tamano = (b) => b >= 1073741824 ? (b / 1073741824).toFixed(2) + ' GB' : b >= 1048576 ? (b / 1048576).toFixed(1) + ' MB' : Math.max(0, Math.round(b / 1024)) + ' KB';

    // Pide la contraseña actual (y opcionalmente otro dato) en una ventana. Devuelve valores o null.
    function pedirClave({ titulo, texto, boton = 'Continuar', peligro = false }) {
      return new Promise(resolver => {
        let enviado = false;
        abrirModal({
          titulo,
          html: `<p>${esc(texto)}</p><div class="doc-field"><label for="m-clave">Contraseña actual</label>
            <input type="password" id="m-clave" autocomplete="current-password"></div><div class="doc-msg" id="m-error" role="alert"></div>`,
          acciones: [
            { texto: 'Cancelar', clase: 'btn btn-ghost', alHacerClic: () => { if (!enviado) resolver(null); } },
            {
              texto: boton, clase: peligro ? 'btn btn-peligro' : 'btn btn-brass',
              alHacerClic: ({ el }) => {
                const password = el.querySelector('#m-clave').value;
                if (!password) { const e = el.querySelector('#m-error'); e.className = 'doc-msg show error'; e.textContent = 'Escriba su contraseña actual.'; return false; }
                enviado = true;
                resolver({ password });
              },
            },
          ],
        });
      });
    }
    const avisar = (r, ok = 'Listo.') => mostrarToast(r.mensaje || (r.ok ? ok : 'No se pudo completar.'), r.ok ? 'exito' : 'error');

    // ================= Marca =================
    let empresa = null;
    let colores = [];
    let elegido = null;

    function guardarEnSesion(nueva) {
      empresa = nueva;
      usuario.empresa = nueva;
      sessionStorage.setItem('usuario', JSON.stringify(usuario));
      pintarRail();
      pintarMarca();
    }
    function pintarMarca() {
      document.getElementById('nombre-empresa').value = empresa.nombre;
      elegido = empresa.color;
      document.getElementById('colores').innerHTML = colores.map(c =>
        `<button type="button" role="radio" aria-checked="${c === elegido}" aria-label="Color ${esc(c)}" data-color="${esc(c)}" style="background:${esc(c)};"></button>`).join('');
      const marco = document.getElementById('logo-marco');
      if (empresa.logo) marco.innerHTML = `<img src="${esc(empresa.logo)}" alt="Logo actual">`;
      else marco.textContent = iniciales(empresa.nombre);
      document.getElementById('btn-quitar-logo').hidden = !empresa.logo;
      pintarVista();
    }
    function pintarVista() {
      const nombre = document.getElementById('nombre-empresa').value.trim() || empresa.nombre;
      const sello = empresa.logo
        ? `<div class="seal seal-logo"><img src="${esc(empresa.logo)}" alt=""></div>`
        : `<div class="seal seal-iniciales" aria-hidden="true">${esc(iniciales(nombre))}</div>`;
      const vista = document.getElementById('vista-marca');
      vista.style.setProperty('--empresa', elegido);
      vista.innerHTML = `${sello}<div><b>${esc(nombre)}</b><span>Apto</span></div>`;
    }
    async function cargarMarca() {
      const d = await apiFetch('/organizacion');
      empresa = d.empresa;
      colores = d.colores || [];
      pintarMarca();
    }
    document.getElementById('colores').addEventListener('click', (e) => {
      const b = e.target.closest('button[data-color]');
      if (!b) return;
      elegido = b.dataset.color;
      document.querySelectorAll('#colores button').forEach(x => x.setAttribute('aria-checked', String(x === b)));
      pintarVista();
    });
    document.getElementById('nombre-empresa').addEventListener('input', pintarVista);
    document.getElementById('form-marca').addEventListener('submit', async (e) => {
      e.preventDefault();
      const r = await apiFetch('/organizacion', { method: 'POST', body: JSON.stringify({ nombre: document.getElementById('nombre-empresa').value.trim(), color: elegido }) });
      if (r.ok) { guardarEnSesion(r.empresa); mostrarToast('Marca actualizada.', 'exito'); } else avisar(r);
    });
    document.getElementById('archivo-logo').addEventListener('change', async (e) => {
      const archivo = e.target.files[0];
      e.target.value = '';
      if (!archivo) return;
      if (archivo.size > 1024 * 1024) { mostrarToast('El logo no puede superar 1 MB.', 'error'); return; }
      const datos = new FormData();
      datos.append('logo', archivo);
      const r = await apiFetch('/organizacion/logo', { method: 'POST', body: datos });
      if (r.ok) { guardarEnSesion(r.empresa); mostrarToast('Logo actualizado.', 'exito'); } else avisar(r);
    });
    document.getElementById('btn-quitar-logo').addEventListener('click', async () => {
      if (!(await confirmar('Quitar el logo', 'El menú volverá a mostrar las iniciales de la consultora.', 'Quitar', true))) return;
      const r = await apiFetch('/organizacion/logo', { method: 'DELETE' });
      if (r.ok) { guardarEnSesion({ ...empresa, logo: null }); mostrarToast('Logo eliminado.', 'exito'); } else avisar(r);
    });

    // ================= Datos de la empresa =================
    const CAMPOS = ['razon_social', 'ruc', 'direccion', 'telefono', 'email_contacto', 'pie_documento'];
    async function cargarDatos() {
      const d = await apiFetch('/organizacion/datos');
      if (!d.datos) { document.getElementById('form-datos').hidden = true; mostrarToast(d.mensaje || 'No disponible.', 'error'); return; }
      CAMPOS.forEach(c => { document.getElementById('d-' + c).value = d.datos[c] || ''; });
    }
    document.getElementById('form-datos').addEventListener('submit', async (e) => {
      e.preventDefault();
      const cuerpo = {};
      CAMPOS.forEach(c => { cuerpo[c] = document.getElementById('d-' + c).value.trim(); });
      avisar(await apiFetch('/organizacion/datos', { method: 'POST', body: JSON.stringify(cuerpo) }), 'Datos guardados.');
    });

    // ================= Políticas =================
    async function cargarPoliticas() {
      const [p, eq] = await Promise.all([apiFetch('/organizacion/politica'), apiFetch('/organizacion/equipo')]);
      if (p.mensaje && p.ok === false) { document.getElementById('form-politica').hidden = true; mostrarToast(p.mensaje, 'error'); return; }
      const casilla = document.getElementById('p-2fa');
      casilla.checked = !!p.exigir_2fa;
      casilla.disabled = !p.mi_2fa && !p.exigir_2fa;
      document.getElementById('p-2fa-aviso').hidden = p.mi_2fa || p.exigir_2fa;
      document.getElementById('p-sesion').innerHTML = '<option value="">Valor general (120 min)</option>'
        + p.opciones_sesion.map(m => `<option value="${m}">${m} minutos</option>`).join('');
      document.getElementById('p-sesion').value = p.sesion_minutos || '';
      document.getElementById('p-aviso').innerHTML = '<option value="">Sin definir (cada persona elige)</option>'
        + p.opciones_aviso.map(d => `<option value="${d}">${d} días antes</option>`).join('');
      document.getElementById('p-aviso').value = p.aviso_defecto || '';
      const filas = eq.equipo || [];
      document.getElementById('tabla-seguridad').innerHTML = filas.map(f => `
        <tr><td data-label="Persona" style="padding-left:22px;"><b>${esc(f.nombre)}</b>${f.titular ? ' <span class="status status-info">Titular</span>' : ''}<br><small style="color:var(--text-faint);">${esc(f.email)}</small></td>
          <td data-label="Rol">${esc(ROL_TEXTO[f.rol] || f.rol)}</td>
          <td data-label="Dos pasos"><span class="${f.dos_pasos ? 'status status-ok' : 'status status-warn'}">${f.dos_pasos ? 'Activos' : 'Sin activar'}</span></td>
          <td data-label="Último acceso">${esc(f.ultimo_acceso || 'Sin registro')}</td>
          <td data-label="Estado">${f.activo ? '' : '<span class="status status-bad">Desactivado</span>'}</td></tr>`).join('')
        || '<tr><td colspan="5" class="sin-etiqueta" data-label="" style="padding:20px; text-align:center;">Sin personas.</td></tr>';
    }
    document.getElementById('form-politica').addEventListener('submit', async (e) => {
      e.preventDefault();
      const aviso = document.getElementById('p-aviso').value;
      const cuerpo = {
        exigir_2fa: document.getElementById('p-2fa').checked,
        sesion_minutos: document.getElementById('p-sesion').value ? Number(document.getElementById('p-sesion').value) : null,
        aviso_defecto: aviso ? Number(aviso) : null,
        aplicar_aviso: document.getElementById('p-aplicar').checked && !!aviso,
      };
      const r = await apiFetch('/organizacion/politica', { method: 'POST', body: JSON.stringify(cuerpo) });
      avisar(r, 'Política guardada.');
      if (r.ok) { document.getElementById('p-aplicar').checked = false; cargarPoliticas(); }
    });
    document.getElementById('btn-cerrar-equipo').addEventListener('click', async () => {
      const datos = await pedirClave({ titulo: 'Cerrar las sesiones del equipo',
        texto: 'Toda su consultora tendrá que iniciar sesión otra vez. La suya seguirá abierta. Confirme con su contraseña.', boton: 'Cerrar sesiones', peligro: true });
      if (!datos) return;
      avisar(await apiFetch('/organizacion/cerrar-sesiones', { method: 'POST', body: JSON.stringify(datos) }));
    });

    // ================= Plan y facturación (cobro SIMULADO) =================
    const dinero = (c) => 'US$ ' + (c / 100).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    const ESTADO_PLAN = {
      prueba: ['Prueba gratuita', 'status-info'], activa: ['Activa', 'status-ok'], gracia: ['Pago pendiente', 'status-warn'],
      suspendida: ['Solo lectura', 'status-bad'], cancelada: ['No se renovará', 'status-warn'], cortesia: ['Cuenta de cortesía', 'status-ok'],
    };
    const ETIQUETA_USO = { personas: 'Personas del equipo', expedientes_activos: 'Expedientes activos', almacenamiento: 'Almacenamiento' };
    let datosPlan = null;
    let cicloElegido = 'mensual';
    let facturasCargadas = [];
    let empresaFactura = {};

    function medidor(que, usado, tope) {
      const etiqueta = ETIQUETA_USO[que];
      const texto = que === 'almacenamiento' ? `${tamano(usado)} de ${tope ? tamano(tope) : 'sin tope'}` : `${num(usado)} de ${tope === null ? 'sin tope' : num(tope)}`;
      const pct = tope ? Math.min(100, Math.round(usado * 100 / tope)) : 0;
      const nivel = tope && usado >= tope ? 'lleno' : tope && usado >= tope * 0.8 ? 'cerca' : 'bien';
      return `<div class="uso-medidor uso-medidor-${nivel}"><div class="uso-medidor-fila"><span>${esc(etiqueta)}</span><b>${esc(texto)}</b></div>
        <div class="uso-medidor-barra" role="progressbar" aria-label="${esc(etiqueta)}" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pct}"><span style="width:${tope ? Math.max(pct, usado ? 3 : 0) : 0}%"></span></div>
        ${nivel === 'lleno' ? '<small>Llegó al límite: no puede crear más, pero todo lo cargado sigue disponible.</small>' : nivel === 'cerca' ? '<small>Está cerca del límite de su plan.</small>' : ''}</div>`;
    }

    function pintarPlanActual(d) {
      const s = d.suscripcion;
      const [etiqueta, clase] = ESTADO_PLAN[s.estado] || [s.estado, 'status-info'];
      const nombre = esc(s.plan_nombre) + (s.estado === 'cortesia' ? '' : ` · ${s.ciclo === 'anual' ? 'anual' : 'mensual'}`);
      let detalle = '';
      if (s.estado === 'prueba') detalle = `Le ${palabra(s.dias_restantes, 'queda', 'quedan')} <b>${num(s.dias_restantes)} ${palabra(s.dias_restantes, 'día', 'días')}</b> de prueba con el plan Profesional completo, sin tarjeta. Termina el ${esc(s.periodo_fin)}.`;
      else if (s.estado === 'activa') detalle = `Periodo actual: ${esc(s.periodo_inicio)} al ${esc(s.periodo_fin)}.` + (s.proximo_cargo ? ` Próximo cobro el ${esc(s.proximo_cargo.fecha)}: <b>${dinero(s.proximo_cargo.total_centavos)}</b> (con ITBMS).` : '');
      else if (s.estado === 'gracia') detalle = `No se pudo cobrar la renovación. Corrija la tarjeta: le ${palabra(s.dias_restantes, 'queda', 'quedan')} <b>${num(s.dias_restantes)} ${palabra(s.dias_restantes, 'día', 'días')}</b> antes de pasar a solo lectura. Se reintenta cada día.`;
      else if (s.estado === 'suspendida') detalle = 'Su consultora está en <b>solo lectura</b>: puede consultar y descargar todo, pero no crear ni cambiar nada. Sus datos están intactos. Elija un plan para reactivarla.';
      else if (s.estado === 'cancelada') detalle = `No se renovará. Sigue vigente hasta el <b>${esc(s.periodo_fin)}</b>; después queda en solo lectura. Sus datos se conservan siempre.`;
      else if (s.estado === 'cortesia') detalle = 'Su consultora tiene una cuenta de cortesía de la plataforma: no paga ni tiene límites.';
      if (s.plan_proximo) detalle += `<br>Cambio programado: pasará al plan <b>${esc(nombrePlan(s.plan_proximo, d))}</b> el ${esc(s.periodo_fin)}.`;
      let acciones = '';
      if (d.es_titular) {
        if (s.estado === 'gracia') acciones += '<button type="button" class="btn btn-brass" data-plan-accion="reintentar">Pagar ahora</button>';
        if (s.estado === 'cancelada') acciones += '<button type="button" class="btn btn-brass" data-plan-accion="reactivar">Reactivar la suscripción</button>';
        if (['prueba', 'activa', 'gracia'].includes(s.estado)) acciones += '<button type="button" class="btn btn-ghost" data-plan-accion="cancelar">Cancelar la renovación</button>';
      }
      document.getElementById('plan-actual').innerHTML = `
        <div class="plan-resumen"><div><span class="eyebrow-mini">Su plan</span><h3>${nombre}</h3></div><span class="status ${clase}">${esc(etiqueta)}</span></div>
        <p class="plan-detalle">${detalle}</p>${acciones ? `<div class="acciones" style="justify-content:flex-start; margin-top:12px;">${acciones}</div>` : ''}
        ${d.es_titular ? '' : '<p class="panel-note" style="margin-top:10px;">Solo el titular de la cuenta puede cambiar el plan, la tarjeta o cancelar.</p>'}`;
      document.getElementById('plan-uso').innerHTML = ['personas', 'expedientes_activos', 'almacenamiento']
        .map(k => medidor(k, s.uso[k], s.limites[k])).join('');
    }

    function precioDe(p) {
      return cicloElegido === 'anual'
        ? { grande: dinero(p.centavos_anual), unidad: '/año', nota: `Equivale a ${dinero(Math.round(p.centavos_anual / 12))} al mes` }
        : { grande: dinero(p.centavos_mes), unidad: '/mes', nota: 'Facturado cada mes' };
    }

    function pintarPlanes(d) {
      const s = d.suscripcion;
      const puedeElegir = d.es_titular && s.estado !== 'cortesia';
      document.getElementById('plan-tarjetas').innerHTML = d.catalogo.map(p => {
        const pr = precioDe(p);
        const actual = ['activa', 'gracia'].includes(s.estado) && s.plan === p.clave && s.ciclo === cicloElegido;
        const programado = s.plan_proximo === p.clave && (s.ciclo_proximo || s.ciclo) === cicloElegido;
        let boton;
        if (!puedeElegir) boton = `<button type="button" class="btn btn-ghost" disabled>${s.estado === 'cortesia' ? 'No necesita plan' : 'Solo el titular'}</button>`;
        else if (actual) boton = '<button type="button" class="btn btn-ghost" disabled>Su plan actual</button>';
        else if (programado) boton = '<button type="button" class="btn btn-ghost" disabled>Programado</button>';
        else if (['activa', 'gracia'].includes(s.estado)) boton = `<button type="button" class="btn btn-brass" data-plan-elegir="${esc(p.clave)}">Cambiar a ${esc(p.nombre)}</button>`;
        else if (s.estado === 'cancelada') boton = '<button type="button" class="btn btn-ghost" disabled>Reactive primero</button>';
        else boton = `<button type="button" class="btn btn-brass" data-plan-elegir="${esc(p.clave)}">Elegir ${esc(p.nombre)}</button>`;
        const lim = [`Hasta ${num(p.personas)} personas en el equipo`,
          p.expedientes_activos === null ? 'Expedientes activos sin tope práctico' : `Hasta ${num(p.expedientes_activos)} expedientes activos`,
          `${tamano(p.almacenamiento)} de almacenamiento`].concat(p.extras.map(e => e.texto));
        return `<article class="plan${p.clave === 'profesional' ? ' destacado' : ''}${actual ? ' es-actual' : ''}">
          ${p.clave === 'profesional' ? '<span class="plan-etiqueta">Más elegido</span>' : ''}
          <h3>${esc(p.nombre)}</h3>
          <p class="plan-precio"><b>${esc(pr.grande)}</b><span>${pr.unidad}</span></p>
          <p class="plan-nota">${esc(pr.nota)}</p>
          <ul>${lim.map(t => `<li>${esc(t)}</li>`).join('')}</ul>${boton}</article>`;
      }).join('');
    }

    function pintarPago(d) {
      const s = d.suscripcion;
      const t = s.tarjeta;
      const formulario = document.getElementById('form-tarjeta');
      const bloqueado = !d.es_titular || s.estado === 'cortesia';
      document.getElementById('plan-tarjeta-guardada').innerHTML = t
        ? `<div class="tarjeta-guardada"><span class="marca-tarjeta">${esc((t.marca || 'tarjeta').toUpperCase())}</span><div><b>Terminada en ${esc(t.ultimos4)}</b><small>Vence ${esc(t.vence)}</small></div>
           ${!bloqueado && !['activa', 'gracia'].includes(s.estado) ? '<button type="button" class="btn btn-ghost" data-plan-accion="quitar-tarjeta">Quitar</button>' : ''}</div>
           <p class="panel-note">${['activa', 'gracia'].includes(s.estado) ? 'La renovación se cobra sola con esta tarjeta. Para cambiarla, guarde otra abajo.' : 'Se cobrará con esta tarjeta cuando elija un plan.'}</p>`
        : `<p class="panel-note">Todavía no hay una tarjeta. ${bloqueado ? '' : 'Guarde una para suscribirse.'}</p>`;
      formulario.hidden = bloqueado;
      document.getElementById('tj-guardar').textContent = t ? 'Reemplazar la tarjeta' : 'Guardar tarjeta';
      document.getElementById('plan-prueba').innerHTML = d.tarjetas_de_prueba.map(c =>
        `<li><code>${esc(c.numero)}</code> <span>${esc(c.resultado)}</span> <button type="button" class="btn btn-ghost" data-usar-tarjeta="${esc(c.numero)}">Usar</button></li>`).join('');
      const cu = s.cupon;
      document.getElementById('plan-cupon').innerHTML = cu
        ? `<div class="aviso-unico" style="margin-top:12px;">Cupón <b>${esc(cu.codigo)}</b>: ${num(cu.porcentaje)} % de descuento, ${num(cu.meses)} ${palabra(cu.meses, 'mes restante', 'meses restantes')}.</div>` : '';
      document.getElementById('form-cupon').hidden = bloqueado || !!cu;
    }

    function pintarFacturas() {
      document.getElementById('tabla-facturas').innerHTML = facturasCargadas.map(f => {
        const ok = f.estado === 'pagada';
        return `<tr><td data-label="Número" style="padding-left:22px;"><code>${esc(f.numero)}</code></td><td data-label="Fecha">${esc(f.fecha)}</td>
          <td data-label="Concepto">${esc(f.concepto)}${ok ? '' : `<br><small style="color:var(--status-bad);">${esc(f.motivo || 'Cobro rechazado')}</small>`}</td>
          <td data-label="Total">${dinero(f.total_centavos)}</td>
          <td data-label="Estado"><span class="status ${ok ? 'status-ok' : 'status-bad'}">${ok ? 'Pagada' : 'Rechazada'}</span></td>
          <td data-label="" class="sin-etiqueta">${ok ? `<button type="button" class="btn btn-ghost" data-factura="${esc(f.numero)}">PDF</button>` : ''}</td></tr>`;
      }).join('') || '<tr><td colspan="6" class="sin-etiqueta" data-label="" style="padding:20px; text-align:center;">Todavía no hay facturas.</td></tr>';
    }

    function nombrePlan(clave, d) { return (d || datosPlan).catalogo.find(p => p.clave === clave).nombre; }

    async function cargarPlan() {
      const [d, f] = await Promise.all([apiFetch('/plan'), apiFetch('/plan/facturas')]);
      if (!d.suscripcion) { document.getElementById('plan-actual').innerHTML = '<p class="panel-note">No se pudo cargar su plan.</p>'; return; }
      datosPlan = d;
      facturasCargadas = f.facturas || [];
      empresaFactura = f.empresa || {};
      pintarPlanActual(d); pintarPlanes(d); pintarPago(d); pintarFacturas();
      if (typeof pintarAvisoPlan === 'function') pintarAvisoPlan();
    }

    document.getElementById('plan-ciclo').addEventListener('click', (e) => {
      const b = e.target.closest('button[data-ciclo]');
      if (!b || !datosPlan) return;
      cicloElegido = b.dataset.ciclo;
      document.querySelectorAll('#plan-ciclo button').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
      pintarPlanes(datosPlan);
    });

    document.getElementById('sec-plan').addEventListener('click', async (e) => {
      const el = e.target.closest('button');
      if (!el || !datosPlan) return;
      const s = datosPlan.suscripcion;
      if (el.dataset.usarTarjeta) {
        document.getElementById('tj-numero').value = el.dataset.usarTarjeta;
        document.getElementById('tj-mes').value = '12';
        document.getElementById('tj-anio').value = String(new Date().getFullYear() + 6);
        document.getElementById('tj-cvc').value = '123';
        document.getElementById('tj-numero').scrollIntoView({ block: 'center', behavior: 'smooth' });
      } else if (el.dataset.planElegir) {
        const clave = el.dataset.planElegir;
        const cambia = ['activa', 'gracia'].includes(s.estado);
        if (!s.tarjeta) { mostrarToast('Primero guarde una tarjeta (puede usar una de prueba).', 'error'); document.getElementById('tj-numero').focus(); return; }
        const ok = await confirmar(cambia ? `Cambiar al plan ${nombrePlan(clave)}` : `Elegir el plan ${nombrePlan(clave)}`,
          `${cambia ? 'Si sube de plan, se cobra ahora y se descuenta lo que le quedaba del anterior. Si baja, el cambio entra al renovar.' : 'Se cobrará ahora y su periodo empieza hoy.'} Tarjeta terminada en ${s.tarjeta.ultimos4}. Modo demostración: no es un cobro real.`,
          cambia ? 'Cambiar de plan' : 'Pagar y suscribirme');
        if (!ok) return;
        const r = await apiFetch(cambia ? '/plan/cambiar' : '/plan/suscribirse', { method: 'POST', body: JSON.stringify({ plan: clave, ciclo: cicloElegido }) });
        avisar(r); cargarPlan();
      } else if (el.dataset.planAccion === 'cancelar') {
        if (!await confirmar('Cancelar la renovación', 'No se volverá a cobrar. Su plan sigue vigente hasta el final del periodo pagado y sus datos se conservan siempre. Puede reactivarla cuando quiera.', 'Cancelar la renovación', true)) return;
        avisar(await apiFetch('/plan/cancelar', { method: 'POST', body: '{}' })); cargarPlan();
      } else if (el.dataset.planAccion === 'reactivar') {
        avisar(await apiFetch('/plan/reactivar', { method: 'POST', body: '{}' })); cargarPlan();
      } else if (el.dataset.planAccion === 'reintentar') {
        avisar(await apiFetch('/plan/reintentar', { method: 'POST', body: '{}' })); cargarPlan();
      } else if (el.dataset.planAccion === 'quitar-tarjeta') {
        if (!await confirmar('Quitar la tarjeta', 'Se elimina la tarjeta guardada.', 'Quitar', true)) return;
        avisar(await apiFetch('/plan/tarjeta', { method: 'DELETE' })); cargarPlan();
      } else if (el.dataset.factura) {
        descargarFactura(el.dataset.factura);
      }
    });

    document.getElementById('form-tarjeta').addEventListener('submit', async (e) => {
      e.preventDefault();
      const msg = document.getElementById('tj-msg');
      const cuerpo = { numero: document.getElementById('tj-numero').value, mes: document.getElementById('tj-mes').value,
        anio: document.getElementById('tj-anio').value, cvc: document.getElementById('tj-cvc').value };
      const r = await apiFetch('/plan/tarjeta', { method: 'POST', body: JSON.stringify(cuerpo) });
      if (!r.ok) { msg.className = 'doc-msg show error'; msg.textContent = r.mensaje || 'No se pudo guardar la tarjeta.'; return; }
      msg.className = 'doc-msg'; msg.textContent = '';
      document.getElementById('form-tarjeta').reset();  // el número y el CVC no se quedan en la pantalla
      avisar(r); cargarPlan();
    });

    document.getElementById('form-cupon').addEventListener('submit', async (e) => {
      e.preventDefault();
      const r = await apiFetch('/plan/cupon', { method: 'POST', body: JSON.stringify({ codigo: document.getElementById('cp-codigo').value }) });
      avisar(r);
      if (r.ok) { document.getElementById('form-cupon').reset(); cargarPlan(); }
    });

    document.getElementById('ir-a-plan').addEventListener('click', (e) => { e.preventDefault(); abrirPestana('plan'); });

    function descargarFactura(numero) {
      const f = facturasCargadas.find(x => x.numero === numero);
      if (!f || !window.jspdf) { mostrarToast('No se pudo generar el PDF.', 'error'); return; }
      const { jsPDF } = window.jspdf;
      const doc = new jsPDF();
      doc.setFont('helvetica', 'bold'); doc.setFontSize(18); doc.text('Apto - Factura de demostración', 20, 24);
      doc.setFontSize(10); doc.setFont('helvetica', 'normal');
      doc.text('Documento simulado: ningún cobro es real y no tiene validez fiscal.', 20, 31);
      doc.setFontSize(12);
      doc.text('Número: ' + f.numero, 20, 46); doc.text('Fecha: ' + f.fecha, 20, 54);
      doc.text('Cliente: ' + (empresaFactura.razon_social || empresaFactura.nombre || ''), 20, 62);
      if (empresaFactura.ruc) doc.text('RUC: ' + empresaFactura.ruc, 20, 70);
      doc.setFont('helvetica', 'bold'); doc.text('Concepto', 20, 88); doc.text('Importe', 160, 88);
      doc.setFont('helvetica', 'normal');
      doc.text(doc.splitTextToSize(f.concepto.replace(/[−—]/g, '-'), 125), 20, 97);
      doc.text(dinero(f.subtotal_centavos), 160, 97);
      let y = 125;
      if (f.descuento_centavos) { doc.text('Descuentos', 20, y); doc.text('-' + dinero(f.descuento_centavos), 160, y); y += 9; }
      doc.text('ITBMS (7 %)', 20, y); doc.text(dinero(f.itbms_centavos), 160, y); y += 12;
      doc.setFont('helvetica', 'bold'); doc.text('Total', 20, y); doc.text(dinero(f.total_centavos), 160, y); y += 14;
      doc.setFont('helvetica', 'normal');
      doc.text('Periodo: ' + (f.periodo_inicio || '') + ' al ' + (f.periodo_fin || ''), 20, y);
      if (f.tarjeta_ultimos4) doc.text('Pagado con la tarjeta terminada en ' + f.tarjeta_ultimos4 + ' (simulada).', 20, y + 8);
      doc.save(f.numero + '.pdf');
    }

    // ================= Uso =================
    async function cargarUso() {
      const d = await apiFetch('/organizacion/uso');
      const p = d.personas || {};
      const tarjeta = (titulo, valor, sub) => `<div class="stat"><div class="top"><span class="lbl">${esc(titulo)}</span></div><div class="num">${esc(valor)}</div><div class="kpi-sub">${sub}</div></div>`;
      const equipo = (p.jefe ? p.jefe.activos : 0) + (p.consultor ? p.consultor.activos : 0);
      document.getElementById('uso-tarjetas').innerHTML =
        tarjeta('Equipo activo', num(equipo), `${num(p.jefe ? p.jefe.activos : 0)} ${palabra(p.jefe ? p.jefe.activos : 0, 'director', 'directores')} y ${num(p.consultor ? p.consultor.activos : 0)} ${palabra(p.consultor ? p.consultor.activos : 0, 'consultor', 'consultores')}`)
        + tarjeta('Clientes con acceso', num(p.promotor ? p.promotor.total : 0), 'cuentas de cliente')
        + tarjeta('Expedientes', num(d.expedientes.total), `${num(d.expedientes.en_tramite)} en trámite`)
        + tarjeta('Documentos', num(d.documentos.recibidos), `${num(d.documentos.versiones)} ${palabra(d.documentos.versiones, 'versión guardada', 'versiones guardadas')}`)
        + tarjeta('Almacenamiento', tamano(d.documentos.bytes), 'ocupado por los documentos')
        + tarjeta('Comentarios internos', num(d.comentarios), `${num(d.invitaciones_pendientes)} ${palabra(d.invitaciones_pendientes, 'invitación pendiente', 'invitaciones pendientes')}`);
    }

    // ================= Mis datos (exportar) =================
    async function descargar(url, mensajeOk) {
      const boton = document.activeElement;
      try {
        const r = await fetch(url, { credentials: 'same-origin', headers: cabecerasApi() });
        if (!r.ok) { const d = await r.json().catch(() => ({})); mostrarToast(d.mensaje || 'No se pudo generar el archivo.', 'error'); return; }
        const blob = await r.blob();
        const nombre = (r.headers.get('Content-Disposition') || '').match(/filename="?([^";]+)"?/);
        const a = document.createElement('a');
        a.href = URL.createObjectURL(blob);
        a.download = nombre ? nombre[1] : 'descarga';
        a.click();
        URL.revokeObjectURL(a.href);
        mostrarToast(mensajeOk, 'exito');
      } finally { if (boton && boton.blur) boton.blur(); }
    }
    document.getElementById('btn-exportar').addEventListener('click', () => descargar('/organizacion/exportar', 'Exportación lista.'));
    document.getElementById('btn-exportar-csv').addEventListener('click', () => descargar('/organizacion/auditoria.csv', 'Registro descargado.'));

    // ================= Accesos =================
    let paginaAccesos = 1;
    async function cargarAccesos() {
      const tipo = document.getElementById('a-tipo').value;
      const d = await apiFetch(`/organizacion/auditoria?pagina=${paginaAccesos}` + (tipo ? `&tipo=${encodeURIComponent(tipo)}` : ''));
      const sel = document.getElementById('a-tipo');
      if (sel.options.length <= 1) {
        sel.innerHTML = '<option value="">Todos los eventos</option>' + d.tipos.map(t => `<option value="${esc(t.clave)}">${esc(t.texto)}</option>`).join('');
        sel.value = tipo;
      }
      const marcaFallo = (t) => t === 'acceso_fallido' ? 'status status-bad' : t === 'acceso' ? 'status status-neutral' : 'status status-info';
      document.getElementById('tabla-accesos').innerHTML = d.eventos.length ? d.eventos.map(ev => `
        <tr><td data-label="Fecha" style="padding-left:22px; white-space:nowrap; font-family:var(--mono); font-size:12.5px;">${esc(ev.fecha)}</td>
          <td data-label="Evento"><span class="${marcaFallo(ev.tipo)}">${esc(ev.texto)}</span></td>
          <td data-label="Persona">${esc(ev.quien)}</td><td data-label="Detalle">${esc(ev.detalle || '')}</td>
          <td data-label="IP" style="font-family:var(--mono); font-size:12.5px;">${esc(ev.ip || '')}</td></tr>`).join('')
        : '<tr><td colspan="5" class="sin-etiqueta" data-label="" style="padding:22px; text-align:center; color:var(--text-faint);">Sin eventos.</td></tr>';
      const pg = d.paginacion;
      document.getElementById('a-pie').textContent = `Página ${pg.pagina} de ${pg.paginas} · ${num(pg.total)} ${palabra(pg.total, 'evento', 'eventos')}`;
      document.getElementById('a-ant').disabled = pg.pagina <= 1;
      document.getElementById('a-sig').disabled = pg.pagina >= pg.paginas;
    }
    document.getElementById('a-tipo').addEventListener('change', () => { paginaAccesos = 1; cargarAccesos(); });
    document.getElementById('a-ant').addEventListener('click', () => { paginaAccesos = Math.max(1, paginaAccesos - 1); cargarAccesos(); });
    document.getElementById('a-sig').addEventListener('click', () => { paginaAccesos += 1; cargarAccesos(); });

    // ================= Titularidad =================
    let datosTitular = null;
    async function cargarTitularidad() {
      const d = await apiFetch('/organizacion/directores');
      datosTitular = d;
      document.getElementById('t-nota').textContent = d.soy_titular
        ? 'Usted es el titular de la cuenta: puede invitar a otros directores, cambiar roles y transferir la titularidad.'
        : 'Solo el titular de la cuenta puede invitar a otros directores, cambiar roles o transferir la titularidad.';
      document.getElementById('t-directores').innerHTML = d.directores.map(p => `
        <li><span><b>${esc(p.nombre)}</b> ${p.titular ? '<span class="status status-info">Titular</span>' : ''}${p.activo ? '' : ' <span class="status status-bad">Desactivado</span>'}<small>${esc(p.email)}</small></span>
          <span class="acciones">${d.soy_titular && !p.titular ? `
            <button type="button" class="btn btn-ghost" data-titular="${p.id}" data-nombre="${esc(p.nombre)}">Hacer titular</button>
            <button type="button" class="btn btn-ghost" data-bajar="${p.id}" data-nombre="${esc(p.nombre)}">Pasar a consultor</button>` : ''}</span></li>`).join('');
      document.getElementById('t-candidatos').innerHTML = d.candidatos.length ? d.candidatos.map(p => `
        <li><span><b>${esc(p.nombre)}</b><small>${esc(p.email)}</small></span>
          <span class="acciones">${d.soy_titular ? `<button type="button" class="btn btn-ghost" data-subir="${p.id}" data-nombre="${esc(p.nombre)}">Ascender a director</button>` : ''}</span></li>`).join('')
        : '<li><span class="panel-note" style="margin:0;">No hay consultores activos.</span></li>';
      document.getElementById('t-invitar').hidden = !d.soy_titular;
    }
    document.getElementById('sec-titularidad').addEventListener('click', async (e) => {
      const b = e.target.closest('button');
      if (!b) return;
      if (b.dataset.subir || b.dataset.bajar) {
        const id = b.dataset.subir || b.dataset.bajar;
        const sube = !!b.dataset.subir;
        if (!(await confirmar(sube ? 'Ascender a director de proyectos' : 'Pasar a consultor',
          sube ? `${b.dataset.nombre} podrá ver todos los expedientes y gestionar el equipo. Tendrá que volver a iniciar sesión.`
               : `${b.dataset.nombre} dejará de gestionar el equipo y solo verá sus expedientes. Tendrá que volver a iniciar sesión.`,
          sube ? 'Ascender' : 'Pasar a consultor', !sube))) return;
        avisar(await apiFetch(`/organizacion/directores/${id}/rol`, { method: 'POST', body: JSON.stringify({ rol: sube ? 'jefe' : 'consultor' }) }));
        cargarTitularidad();
      } else if (b.dataset.titular) {
        const datos = await pedirClave({ titulo: 'Transferir la titularidad',
          texto: `${b.dataset.nombre} pasará a ser el titular de la cuenta y usted dejará de serlo. Confirme con su contraseña.`, boton: 'Transferir', peligro: true });
        if (!datos) return;
        const r = await apiFetch('/organizacion/titular', { method: 'POST', body: JSON.stringify({ usuario_id: Number(b.dataset.titular), ...datos }) });
        avisar(r);
        cargarTitularidad();
      }
    });
    document.getElementById('t-form-invitar').addEventListener('submit', async (e) => {
      e.preventDefault();
      const correo = document.getElementById('t-correo').value.trim();
      const r = await apiFetch('/invitaciones', { method: 'POST', body: JSON.stringify(correo ? { rol: 'jefe', email: correo } : { rol: 'jefe' }) });
      if (!r.ok) { avisar(r); return; }
      document.getElementById('t-enlace').innerHTML = `<div class="aviso-unico" style="margin-top:12px;">Copie el enlace ahora: no se vuelve a mostrar. Vence el ${esc(r.expira)}.</div>
        <div class="enlace-unico"><input type="text" readonly id="t-enlace-campo" value="${esc(r.enlace)}" aria-label="Enlace de invitación del director"><button type="button" class="btn btn-brass" id="t-copiar">Copiar enlace</button></div>`;
      document.getElementById('t-enlace-campo').select();
      document.getElementById('t-copiar').addEventListener('click', () => copiarTexto(r.enlace, 'Enlace copiado.'));
      document.getElementById('t-form-invitar').reset();
    });

    const inicial = window.location.hash.replace('#', '');
    abrirPestana(pestanas.includes(inicial) ? inicial : 'marca');
  }
}
