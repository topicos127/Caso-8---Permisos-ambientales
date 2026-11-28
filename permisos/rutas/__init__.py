"""Un blueprint por area de la API."""
from . import (administradores, auth, cobros, colaboracion, cuenta, dashboard, documentos, empresa, equipo, expedientes, flujo, historial,
               invitaciones, organizaciones, plan, plataforma, publico)

BLUEPRINTS = [publico.bp, auth.bp, cuenta.bp, invitaciones.bp, organizaciones.bp, administradores.bp, plataforma.bp,
              dashboard.bp,
              expedientes.bp, documentos.bp, flujo.bp, historial.bp, equipo.bp, colaboracion.bp, empresa.bp, plan.bp, cobros.bp]
