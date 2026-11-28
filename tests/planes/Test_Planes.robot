*** Settings ***
Documentation     Planes y cobro SIMULADO: prueba de 14 dias, tarjeta (nunca se guarda el numero), suscripcion,
...               cupon, cambio de plan con prorrateo, limites blandos, cobro rechazado, gracia y solo lectura.
...               Ningun cobro es real. El paso del tiempo se simula con el endpoint de la administracion.
Library           RequestsLibrary
Library           Collections
Library           ../plataforma/ayudas.py
Library           ayudas_planes.py
Resource          ../recursos/sesion.resource
Suite Setup       Preparar La Suite

*** Variables ***
${BASE_URL}       http://localhost:5000
${CLAVE}          Clave12345
${SUFIJO}         ${EMPTY}
${VISA}           4242424242424242
${RECHAZADA}      4000000000000002
${SIN_FONDOS}     4000000000009995

*** Test Cases ***
# ---------------------------------------------------------------- Punto de partida
01 - Una consultora nueva empieza con 14 dias del plan Profesional sin pedir tarjeta
    ${a}=    Crear Consultora    a
    ${r}=    GET On Session    a    /plan
    ${s}=    Set Variable    ${r.json()['suscripcion']}
    Should Be Equal    ${s['estado']}    prueba
    Should Be Equal    ${s['plan']}    profesional
    Should Be True    13 <= ${s['dias_restantes']} <= 14
    Should Not Be True    ${s['solo_lectura']}
    Should Be Equal    ${s['tarjeta']}    ${None}
    Should Contain    ${r.json()['aviso_demo']}    ningún cobro es real

02 - El catalogo trae los tres planes con sus precios y limites
    ${r}=    GET On Session    a    /plan
    ${precios}=    Evaluate    [(p['clave'], p['centavos_mes'], p['centavos_anual']) for p in $r.json()['catalogo']]
    Should Be Equal    ${precios}[0]    ${{('inicio', 4900, 49000)}}
    Should Be Equal    ${precios}[1]    ${{('profesional', 9900, 99000)}}
    Should Be Equal    ${precios}[2]    ${{('empresa', 19900, 199000)}}
    ${lim}=    Evaluate    [(p['personas'], p['expedientes_activos']) for p in $r.json()['catalogo']]
    Should Be Equal    ${lim}[0]    ${{(3, 15)}}
    Should Be Equal    ${lim}[1]    ${{(10, 60)}}
    Should Be Equal    ${lim}[2]    ${{(25, None)}}

03 - Las consultoras anteriores a los planes quedan en cortesia, sin limites de golpe
    Iniciar Sesion Como Jefe    semilla
    ${r}=    GET On Session    semilla    /plan
    Should Be Equal    ${r.json()['suscripcion']['estado']}    cortesia
    Should Not Be True    ${r.json()['suscripcion']['solo_lectura']}
    ${r}=    POST On Session    semilla    /plan/suscribirse    json=${{ {'plan': 'inicio', 'ciclo': 'mensual'} }}    expected_status=any
    Status Should Be    409    ${r}

04 - Solo el director ve el plan: consultores, clientes y la administracion reciben 403
    Iniciar Sesion Como Consultor    consultor
    ${r}=    GET On Session    consultor    /plan    expected_status=any
    Status Should Be    403    ${r}
    Iniciar Sesion Como Promotor    promotor
    ${r}=    GET On Session    promotor    /plan    expected_status=any
    Status Should Be    403    ${r}
    Iniciar Sesion Como Administrador    admin
    ${r}=    GET On Session    admin    /plan    expected_status=any
    Status Should Be    403    ${r}
    Create Session    anonimo    ${BASE_URL}
    ${r}=    GET On Session    anonimo    /plan    expected_status=any
    Status Should Be    401    ${r}

05 - /sesion lleva el resumen del plan para el aviso de arriba
    ${r}=    GET On Session    a    /sesion
    Should Be Equal    ${r.json()['suscripcion']['estado']}    prueba
    Should Be Equal    ${r.json()['suscripcion']['plan_nombre']}    Profesional

