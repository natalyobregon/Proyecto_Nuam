#!/usr/bin/env bash
# Verifica un despliegue de Nuam (nginx + gunicorn) con peticiones HTTPS reales y deja evidencia ✓/✗.
#
#   HOST=nuam.ejemplo.cl IP=127.0.0.1 bash deploy/verificar_despliegue.sh
#
# Variables: HOST (nombre del sitio), IP (a donde conectar; por defecto 127.0.0.1),
#            INSEGURO=1 acepta certificado autofirmado (por defecto 1; con certificado real usar 0),
#            LOG_DIR (si se puede leer, tambien se revisan los registros),
#            USUARIO / CLAVE (usuario de prueba para recorrer la aplicacion; por defecto admin_nuam).
set -u
HOST="${HOST:-nuam.ejemplo.cl}"; IP="${IP:-127.0.0.1}"; INSEGURO="${INSEGURO:-1}"
LOG_DIR="${LOG_DIR:-/var/log/nuam}"; USUARIO="${USUARIO:-admin_nuam}"; CLAVE="${CLAVE:-Ventana123\$}"
K=""; [ "$INSEGURO" = "1" ] && K="-k"
RES=(--resolve "$HOST:443:$IP" --resolve "$HOST:80:$IP")
JAR_A=$(mktemp); JAR_B=$(mktemp); CUERPO=$(mktemp); trap 'rm -f "$JAR_A" "$JAR_B" "$CUERPO"' EXIT
fallos=0; total=0
ok()   { total=$((total+1)); printf '  ✓ %s\n' "$1"; }
mal()  { total=$((total+1)); fallos=$((fallos+1)); printf '  ✗ %s\n' "$1"; }
chk()  { if [ "$2" = "$3" ]; then ok "$1 ($3)"; else mal "$1: esperado $2, obtenido $3"; fi; }
cab()  { curl -s $K "${RES[@]}" -o /dev/null -D - "$@" | tr -d '\r'; }
codigo(){ curl -s $K "${RES[@]}" -o /dev/null -w '%{http_code}' "$@"; }
tiene(){ printf '%s' "$1" | grep -qi "$2"; }

