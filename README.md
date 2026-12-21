# RadioSync

Mando web local para retrasar el audio de Onda Cero o Cadena SER mientras ves fútbol. Prototipo para Raspberry Pi OS con Python 3, FFmpeg y ALSA. El teléfono controla la salida de audio del servidor.

## Modo partido

- **Reposo**. El panel sigue accesible. No se ejecutan los dos decodificadores. Seleccionar una emisora o ajustar el volumen no inicia descargas.
- **Empezar partido** o ▶ inicia las dos fuentes y reproduce la elegida. Si el retardo supera el audio disponible, espera a que se llene el búfer o pulsa «Volver al directo». El mando recuerda ajustes manuales por canal y emisora en esa pestaña durante el partido.
- **Pausa** conserva los dos flujos y muestra una cuenta atrás de 15 minutos. Reanudar cancela el plazo. Cerrar el navegador no equivale a pausar.
- **Terminar partido** pide confirmación y libera los dos búferes inmediatamente. La misma limpieza se realiza al expirar la pausa. Los perfiles guardados se conservan.

Tras actualizar con git pull --ff-only, reinicia la unidad de usuario y recarga el panel. El servicio permanece activo en reposo. El modo demo independiente utiliza tonos y no controla los procesos de la Raspberry.

## Prueba sin hardware

Abre index.html directamente en el navegador. En modo demo, pulsa «Volver al directo», «+1» y reproducir. Suenan dos tonos separados por un segundo. Cambiar el ajuste reinicia el par. Los perfiles iniciales de la demo son ficticios. La onda es ilustrativa.

Selecciona canal y emisora. «Perfil auto.» recupera el retardo local al elegir una combinación. Pulsa ese botón para alternar con el modo manual. La calibración suma al retardo actual el tiempo entre oír una jugada y verla. Si la imagen se adelanta, reduce el retardo manualmente. Guarda el perfil para utilizarlo en ese navegador. No hay reconocimiento automático de contenido.

## Prueba en Raspberry Pi OS

Antes de instalar comprueba memoria, temperatura, sistema operativo, dispositivo ALSA y disponibilidad de TCP 8787. Este proyecto no modifica DNS, Pi-hole ni los puertos 53, 80 o 443. No está probado en la placa. Usa solo una LAN privada de confianza, sin redirección de puertos. El mando HTTP carece de autenticación y controla una salida compartida.

    python3 -m unittest -v
    aplay -L
    ffmpeg -version
    BIND=127.0.0.1 python3 radiosync.py

Si faltan dependencias, los paquetes de Raspberry Pi OS son python3, ffmpeg y alsa-utils. Abre http://127.0.0.1:8787/ en el propio equipo o usa un túnel SSH. Para el móvil configura BIND con la IPv4 privada de la Pi y usa esa dirección en lugar de 127.0.0.1. La ruta /?demo permite probar tonos desde el navegador.

Los dos flujos se descargan durante el partido y hasta 15 minutos después de pausar. El audio mono de 24 kHz ocupa unos 29 MB entre ambos búferes. Espera a que se acumule el retardo requerido. Pausar detiene la salida, al reanudar se mantiene el desfase respecto al directo. «Directo» conserva la latencia de transporte y reproducción. Los saltos pueden repetir u omitir audio. Al perder la conexión se vuelve a llenar el búfer.

AUDIO_DEVICE selecciona un dispositivo de aplay -L. Para un Echo Dot hace falta emparejarlo y disponer de una salida ALSA Bluetooth, por ejemplo BlueALSA. Comprueba primero la salida por cable. ONDA_URL y SER_URL permiten sustituir los enlaces de emisión si cambian. Las URLs iniciales requieren verificación en la red de destino.

## Servicio opcional

Solo tras validar el funcionamiento en primer plano, crea un usuario de sistema radiosync sin inicio de sesión y copia radiosync.py, echo_sink.py e index.html a /opt/radiosync con permisos de lectura. Copia radiosync.service a /etc/systemd/system y establece BIND y AUDIO_DEVICE en /etc/radiosync.env, una variable por línea. Ejecuta sudo systemctl daemon-reload y sudo systemctl start radiosync. Comprueba journalctl -u radiosync y el consumo de recursos antes de habilitar el arranque. Para detenerlo usa sudo systemctl disable --now radiosync.

## Alcance

El canal de TV identifica un perfil manualmente seleccionado. No se conecta a MaxPlayer ni solicita credenciales. Para enviar audio integrado al televisor hay que confirmar acceso autorizado a una fuente de vídeo compatible y validar la reproducción de audio alternativo. No hay multiplexación IPTV en esta versión.

## Mando y calibración en modo demo

<img src="docs/RadioSync.png" width="340" alt="Mando RadioSync"> <img src="docs/Calibracion.png" width="340" alt="Segundo paso de calibración">

## Comprobar emisoras

Ejecuta `python3 radiosync.py --check` para decodificar cinco segundos de cada emisora sin abrir puertos ni reproducir sonido. Se prueba una segunda dirección de Onda Cero si falla la primera. ONDA_URL sustituye ambas cuando se configura. El servidor espera hasta dos minutos entre rondas fallidas. Cambiar de fuente puede modificar la latencia y requerir otra calibración.

## Registro de actividad

El registro muestra la hora de la Raspberry, el destino configurado, la recepción de cada fuente, las órdenes que cambian el estado y las transiciones de reproducción. El retardo es el ajuste solicitado, no una medición de la latencia Bluetooth. El búfer indica audio acumulado. Las aperturas del panel y las órdenes incluyen la IP local del mando. Los errores HTTP siguen visibles. Para incluir también las consultas periódicas, arranca con `RADIOSYNC_DEBUG=1`.

## Alternativa para PipeWire y un altavoz Bluetooth ya vinculado

Usa solo una unidad. Con el repositorio en ~/RadioSync, instala systemd/user/radiosync.service en ~/.config/systemd/user/ y crea ~/.config/radiosync.env con BIND=IP_LOCAL y BT_MAC=MAC_DEL_ALTAVOZ en líneas distintas. Ejecuta systemctl --user daemon-reload y systemctl --user enable --now radiosync.service. Requiere pactl, bluetoothctl, PipeWire y WirePlumber en la sesión. Para iniciar los servicios de usuario al arrancar y mantenerlos tras cerrar sesión, usa sudo loginctl enable-linger "$USER". Esta opción afecta a todo el usuario. Comprueba el acceso Bluetooth tras cerrar sesión y al arrancar, pues depende de los permisos de la sesión de audio.

Consulta journalctl --user -u radiosync.service -f. Al arrancar queda en reposo sin descargar audio. Solo intenta conectar el altavoz al solicitar reproducción. Al perder la salida busca de nuevo su nombre mediante la dirección Bluetooth. Pausar interrumpe los reintentos, sin desconectar el altavoz. Para desactivar RadioSync usa systemctl --user disable --now radiosync.service.