# ---------------------------------------------------------------- Tarjeta
06 - Suscribirse sin tarjeta se rechaza
    ${r}=    POST On Session    a    /plan/suscribirse    json=${{ {'plan': 'inicio', 'ciclo': 'mensual'} }}    expected_status=any
    Status Should Be    400    ${r}

07 - Una tarjeta mal escrita o vencida no se acepta
    ${r}=    POST On Session    a    /plan/tarjeta    json=${T_MALA}    expected_status=any
    Status Should Be    400    ${r}
    ${vencida}=    Tarjeta    ${VISA}    anio=2020
    ${r}=    POST On Session    a    /plan/tarjeta    json=${vencida}    expected_status=any
    Status Should Be    400    ${r}
    ${cvc}=    Tarjeta    ${VISA}    cvc=12
    ${r}=    POST On Session    a    /plan/tarjeta    json=${cvc}    expected_status=any
    Status Should Be    400    ${r}

08 - La tarjeta se guarda sin el numero: solo marca y ultimos cuatro digitos
    ${r}=    POST On Session    a    /plan/tarjeta    json=${T_VISA}
    Should Be Equal    ${r.json()['tarjeta']['ultimos4']}    4242
    ${r}=    GET On Session    a    /plan
    ${t}=    Set Variable    ${r.json()['suscripcion']['tarjeta']}
    Should Be Equal    ${t['marca']}    visa
    Should Be Equal    ${t['ultimos4']}    4242
    ${texto}=    Convert To String    ${r.text}
    Should Not Contain    ${texto}    ${VISA}
    Should Not Contain    ${texto}    tok_

# ---------------------------------------------------------------- Cupon, suscripcion y factura
09 - El cupon de lanzamiento da 20% por 12 meses; no se repite ni se inventa
    ${r}=    POST On Session    a    /plan/cupon    json=${{ {'codigo': 'lanzamiento20'} }}
    Should Be Equal As Integers    ${r.json()['porcentaje']}    20
    Should Be Equal As Integers    ${r.json()['meses']}    12
    ${r}=    POST On Session    a    /plan/cupon    json=${{ {'codigo': 'LANZAMIENTO20'} }}    expected_status=any
    Status Should Be    409    ${r}
    ${r}=    POST On Session    a    /plan/cupon    json=${{ {'codigo': 'NOEXISTE'} }}    expected_status=any
    Status Should Be    404    ${r}

10 - Suscribirse cobra el plan con el descuento y el ITBMS, y genera su factura
    ${r}=    POST On Session    a    /plan/suscribirse    json=${{ {'plan': 'inicio', 'ciclo': 'mensual'} }}
    Should Be Equal As Integers    ${r.json()['total_centavos']}    4194
    ${r}=    GET On Session    a    /plan
    ${s}=    Set Variable    ${r.json()['suscripcion']}
    Should Be Equal    ${s['estado']}    activa
    Should Be Equal    ${s['plan']}    inicio
    Should Be Equal As Integers    ${s['cupon']['meses']}    11
    ${r}=    GET On Session    a    /plan/facturas
    ${f}=    Set Variable    ${r.json()['facturas'][0]}
    Should Match Regexp    ${f['numero']}    ^APTO-\\d{4}-\\d{6}$
    Should Be Equal As Integers    ${f['subtotal_centavos']}    4900
    Should Be Equal As Integers    ${f['descuento_centavos']}    980
    Should Be Equal As Integers    ${f['itbms_centavos']}    274
    Should Be Equal As Integers    ${f['total_centavos']}    4194
    Should Be Equal    ${f['estado']}    pagada

11 - Con el plan activo no se puede quitar la tarjeta ni suscribirse de nuevo
    ${r}=    DELETE On Session    a    /plan/tarjeta    expected_status=any
    Status Should Be    409    ${r}
    ${r}=    POST On Session    a    /plan/suscribirse    json=${{ {'plan': 'inicio', 'ciclo': 'mensual'} }}    expected_status=any
    Status Should Be    409    ${r}

