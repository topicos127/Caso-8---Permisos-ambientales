*** Settings ***
Documentation     «Mis tiempos»: preparacion, respuesta, devoluciones y reentregas de la consultora. Solo el equipo la ve
...               (el director toda la consultora, el consultor lo suyo) y nunca cruza de una empresa a otra.
Library           RequestsLibrary
Library           Collections
Library           ../plataforma/ayudas.py
Resource          ../recursos/sesion.resource

*** Variables ***
${BASE_URL}       http://localhost:5000
${CLAVE}          Clave12345

*** Test Cases ***
01 - El director recibe todas las cifras con su forma completa
    Iniciar Sesion Como Jefe    jefe
    ${r}=    GET On Session    jefe    /dashboard/tiempos
    ${t}=    Set Variable    ${r.json()}
    Should Be True    ${t['hay_datos']}
    Dictionary Should Contain Key    ${t}    resumen
    FOR    ${clave}    IN    expedientes    sometidos    resueltos    aprobados    rechazados    preparacion    evaluacion    aprobacion_pct    devoluciones    documentos
        Dictionary Should Contain Key    ${t['resumen']}    ${clave}
    END
    Should Be Equal    ${{ sorted($t['por_categoria']) }}    ${{ ['I', 'II', 'III'] }}
    Length Should Be    ${t['por_mes']}    6

02 - El total de expedientes coincide con la lista que ve la persona (cada empresa solo lo suyo)
    Iniciar Sesion Como Jefe    jefe
    Iniciar Sesion Como Jefe De La Otra Empresa    jefe2
    FOR    ${alias}    IN    jefe    jefe2
        ${lista}=    GET On Session    ${alias}    url=/expedientes?per_page=100
        ${tiempos}=    GET On Session    ${alias}    /dashboard/tiempos
        ${en_lista}=    Evaluate    len($lista.json()['expedientes'])
        Should Be Equal As Integers    ${tiempos.json()['resumen']['expedientes']}    ${en_lista}
    END

03 - Un consultor ve solo lo suyo, que nunca es mas que lo del director
    Iniciar Sesion Como Jefe    jefe
    Iniciar Sesion Como Consultor    consultor
    ${del_director}=    GET On Session    jefe    /dashboard/tiempos
    ${del_consultor}=    GET On Session    consultor    /dashboard/tiempos
    ${lista}=    GET On Session    consultor    url=/expedientes?per_page=100
    ${propios}=    Evaluate    len($lista.json()['expedientes'])
    Should Be Equal As Integers    ${del_consultor.json()['resumen']['expedientes']}    ${propios}
    Should Be True    ${del_consultor.json()['resumen']['expedientes']} <= ${del_director.json()['resumen']['expedientes']}

04 - Los clientes, la administracion y quien no entro reciben un error
    Iniciar Sesion Como Promotor    promotor
    ${r}=    GET On Session    promotor    /dashboard/tiempos    expected_status=any
    Status Should Be    403    ${r}
    Iniciar Sesion Como Administrador    admin
    ${r}=    GET On Session    admin    /dashboard/tiempos    expected_status=any
    Status Should Be    403    ${r}
    Create Session    anonimo    ${BASE_URL}
    ${r}=    GET On Session    anonimo    /dashboard/tiempos    expected_status=any
    Status Should Be    401    ${r}

05 - Una consultora nueva no tiene datos y no falla; al crear un expediente cuenta pero sin promedios
    ${sufijo}=    Sufijo Unico
    Iniciar Sesion Como Administrador    admin
    ${datos}=    Create Dictionary    nombre=Tiempos Robot ${sufijo}    email_jefe=tiempos.${sufijo}@ejemplo.com
    ${r}=    POST On Session    admin    /plataforma/empresas    json=${datos}
    ${token}=    Evaluate    $r.json()['enlace'].split('invitacion=')[1]
    Create Session    anonimo    ${BASE_URL}
    ${alta}=    Create Dictionary    nombre=Directora Tiempos    email=tiempos.${sufijo}@ejemplo.com    password=${CLAVE}
    ...    invitacion=${token}    acepto_terminos=${True}
    POST On Session    anonimo    /registro    json=${alta}
    Iniciar Sesion    nueva    tiempos.${sufijo}@ejemplo.com    ${CLAVE}
    ${r}=    GET On Session    nueva    /dashboard/tiempos
    Should Not Be True    ${r.json()['hay_datos']}
    ${exp}=    Create Dictionary    proyecto=Proyecto de tiempos    promotor=Promotor SA    categoria=II
    POST On Session    nueva    /expedientes    json=${exp}
    ${r}=    GET On Session    nueva    /dashboard/tiempos
    Should Be True    ${r.json()['hay_datos']}
    Should Be Equal As Integers    ${r.json()['resumen']['expedientes']}    1
    Should Be Equal    ${r.json()['resumen']['preparacion']['promedio']}    ${None}
    Should Be Equal As Integers    ${r.json()['por_categoria']['II']['expedientes']}    1
    ${este_mes}=    Set Variable    ${r.json()['por_mes'][-1]}
    Should Be Equal As Integers    ${este_mes['ingresados']}    1

06 - Una devolucion y la reentrega de un documento se cuentan como retrabajo
    Iniciar Sesion Como Jefe    jefe
    ${antes}=    GET On Session    jefe    /dashboard/tiempos
    ${dev_antes}=    Set Variable    ${antes.json()['resumen']['devoluciones']['total']}
    ${reen_antes}=    Set Variable    ${antes.json()['resumen']['documentos']['con_reentrega']}
    ${exp}=    Create Dictionary    proyecto=Devuelto Robot    promotor=Promotor SA    categoria=I
    ${nuevo}=    POST On Session    jefe    /expedientes    json=${exp}
    ${codigo}=    Set Variable    ${nuevo.json()['codigo']}
    ${r}=    GET On Session    jefe    /expedientes/${codigo}
    @{carpetas}=    Evaluate    [d['carpeta'] for d in $r.json()['documentos']]
    FOR    ${carpeta}    IN    @{carpetas}
        Subir PDF    ${codigo}    ${carpeta}
    END
    Subir PDF    ${codigo}    ${carpetas}[0]
    ${motivo}=    Create Dictionary    motivo=Todo en orden para someter
    POST On Session    jefe    /expedientes/${codigo}/aprobar    json=${motivo}
    ${obs}=    Create Dictionary    observaciones=Falta la firma del promotor en los Anexos Legales
    POST On Session    jefe    /expedientes/${codigo}/devolver    json=${obs}
    ${despues}=    GET On Session    jefe    /dashboard/tiempos
    Should Be Equal As Integers    ${despues.json()['resumen']['devoluciones']['total']}    ${dev_antes + 1}
    Should Be Equal As Integers    ${despues.json()['resumen']['documentos']['con_reentrega']}    ${reen_antes + 1}
    Should Be True    ${despues.json()['resumen']['devoluciones']['expedientes_devueltos']} >= 1

*** Keywords ***
Subir PDF
    [Arguments]    ${codigo}    ${carpeta}
    ${carpeta_url}=    Evaluate    urllib.parse.quote($carpeta)    modules=urllib.parse
    ${archivos}=    Evaluate    {'archivo': ('robot_tiempos.pdf', b'%PDF-1.4\\n% prueba Robot tiempos\\n', 'application/pdf')}
    POST On Session    jefe    /expedientes/${codigo}/documentos/${carpeta_url}/subir    files=${archivos}    expected_status=200
