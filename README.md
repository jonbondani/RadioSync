# RadioSync

Mando web local para retrasar el audio de Onda Cero o Cadena SER mientras ves fútbol. Prototipo para Raspberry Pi OS con Python 3, FFmpeg y ALSA. El teléfono controla la salida de audio del servidor.

## Modo partido

- **Reposo**. El panel sigue accesible. No se ejecutan los dos decodificadores. Seleccionar una emisora o ajustar el volumen no inicia descargas.
- **Empezar partido** o ▶ inicia las dos fuentes y reproduce la elegida. Si el retardo supera el audio disponible, espera a que se llene el búfer o pulsa «Volver al directo». La Raspberry recuerda los ajustes por canal y emisora durante el partido. «Guardar» los conserva tras reiniciar.
- **Pausa** conserva los dos flujos y muestra una cuenta atrás de 15 minutos. Reanudar cancela el plazo. Cerrar el navegador no equivale a pausar.
- **Terminar partido** pide confirmación y libera los dos búferes inmediatamente. La misma limpieza se realiza al expirar la pausa. Los perfiles guardados se conservan.

Tras actualizar con git pull --ff-only, reinicia la unidad de usuario y recarga el panel. El servicio permanece activo en reposo. El modo demo independiente utiliza tonos y no controla los procesos de la Raspberry.

## Prueba sin hardware

Abre index.html directamente en el navegador. En modo demo, pulsa «Volver al directo», «+1» y reproducir. Suenan dos tonos separados por un segundo. Cambiar el ajuste reinicia el par. Los perfiles iniciales de la demo son ficticios. La onda es ilustrativa.

Selecciona canal y emisora. «Perfil auto.» recupera el retardo local al elegir una combinación. Pulsa ese botón para alternar con el modo manual. La calibración suma al retardo actual el tiempo entre oír una jugada y verla. Si la imagen se adelanta, reduce el retardo manualmente. Guarda el perfil para utilizarlo en ese navegador. No hay reconocimiento automático de contenido.

## Prueba en Raspberry Pi OS

Antes de instalar comprueba memoria, temperatura, sistema operativo, dispositivo ALSA y disponibilidad de TCP 8787. Este proyecto no modifica DNS, Pi-hole ni los puertos 53, 80 o 443. La versión anterior se probó en una Pi 3 B. Valida esta actualización con tu salida de audio. Usa solo una LAN privada de confianza, sin redirección de puertos. El mando HTTP carece de autenticación y controla una salida compartida.

    python3 -m unittest -v
    aplay -L
    ffmpeg -version
    BIND=127.0.0.1 python3 radiosync.py

Si faltan dependencias, los paquetes de Raspberry Pi OS son python3, ffmpeg y alsa-utils. Abre http://127.0.0.1:8787/ en el propio equipo o usa un túnel SSH. Para el móvil configura BIND con la IPv4 privada de la Pi y usa esa dirección en lugar de 127.0.0.1. La ruta /?demo permite probar tonos desde el navegador.

Los dos flujos se descargan durante el partido y hasta 15 minutos después de pausar. El audio mono de 24 kHz ocupa unos 29 MB entre ambos búferes. Espera a que se acumule el retardo requerido. Pausar detiene la salida, al reanudar se mantiene el desfase respecto al directo. «Directo» conserva la latencia de transporte y reproducción. Los saltos pueden repetir u omitir audio. Al perder la conexión se vuelve a llenar el búfer.

AUDIO_DEVICE selecciona un dispositivo de aplay -L. Para un Echo Dot hace falta emparejarlo y disponer de una salida ALSA Bluetooth, por ejemplo BlueALSA. Comprueba primero la salida por cable. ONDA_URL y SER_URL permiten sustituir los enlaces de emisión si cambian. Las URLs iniciales requieren verificación en la red de destino.

## Servicio opcional

Solo tras validar el funcionamiento en primer plano, crea un usuario de sistema radiosync sin inicio de sesión y copia el proyecto completo a /opt/radiosync con permisos de lectura. Copia radiosync.service a /etc/systemd/system y establece BIND y AUDIO_DEVICE en /etc/radiosync.env, una variable por línea. Ejecuta sudo systemctl daemon-reload y sudo systemctl start radiosync. Comprueba journalctl -u radiosync y el consumo de recursos antes de habilitar el arranque. Para detenerlo usa sudo systemctl disable --now radiosync.

## Panel móvil

En el mando, pulsa el nombre del altavoz o abre Ajustes. Se enumeran dispositivos Bluetooth ya vinculados con perfil de recepción de audio y la dirección configurada en BT_MAC. «Audio activo» refleja la salida RUNNING de PipeWire, no el volumen físico. La lista se actualiza al entrar en Ajustes o al pulsar Actualizar. Volver a arrancar el servicio recupera la salida de BT_MAC. La selección de otro destino vale hasta el reinicio.

Los perfiles de canal y emisora se guardan bajo ~/.local/state/radiosync/profiles.json en la cuenta del servicio. Desde el Safari que utilizabas antes, pulsa Importar perfiles en Ajustes si aparece. Las entradas de la Pi tienen prioridad. Los controles se comparten entre móviles. El selector de canal solo identifica el perfil. Si han quedado ajustes temporales, pulsa Manual para recuperar los perfiles.