12 - Subir de plan se cobra ya, descontando lo que sobraba del plan anterior
    ${r}=    POST On Session    a    /plan/cambiar    json=${{ {'plan': 'profesional', 'ciclo': 'mensual'} }}
    ${total}=    Set Variable    ${r.json()['total_centavos']}
    Should Be True    3150 <= ${total} <= 3300    el cobro fue ${total}
    ${r}=    GET On Session    a    /plan
    Should Be Equal    ${r.json()['suscripcion']['plan']}    profesional
    ${r}=    GET On Session    a    /plan/facturas
    Length Should Be    ${r.json()['facturas']}    2

13 - Bajar de plan solo si lo que usa cabe, y se aplica al renovar
    FOR    ${i}    IN RANGE    3
        ${c}=    Create Dictionary    nombre=Consultor ${i}    email=c${i}.${SUFIJO}@ejemplo.com
        POST On Session    a    /consultores    json=${c}
    END
    ${r}=    POST On Session    a    /plan/cambiar    json=${{ {'plan': 'inicio', 'ciclo': 'mensual'} }}    expected_status=any
    Status Should Be    409    ${r}
    Should Contain    ${r.json()['mensaje']}    personas
    ${r}=    GET On Session    a    /consultores
    ${id}=    Set Variable    ${r.json()['consultores'][0]['id']}
    POST On Session    a    /consultores/${id}/desactivar    json=${{ {} }}
    ${r}=    POST On Session    a    /plan/cambiar    json=${{ {'plan': 'inicio', 'ciclo': 'mensual'} }}
    Should Be True    ${r.json()['programado']}
    ${r}=    GET On Session    a    /plan
    Should Be Equal    ${r.json()['suscripcion']['plan']}    profesional
    Should Be Equal    ${r.json()['suscripcion']['plan_proximo']}    inicio
    ${r}=    POST On Session    a    /plan/cambiar    json=${{ {'plan': 'profesional', 'ciclo': 'mensual'} }}
    Should Not Be True    ${r.json()['programado']}
    ${r}=    GET On Session    a    /plan
    Should Be Equal    ${r.json()['suscripcion']['plan_proximo']}    ${None}

14 - La renovacion cobra sola y el cupon va gastando sus meses
    Iniciar Sesion Como Administrador    admin
    ${r}=    POST On Session    admin    /plataforma/suscripciones/${ID_A}/simular    json=${{ {'dias': 31} }}
    Should Contain    ${r.json()['hechos']}    renovada
    ${r}=    GET On Session    a    /plan
    Should Be Equal    ${r.json()['suscripcion']['estado']}    activa
    Should Be Equal As Integers    ${r.json()['suscripcion']['cupon']['meses']}    10
    ${r}=    GET On Session    a    /plan/facturas
    Length Should Be    ${r.json()['facturas']}    3

15 - Cancelar deja el plan vigente hasta el fin del periodo y se puede reactivar
    ${r}=    POST On Session    a    /plan/cancelar    json=${{ {} }}
    ${r}=    GET On Session    a    /plan
    Should Be Equal    ${r.json()['suscripcion']['estado']}    cancelada
    Should Not Be True    ${r.json()['suscripcion']['solo_lectura']}
    Should Be Equal    ${r.json()['suscripcion']['proximo_cargo']}    ${None}
    ${r}=    GET On Session    a    /expedientes
    Status Should Be    200    ${r}
    ${r}=    POST On Session    a    /plan/reactivar    json=${{ {} }}
    ${r}=    GET On Session    a    /plan
    Should Be Equal    ${r.json()['suscripcion']['estado']}    activa