echo "Verificando https://$HOST (conectando a $IP)"
echo; echo "1. HTTPS y redireccion"
chk "http:// redirige a https://" 301 "$(codigo http://$HOST/)"
chk "la pagina de login responde" 200 "$(codigo https://$HOST/)"
H=$(cab https://$HOST/)
tiene "$H" "strict-transport-security" && ok "cabecera HSTS" || mal "falta Strict-Transport-Security"
tiene "$H" "content-security-policy"   && ok "cabecera Content-Security-Policy" || mal "falta Content-Security-Policy"
tiene "$H" "x-frame-options: deny"     && ok "X-Frame-Options: DENY" || mal "falta X-Frame-Options"
tiene "$H" "x-content-type-options: nosniff" && ok "X-Content-Type-Options: nosniff" || mal "falta X-Content-Type-Options"
printf '%s' "$H" | grep -i '^server:' | grep -q '[0-9]\.[0-9]' && mal "nginx publica su version" || ok "nginx no publica su version"

echo; echo "2. Archivos estaticos (los sirve nginx)"
chk "css de la aplicacion" 200 "$(codigo https://$HOST/static/css/nuam.css)"
chk "javascript del ingreso en 3 pasos" 200 "$(codigo https://$HOST/static/js/ingreso_pasos.js)"
tiene "$(cab https://$HOST/static/css/nuam.css)" "cache-control" && ok "estaticos con Cache-Control" || mal "estaticos sin Cache-Control"

echo; echo "3. Archivos que no deben verse"
chk "/.env oculto" 404 "$(codigo https://$HOST/.env)"
chk "/.git/config oculto" 404 "$(codigo https://$HOST/.git/config)"
chk "/archivos_cargas/ oculto" 404 "$(codigo https://$HOST/archivos_cargas/x.csv)"

echo; echo "4. Limites"
chk "cuerpo de 7 MB rechazado (limite 6 MB)" 413 \
  "$(head -c 7000000 /dev/zero | curl -s $K "${RES[@]}" -o /dev/null -w '%{http_code}' -X POST --data-binary @- https://$HOST/)"

echo; echo "5. Recorrido de la aplicacion (usuario $USUARIO)"
token() { grep -o 'name="csrfmiddlewaretoken" value="[^"]*"' "$CUERPO" | head -1 | sed 's/.*value="//;s/"$//'; }
curl -s $K "${RES[@]}" -c "$JAR_A" -o "$CUERPO" https://$HOST/; T=$(token)
C=$(curl -s $K "${RES[@]}" -b "$JAR_A" -c "$JAR_A" -o /dev/null -w '%{http_code}' -H "Referer: https://$HOST/" \
     --data-urlencode "csrfmiddlewaretoken=$T" --data-urlencode "username=$USUARIO" --data-urlencode "password=$CLAVE" https://$HOST/)
chk "login correcto redirige" 302 "$C"
chk "grilla de calificaciones" 200 "$(codigo -b "$JAR_A" https://$HOST/calificaciones/)"
chk "bitacora (administrador)" 200 "$(codigo -b "$JAR_A" https://$HOST/calificaciones/bitacora/)"
chk "el administrador no ingresa calificaciones (rol operador)" 403 "$(codigo -b "$JAR_A" https://$HOST/calificaciones/ingresar/)"
curl -s $K "${RES[@]}" -c "$JAR_B" -o "$CUERPO" https://$HOST/; T=$(token)
curl -s $K "${RES[@]}" -b "$JAR_B" -c "$JAR_B" -o /dev/null -H "Referer: https://$HOST/" \
     --data-urlencode "csrfmiddlewaretoken=$T" --data-urlencode "username=operador_andes" --data-urlencode "password=$CLAVE" https://$HOST/
chk "pantalla de ingreso en 3 pasos (operador)" 200 "$(codigo -b "$JAR_B" https://$HOST/calificaciones/ingresar/)"
chk "bitacora denegada al operador" 403 "$(codigo -b "$JAR_B" https://$HOST/calificaciones/bitacora/)"
chk "sin sesion se pide login" 302 "$(codigo https://$HOST/calificaciones/)"

echo; echo "6. Freno a intentos de login (maximo 10 por minuto por IP)"
curl -s $K "${RES[@]}" -c "$JAR_B" -o "$CUERPO" https://$HOST/; T=$(token); n429=0
for i in $(seq 1 25); do
  c=$(curl -s $K "${RES[@]}" -b "$JAR_B" -o /dev/null -w '%{http_code}' -H "Referer: https://$HOST/" \
      -H "X-Forwarded-For: 6.6.6.6" --data-urlencode "csrfmiddlewaretoken=$T" \
      --data-urlencode "username=usuario_inexistente_$i" --data-urlencode "password=ClaveDePrueba-$i" https://$HOST/)
  [ "$c" = "429" ] && n429=$((n429+1))
done
[ "$n429" -gt 0 ] && ok "nginx respondio 429 a $n429 de 25 intentos seguidos" || mal "nginx no limito los intentos"

echo; echo "7. Registros"
if [ -r "$LOG_DIR/seguridad.log" ]; then
  tiene "$(cat "$LOG_DIR/seguridad.log")" "evento=login_fallido" && ok "seguridad.log registra login_fallido" || mal "seguridad.log sin login_fallido"
  tiene "$(cat "$LOG_DIR/seguridad.log")" "evento=acceso_denegado" && ok "seguridad.log registra acceso_denegado" || mal "seguridad.log sin acceso_denegado"
  grep -q "ClaveDePrueba" "$LOG_DIR/seguridad.log" && mal "¡hay una contraseña en el log!" || ok "ninguna contraseña en el log"
  grep -q "usuario_inexistente" "$LOG_DIR/seguridad.log" && mal "¡se registro el usuario tecleado!" || ok "el usuario tecleado no se registra"
  grep -q "ip=6.6.6.6" "$LOG_DIR/seguridad.log" && mal "una IP falsa en X-Forwarded-For llego al registro" || ok "IP falsa de X-Forwarded-For ignorada (se usa la que agrega nginx)"
else
  echo "  (sin acceso a $LOG_DIR; ejecute como root o con LOG_DIR=... para revisar los registros)"
fi

echo; echo "Resultado: $((total-fallos)) de $total comprobaciones correctas."
[ "$fallos" -eq 0 ]