Actividad muestra en memoria hasta 100 eventos recientes. Para ver el registro completo usa journalctl --user -u radiosync -f -o cat. El panel identifica cada búfer con su tiempo disponible en segundos, hasta 300.

En Safari usa Compartir → Añadir a pantalla de inicio. Activa Abrir como app web si se ofrece. El panel incluye manifiesto e icono. HTTP en la LAN no permite registrar el service worker. Si se sirve desde un origen seguro, este solo muestra un aviso cuando no hay red. Las órdenes y el estado requieren acceso a la Raspberry.

## TV experimental y MaxPlayer

El panel no modifica MaxPlayer ni lee sus claves. La prueba es un canal distinto, no una superposición sobre otro canal. La lista local funciona únicamente si el reproductor admite listas HTTP de la LAN y llega a la dirección de la Raspberry. No publiques esta dirección ni abras puertos del router.

1. Ejecuta `python3 television.py` para comprobar localmente el multiplexor con dos segundos de señal sintética, sin conectar con un proveedor.
2. En Ajustes selecciona TV y empieza un partido. Prueba la URL de la lista que muestra Ajustes, por ejemplo http://IP_DE_LA_PI:8787/radio.m3u, en el reproductor local. Como alternativa prueba /tv.ts en VLC. Si MaxPlayer solo importa desde la nube, no podrá acceder a una IP privada desde sus servidores.
3. Por defecto verás barras de color con la narración seleccionada. Cambia de emisora y comprueba el sonido. Hay una sola conexión de vídeo, sin pista original. El mando ajusta el retardo de la radio. La TV puede añadir su propio búfer. La pausa mantiene el vídeo con audio silenciado hasta que expire, y Terminar cierra la emisión. Para recuperar el Echo Dot vuelve a seleccionarlo en Ajustes.
4. Solo si tienes un enlace directo autorizado, sin DRM y compatible con MPEG-TS, puedes configurar RADIOSYNC_VIDEO_URL en ~/.config/radiosync.env y reiniciar la unidad. Protege ese archivo con permisos 600. El vídeo se copia sin recodificar. No uses credenciales de cuenta, listas completas ni enlaces sensibles. La URL de origen se pasa a FFmpeg como argumento visible localmente. Cualquier cliente de la red con acceso al servicio podría iniciar o ver la emisión. Mantén esto limitado a tu LAN de confianza.
5. Con un partido real hay que comprobar latencia y deriva de los relojes de vídeo y radio. Los perfiles no cambian la fuente de vídeo. Volver a la prueba de barras requiere retirar RADIOSYNC_VIDEO_URL y reiniciar. Esta versión no puede adelantar una radio que llegue después de la imagen.

## Mando anterior en modo demo

<img src="docs/RadioSync.png" width="300" alt="Mando anterior"> <img src="docs/Calibracion.png" width="300" alt="Segundo paso de calibración">

## Comprobar emisoras

Ejecuta `python3 radiosync.py --check` para decodificar cinco segundos de cada emisora sin abrir puertos ni reproducir sonido. Se prueba una segunda dirección de Onda Cero si falla la primera. ONDA_URL sustituye ambas cuando se configura. El servidor espera hasta dos minutos entre rondas fallidas. Cambiar de fuente puede modificar la latencia y requerir otra calibración.

## Registro de actividad

El registro muestra la hora de la Raspberry, el destino configurado, la recepción de cada fuente, las órdenes que cambian el estado y las transiciones de reproducción. El retardo es el ajuste solicitado, no una medición de la latencia Bluetooth. El búfer indica audio acumulado. Las aperturas del panel y las órdenes incluyen la IP local del mando. Los errores HTTP siguen visibles. Para incluir también las consultas periódicas, arranca con `RADIOSYNC_DEBUG=1`.

## Alternativa para PipeWire y un altavoz Bluetooth ya vinculado

Usa solo una unidad. Con el repositorio en ~/RadioSync, instala systemd/user/radiosync.service en ~/.config/systemd/user/ y crea ~/.config/radiosync.env con BIND=IP_LOCAL y BT_MAC=MAC_DEL_ALTAVOZ en líneas distintas. Ejecuta systemctl --user daemon-reload y systemctl --user enable --now radiosync.service. Requiere pactl, bluetoothctl, PipeWire y WirePlumber en la sesión. Para iniciar los servicios de usuario al arrancar y mantenerlos tras cerrar sesión, usa sudo loginctl enable-linger "$USER". Esta opción afecta a todo el usuario. Comprueba el acceso Bluetooth tras cerrar sesión y al arrancar, pues depende de los permisos de la sesión de audio.

Consulta journalctl --user -u radiosync.service -f. Al arrancar queda en reposo sin descargar audio. Solo intenta conectar el altavoz al solicitar reproducción. Al perder la salida busca de nuevo su nombre mediante la dirección Bluetooth. Pausar interrumpe los reintentos, sin desconectar el altavoz. Para desactivar RadioSync usa systemctl --user disable --now radiosync.service.