# ---------------------------------------------------------------- Limites blandos
16 - El plan Inicio frena crear mas de 3 personas, pero no frena ver ni descargar
    ${b}=    Crear Consultora    b
    POST On Session    b    /plan/tarjeta    json=${T_VISA}
    POST On Session    b    /plan/suscribirse    json=${{ {'plan': 'inicio', 'ciclo': 'mensual'} }}
    FOR    ${i}    IN RANGE    2
        ${c}=    Create Dictionary    nombre=Persona ${i}    email=p${i}.${SUFIJO}@ejemplo.com
        POST On Session    b    /consultores    json=${c}
    END
    ${c}=    Create Dictionary    nombre=Persona de mas    email=extra.${SUFIJO}@ejemplo.com
    ${r}=    POST On Session    b    /consultores    json=${c}    expected_status=any
    Status Should Be    402    ${r}
    Should Contain    ${r.json()['mensaje']}    hasta 3 personas
    Should Be Equal    ${r.json()['plan_limite']}    personas
    ${r}=    POST On Session    b    /invitaciones    json=${{ {} }}    expected_status=any
    Status Should Be    402    ${r}
    ${r}=    GET On Session    b    /consultores
    Status Should Be    200    ${r}

17 - El plan Inicio frena el expediente 16 y subir de plan lo destraba
    FOR    ${i}    IN RANGE    15
        ${e}=    Create Dictionary    proyecto=Proyecto ${i}    promotor=Promotor SA    categoria=I
        POST On Session    b    /expedientes    json=${e}
    END
    ${e}=    Create Dictionary    proyecto=Proyecto de mas    promotor=Promotor SA    categoria=I
    ${r}=    POST On Session    b    /expedientes    json=${e}    expected_status=any
    Status Should Be    402    ${r}
    Should Contain    ${r.json()['mensaje']}    15 expedientes activos
    ${r}=    GET On Session    b    /plan
    ${avisos}=    Evaluate    [(a['que'], a['nivel']) for a in $r.json()['suscripcion']['avisos']]
    Should Contain    ${avisos}    ${{('expedientes_activos', 'lleno')}}
    POST On Session    b    /plan/cambiar    json=${{ {'plan': 'profesional', 'ciclo': 'mensual'} }}
    ${r}=    POST On Session    b    /expedientes    json=${e}
    Status Should Be    201    ${r}

# ---------------------------------------------------------------- Cobro rechazado, gracia y solo lectura
19 - Con una tarjeta rechazada no se cobra nada y la consultora sigue en prueba
    ${c}=    Crear Consultora    c
    POST On Session    c    /plan/tarjeta    json=${T_RECHAZADA}
    ${r}=    POST On Session    c    /plan/suscribirse    json=${{ {'plan': 'inicio', 'ciclo': 'mensual'} }}    expected_status=any
    Status Should Be    402    ${r}
    Should Be True    ${r.json()['pago_rechazado']}
    ${r}=    GET On Session    c    /plan
    Should Be Equal    ${r.json()['suscripcion']['estado']}    prueba
    ${r}=    GET On Session    c    /plan/facturas
    Should Be Empty    ${r.json()['facturas']}

20 - Si el cobro de la renovacion falla: aviso, 3 dias de gracia y despues solo lectura
    POST On Session    c    /plan/tarjeta    json=${T_VISA}
    POST On Session    c    /plan/suscribirse    json=${{ {'plan': 'inicio', 'ciclo': 'mensual'} }}
    POST On Session    c    /plan/tarjeta    json=${T_SIN_FONDOS}
    Iniciar Sesion Como Administrador    admin
    ${r}=    POST On Session    admin    /plataforma/suscripciones/${ID_C}/simular    json=${{ {'dias': 31} }}
    Should Contain    ${r.json()['hechos']}    fallida
    ${r}=    GET On Session    c    /plan
    Should Be Equal    ${r.json()['suscripcion']['estado']}    gracia
    Should Not Be True    ${r.json()['suscripcion']['solo_lectura']}
    ${r}=    GET On Session    c    /plan/facturas
    Should Be Equal    ${r.json()['facturas'][0]['estado']}    fallida
    Should Contain    ${r.json()['facturas'][0]['motivo']}    fondos
    ${e}=    Create Dictionary    proyecto=En gracia    promotor=Promotor SA    categoria=I
    ${r}=    POST On Session    c    /expedientes    json=${e}
    Status Should Be    201    ${r}

21 - Pasada la gracia la cuenta queda en solo lectura: se lee todo, no se crea nada, nada se borra
    ${r}=    POST On Session    admin    /plataforma/suscripciones/${ID_C}/simular    json=${{ {'dias': 4} }}
    ${r}=    GET On Session    c    /plan
    Should Be Equal    ${r.json()['suscripcion']['estado']}    suspendida
    Should Be True    ${r.json()['suscripcion']['solo_lectura']}
    ${antes}=    GET On Session    c    /expedientes
    Status Should Be    200    ${antes}
    Should Not Be Empty    ${antes.json()['expedientes']}
    ${e}=    Create Dictionary    proyecto=Bloqueado    promotor=Promotor SA    categoria=I
    ${r}=    POST On Session    c    /expedientes    json=${e}    expected_status=any
    Status Should Be    402    ${r}
    Should Be True    ${r.json()['solo_lectura']}
    ${r}=    GET On Session    c    /sesion
    Should Be Equal    ${r.json()['suscripcion']['estado']}    suspendida

22 - En solo lectura se puede corregir la tarjeta y volver a suscribirse
    POST On Session    c    /plan/tarjeta    json=${T_VISA}
    ${r}=    POST On Session    c    /plan/suscribirse    json=${{ {'plan': 'inicio', 'ciclo': 'mensual'} }}
    ${r}=    GET On Session    c    /plan
    Should Be Equal    ${r.json()['suscripcion']['estado']}    activa
    ${e}=    Create Dictionary    proyecto=Ya se puede    promotor=Promotor SA    categoria=I
    ${r}=    POST On Session    c    /expedientes    json=${e}
    Status Should Be    201    ${r}

23 - Una prueba que vence sin suscripcion tambien deja la cuenta en solo lectura
    ${d}=    Crear Consultora    d
    ${r}=    POST On Session    admin    /plataforma/suscripciones/${ID_D}/simular    json=${{ {'dias': 15} }}
    ${r}=    GET On Session    d    /plan
    Should Be Equal    ${r.json()['suscripcion']['estado']}    suspendida
    ${e}=    Create Dictionary    proyecto=Sin plan    promotor=Promotor SA    categoria=I
    ${r}=    POST On Session    d    /expedientes    json=${e}    expected_status=any
    Status Should Be    402    ${r}

# ---------------------------------------------------------------- Permisos y orden
24 - Solo el titular cambia el plan; otro director solo lo ve
    ${r}=    POST On Session    b    /invitaciones    json=${{ {'rol': 'jefe', 'email': 'dir2.${SUFIJO}@ejemplo.com'} }}
    ${token}=    Evaluate    $r.json()['token']
    Registrar Con Invitacion    dir2.${SUFIJO}@ejemplo.com    ${token}
    Iniciar Sesion    dir2    dir2.${SUFIJO}@ejemplo.com    ${CLAVE}
    ${r}=    GET On Session    dir2    /plan
    Status Should Be    200    ${r}
    Should Not Be True    ${r.json()['es_titular']}
    ${r}=    POST On Session    dir2    /plan/cancelar    json=${{ {} }}    expected_status=any
    Status Should Be    403    ${r}
    ${r}=    POST On Session    dir2    /plan/tarjeta    json=${T_VISA}    expected_status=any
    Status Should Be    403    ${r}

25 - Cada consultora ve solo sus facturas
    ${fa}=    GET On Session    a    /plan/facturas
    ${fb}=    GET On Session    b    /plan/facturas
    ${na}=    Evaluate    {f['numero'] for f in $fa.json()['facturas']}
    ${nb}=    Evaluate    {f['numero'] for f in $fb.json()['facturas']}
    Should Not Be Empty    ${na}
    Should Not Be Empty    ${nb}
    ${comunes}=    Evaluate    $na & $nb
    Should Be Empty    ${comunes}

26 - La simulacion del tiempo es solo de la administracion y valida lo que recibe
    ${r}=    POST On Session    a    /plataforma/suscripciones/${ID_A}/simular    json=${{ {'dias': 1} }}    expected_status=any
    Status Should Be    403    ${r}
    ${r}=    POST On Session    admin    /plataforma/suscripciones/${ID_A}/simular    json=${{ {'dias': 'mucho'} }}    expected_status=any
    Status Should Be    400    ${r}
    ${r}=    POST On Session    admin    /plataforma/suscripciones/${ID_A}/simular    json=${{ {'dias': 9999} }}    expected_status=any
    Status Should Be    400    ${r}

27 - Los intentos fallidos con la tarjeta se frenan
    ${e}=    Crear Consultora    e
    FOR    ${i}    IN RANGE    5
        POST On Session    e    /plan/tarjeta    json=${T_MALA}    expected_status=400
    END
    ${r}=    POST On Session    e    /plan/tarjeta    json=${T_MALA}    expected_status=any
    Status Should Be    429    ${r}
    ${r}=    POST On Session    e    /plan/tarjeta    json=${T_VISA}    expected_status=any
    Status Should Be    429    ${r}

28 - Exportar todo y exigir dos pasos vienen desde Profesional; sin plan al dia los datos se pueden bajar igual
    ${r}=    GET On Session    c    /organizacion/exportar    expected_status=any
    Status Should Be    402    ${r}
    Should Be Equal    ${r.json()['plan_extra']}    exportacion
    Should Contain    ${r.json()['mensaje']}    desde el plan Profesional
    ${r}=    POST On Session    c    /organizacion/politica    json=${{ {'exigir_2fa': True} }}    expected_status=any
    Status Should Be    402    ${r}
    ${r}=    GET On Session    b    /organizacion/exportar
    Status Should Be    200    ${r}
    ${r}=    GET On Session    d    /organizacion/exportar
    Status Should Be    200    ${r}

# ---------------------------------------------------------------- Administracion de la plataforma
29 - El tablero de suscripciones es solo de la administracion y trae cifras y consultoras
    ${r}=    GET On Session    a    /plataforma/suscripciones    expected_status=any
    Status Should Be    403    ${r}
    ${r}=    GET On Session    admin    /plataforma/suscripciones
    ${d}=    Set Variable    ${r.json()}
    ${ids}=    Evaluate    [e['id'] for e in $d['empresas']]
    Should Contain    ${ids}    ${ID_A}
    Should Contain    ${ids}    ${ID_B}
    Should Be True    ${d['mrr_centavos']} > 0
    Should Be Equal As Integers    ${d['arr_centavos']}    ${{ ${d['mrr_centavos']} * 12 }}
    Should Be True    ${d['por_estado']['cortesia']} >= 2
    Should Be True    ${d['cobrado_30d_centavos']} > 0
    ${a}=    Evaluate    [e for e in $d['empresas'] if e['id'] == ${ID_A}][0]
    Should Be Equal    ${a['plan']}    profesional
    Should Be Equal    ${a['estado']}    activa
    Should Be Equal As Integers    ${a['limites']['personas']}    10

30 - Una consultora en solo lectura aparece en el tablero y una prueba extendida la devuelve al trabajo
    ${r}=    GET On Session    admin    /plataforma/suscripciones
    ${lectura}=    Evaluate    [e['id'] for e in $r.json()['en_solo_lectura']]
    Should Contain    ${lectura}    ${ID_D}
    ${r}=    POST On Session    admin    /plataforma/suscripciones/${ID_D}/ajustar    json=${{ {'accion': 'extender_prueba', 'dias': 0} }}    expected_status=any
    Status Should Be    400    ${r}
    ${r}=    POST On Session    admin    /plataforma/suscripciones/${ID_D}/ajustar    json=${{ {'accion': 'extender_prueba', 'dias': 10} }}
    Should Contain    ${r.json()['mensaje']}    10 días
    ${r}=    GET On Session    d    /plan
    Should Be Equal    ${r.json()['suscripcion']['estado']}    prueba
    Should Not Be True    ${r.json()['suscripcion']['solo_lectura']}
    ${e}=    Create Dictionary    proyecto=Vuelve a trabajar    promotor=Promotor SA    categoria=I
    ${r}=    POST On Session    d    /expedientes    json=${e}
    Status Should Be    201    ${r}

31 - No se extiende la prueba de quien ya paga ni se aceptan acciones inventadas
    ${r}=    POST On Session    admin    /plataforma/suscripciones/${ID_B}/ajustar    json=${{ {'accion': 'extender_prueba', 'dias': 5} }}    expected_status=any
    Status Should Be    409    ${r}
    ${r}=    POST On Session    admin    /plataforma/suscripciones/${ID_B}/ajustar    json=${{ {'accion': 'regalar_todo'} }}    expected_status=any
    Status Should Be    400    ${r}
    ${r}=    POST On Session    admin    /plataforma/suscripciones/999999/ajustar    json=${{ {'accion': 'cortesia'} }}    expected_status=any
    Status Should Be    404    ${r}
    ${r}=    POST On Session    b    /plataforma/suscripciones/${ID_B}/ajustar    json=${{ {'accion': 'cortesia'} }}    expected_status=any
    Status Should Be    403    ${r}

32 - La cortesia se da y se quita; quitarla empieza una prueba nueva
    ${r}=    POST On Session    admin    /plataforma/suscripciones/${ID_E}/ajustar    json=${{ {'accion': 'cortesia', 'plan': 'empresa'} }}
    ${r}=    GET On Session    e    /plan
    Should Be Equal    ${r.json()['suscripcion']['estado']}    cortesia
    Should Be Equal    ${r.json()['suscripcion']['plan']}    empresa
    ${r}=    POST On Session    admin    /plataforma/suscripciones/${ID_E}/ajustar    json=${{ {'accion': 'quitar_cortesia'} }}
    ${r}=    GET On Session    e    /plan
    Should Be Equal    ${r.json()['suscripcion']['estado']}    prueba
    Should Be Equal    ${r.json()['suscripcion']['plan']}    profesional
    ${r}=    POST On Session    admin    /plataforma/suscripciones/${ID_E}/ajustar    json=${{ {'accion': 'quitar_cortesia'} }}    expected_status=any
    Status Should Be    409    ${r}

33 - Cambiar el plan desde la administracion no cobra nada
    ${antes}=    GET On Session    e    /plan/facturas
    ${r}=    POST On Session    admin    /plataforma/suscripciones/${ID_E}/ajustar    json=${{ {'accion': 'cambiar_plan', 'plan': 'inicio'} }}
    ${r}=    GET On Session    e    /plan
    Should Be Equal    ${r.json()['suscripcion']['plan']}    inicio
    ${despues}=    GET On Session    e    /plan/facturas
    Should Be Equal As Integers    ${{ len(${despues.json()['facturas']}) }}    ${{ len(${antes.json()['facturas']}) }}
    ${r}=    POST On Session    admin    /plataforma/suscripciones/${ID_E}/ajustar    json=${{ {'accion': 'cambiar_plan', 'plan': 'inicio'} }}    expected_status=any
    Status Should Be    409    ${r}
    ${r}=    POST On Session    admin    /plataforma/suscripciones/${ID_E}/ajustar    json=${{ {'accion': 'cambiar_plan', 'plan': 'platino'} }}    expected_status=any
    Status Should Be    400    ${r}

34 - Los cupones se crean, se validan, se usan una vez y se pueden desactivar
    ${codigo}=    Set Variable    ROBOT${SUFIJO}
    ${r}=    POST On Session    b    /plataforma/cupones    json=${{ {'codigo': 'X'} }}    expected_status=any
    Status Should Be    403    ${r}
    ${r}=    POST On Session    admin    /plataforma/cupones    json=${{ {'codigo': '${codigo}', 'porcentaje': 15, 'meses': 3, 'usos_max': 2} }}
    Status Should Be    201    ${r}
    ${r}=    POST On Session    admin    /plataforma/cupones    json=${{ {'codigo': '${codigo}', 'porcentaje': 15, 'meses': 3, 'usos_max': 2} }}    expected_status=any
    Status Should Be    409    ${r}
    ${r}=    POST On Session    admin    /plataforma/cupones    json=${{ {'codigo': 'mal codigo!', 'porcentaje': 15, 'meses': 3, 'usos_max': 2} }}    expected_status=any
    Status Should Be    400    ${r}
    ${r}=    POST On Session    admin    /plataforma/cupones    json=${{ {'codigo': 'OTRO${SUFIJO}', 'porcentaje': 0, 'meses': 3, 'usos_max': 2} }}    expected_status=any
    Status Should Be    400    ${r}
    ${r}=    POST On Session    admin    /plataforma/cupones    json=${{ {'codigo': 'OTRO${SUFIJO}', 'porcentaje': 10, 'meses': 3, 'usos_max': 2, 'vence': 'manana'} }}    expected_status=any
    Status Should Be    400    ${r}
    ${r}=    POST On Session    c    /plan/cupon    json=${{ {'codigo': '${codigo}'} }}
    Should Be Equal As Integers    ${r.json()['porcentaje']}    15
    ${r}=    GET On Session    admin    /plataforma/cupones
    ${c}=    Evaluate    [x for x in $r.json()['cupones'] if x['codigo'] == '${codigo}'][0]
    Should Be Equal As Integers    ${c['usos']}    1
    Should Be True    ${c['activo']}
    POST On Session    admin    /plataforma/cupones/${c['id']}/activo    json=${{ {'activo': False} }}
    ${r}=    POST On Session    b    /plan/cupon    json=${{ {'codigo': '${codigo}'} }}    expected_status=any
    Status Should Be    404    ${r}
    ${r}=    POST On Session    admin    /plataforma/cupones/${c['id']}/activo    json=${{ {'activo': 'si'} }}    expected_status=any
    Status Should Be    400    ${r}

*** Keywords ***
Preparar La Suite
    ${s}=    Sufijo Unico
    Set Suite Variable    ${SUFIJO}    ${s}
    ${t}=    Tarjeta    ${VISA}
    Set Suite Variable    ${T_VISA}    ${t}
    ${t}=    Tarjeta    ${RECHAZADA}
    Set Suite Variable    ${T_RECHAZADA}    ${t}
    ${t}=    Tarjeta    ${SIN_FONDOS}
    Set Suite Variable    ${T_SIN_FONDOS}    ${t}
    ${t}=    Tarjeta    4242424242424241
    Set Suite Variable    ${T_MALA}    ${t}

Crear Consultora
    [Documentation]    El administrador crea la empresa, su director se registra y entra. Devuelve el id de la empresa
    ...                y deja la sesion con el alias indicado (y la variable ID_<ALIAS> para la administracion).
    [Arguments]    ${alias}
    Iniciar Sesion Como Administrador    admin
    ${datos}=    Create Dictionary    nombre=Planes ${alias} ${SUFIJO}    email_jefe=${alias}.${SUFIJO}@ejemplo.com
    ${r}=    POST On Session    admin    /plataforma/empresas    json=${datos}
    ${id}=    Set Variable    ${r.json()['id']}
    ${token}=    Evaluate    $r.json()['enlace'].split('invitacion=')[1]
    ${r}=    Registrar Con Invitacion    ${alias}.${SUFIJO}@ejemplo.com    ${token}
    Status Should Be    201    ${r}
    Iniciar Sesion    ${alias}    ${alias}.${SUFIJO}@ejemplo.com    ${CLAVE}
    ${nombre}=    Evaluate    'ID_' + '${alias}'.upper()
    Set Suite Variable    ${${nombre}}    ${id}
    RETURN    ${id}

Registrar Con Invitacion
    [Arguments]    ${correo}    ${token}    ${clave}=${CLAVE}
    Create Session    anonimo    ${BASE_URL}
    ${datos}=    Create Dictionary    nombre=Persona Invitada    email=${correo}    password=${clave}
    ...    invitacion=${token}    acepto_terminos=${True}
    ${r}=    POST On Session    anonimo    /registro    json=${datos}    expected_status=any
    RETURN    ${r}

