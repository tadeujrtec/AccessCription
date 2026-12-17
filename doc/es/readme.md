# AccessCription

AccessCription es un complemento de NVDA que utiliza IA para describir
pantallas e imágenes, dictar por voz, traducir, reescribir texto y responder
preguntas sobre contenido. Está pensado ante todo para usuarios ciegos y con
baja visión: cada acción devuelve un resultado accesible y puede leerse en voz
alta mientras llega la respuesta.

La versión 1.0.0 es la primera versión estable. Sigue siendo **local
primero**: AccessCription descarga los modelos una vez y, después, Describir,
Dictar, Traducir, Reescribir y Preguntar funcionan sin internet, con
llama.cpp y whisper.cpp gestionados por el complemento. No hay telemetría ni
WebView.

Modelos en línea opcionales, desactivados por defecto. Al activar
**Permitir modelos en línea** en la configuración (grupo Modelos en línea),
cada función puede ejecutarse en este equipo o en línea: el dictado y la
limpieza del dictado y la reescritura mediante Groq (misma clave), la traducción
mediante Microsoft Translator (sin clave) y la descripción y las preguntas mediante Gemini. La traducción, el dictado y la limpieza y la reescritura en línea ya funcionan de principio a fin; la descripción, las
preguntas mediante Gemini ya funcionan de principio a fin, con los
campos de clave cifrados y el botón para probar la clave en la
configuración. El modelo de Gemini y el de Groq para limpieza y
reescritura son fijos, elegidos por AccessCription. La limpieza del dictado solo corrige; el estilo vive en la reescritura,
que abre una ventana de modos (corregir, formal, casual, resumida,
detallada, técnica, desenfadada o instrucción libre). Solo el
contenido de la función elegida sale del equipo, y solo cuando usas el
comando; sin internet o con un error en línea, AccessCription vuelve solo al
modelo local y avisa. Si el proveedor está sobrecargado o se cae la conexión, la llamada en línea se repite antes: el campo **Intentos en línea ante un error temporal** (grupo Modelos en línea, de 0 a 5, predeterminado 2) elige cuántas veces, esperando 5 segundos entre cada una.

## Requisitos

- NVDA 2026.1 o posterior (Windows 10/11, 64 bits).
- **Entorno de ejecución local:** unos 3,4 GB para el conjunto recomendado
  (visión, voz y ambos servidores) o unos 2,4 GB para el conjunto solo de
  texto. Se necesita una conexión a internet para descargar los componentes;
  después no se usa internet.
- No se necesitan paquetes adicionales de Python dentro de NVDA.

## Instalación

1. Descarga `AccessCription-1.6.3.nvda-addon` desde la página de versiones.
2. Pulsa Intro sobre el archivo, o usa el menú de NVDA → Herramientas →
   Tienda de complementos → Instalar desde un archivo.
3. Reinicia NVDA cuando lo solicite.

## Primeros pasos

1. Abre el menú de NVDA → Herramientas → AccessCription → **Modelos y
   entorno de ejecución locales…**, o Configuración → AccessCription →
   *Descargar y gestionar modelos…*. La interfaz está disponible en portugués
   (Brasil y Portugal), inglés, español, francés, alemán e italiano, y sigue
   el idioma de NVDA.
2. Pulsa **Descargar recomendado** y espera. Las descargas pueden cancelarse
   y reanudarse; cada archivo se comprueba con SHA-256.
3. Cierra el cuadro de diálogo. El entorno de ejecución se inicia
   automáticamente con la primera acción y puede iniciarse o detenerse
   manualmente en el mismo cuadro de diálogo.
4. Pulsa **NVDA+Alt+Espacio** para abrir la paleta de comandos.

Dictar en silencio avisa "No se detectó ningún audio." y no inserta nada. Describir la pantalla, una ventana o el foco funciona con la cortina de pantalla de NVDA activada: se desactiva solo para la captura y se reactiva inmediatamente después, exactamente como estaba.

El conjunto recomendado incluye el modelo de visión Qwen2.5-VL 3B, su
proyector, Whisper Base y los servidores llama.cpp/whisper.cpp. Hay un
conjunto solo de texto (Qwen2.5 3B Instruct y Whisper Base) disponible para
equipos con menos espacio en disco.

En cada actualización, una ventana de novedades muestra lo que cambió, con
el historial amigable de las versiones recientes (desde la 0.4.3), de la más
reciente a la más antigua. Se puede releer cuando se quiera desde la paleta,
el menú Herramientas o el botón **Leer las novedades** en los ajustes (grupo
Sistema), donde **Mostrar novedades al actualizar** también desactiva la
ventana; la propia ventana tiene la casilla «No mostrar novedades en las
próximas actualizaciones». Se abre sin bloquear, unos segundos después de
que NVDA arranca, una vez por versión.

## Funciones

### Describir

La paleta ofrece una acción inteligente además de ámbitos explícitos:

- control enfocado;
- ventana actual;
- monitor completo;
- imagen o texto del portapapeles;
- objeto de navegación de NVDA.

AccessCription captura un PNG del área de la pantalla, añade contexto de
accesibilidad limitado, información del foco y de la selección, y pide al
modelo que describa el resultado. La respuesta se lee frase a frase y se
muestra en un panel no modal con los botones **Copiar**, **Insertar**,
**Repetir**, **Cambiar modelo**, **Detener** y **Copiar diagnóstico**. `Esc`
cierra el panel.

### Traducir

Traducción local con el mismo modelo que la descripción, sin internet, o en
línea mediante Microsoft Translator, sin clave, si activas los modelos en
línea y eliges la traducción en línea en la configuración. Sin internet o con
un error en línea, vuelve por sí sola al modelo local y lo avisa. **Dictar y
traducir** transcribe la voz (idioma de origen automático) y
entrega el texto ya traducido y puntuado en el idioma de destino de la
configuración, siguiendo el modo de dictado. **Traducir selección** y
**Traducir portapapeles** usan los idiomas de origen (con Automático) y de
destino de la configuración; el resultado se lee en voz alta y se muestra en
el panel, con Copiar e Insertar. Los comandos están en la paleta y en el menú
Herramientas, y pueden recibir atajos en Gestos de entrada.

**Traducir el último texto hablado** traduce lo último que dijo NVDA,
entre los mismos idiomas de origen y destino. Solo se guarda el último
texto útil, solo en memoria y nunca en disco; la voz del propio
AccessCription y la navegación por la paleta nunca entran en esta
captura.

### Dictar

El mismo comando inicia y detiene la grabación (Windows MCI, dispositivo de
entrada predeterminado). Después de la transcripción, el texto puede:

- revisarse antes de insertarse (predeterminado);
- insertarse directamente en el control que tenía el foco anteriormente;
- copiarse al portapapeles.

Los comandos opcionales de puntuación hablados («coma», «punto», «nueva
línea», etc.) se aplican localmente. La limpieza opcional con LLM puede
corregir solo la puntuación, o hacer una limpieza completa ligera sin cambiar
el significado; con la limpieza desactivada, el dictado no carga el modelo de
texto. El dictado usa el modelo local Whisper.

### Reescribir

Reescribir usa la selección actual; si no hay selección, usa el portapapeles.
Los preajustes incluyen Mejorar, Resumir, Formal, Informal, Viñetas,
Responder y Traducir. Por defecto, el texto reescrito se muestra para su
revisión antes de reemplazar la selección original o copiarlo.

### Preguntar

Preguntar abre un cuadro de diálogo de conversación. Puedes adjuntar la
selección actual, el texto del portapapeles, el contexto de
pantalla/accesibilidad y/o una imagen de la pantalla, y luego hacer preguntas
de seguimiento. Las respuestas pueden leerse en voz alta mientras llegan.

**Preguntar sobre la última imagen** hace preguntas de seguimiento sobre la última imagen descrita (por ejemplo, el color de una prenda) sin describirla de nuevo. La pregunta se puede escribir o dictar; la imagen y su descripción quedan solo en la memoria, detener los modelos no las borra y cerrar NVDA sí. La ventana sigue abierta tras cada respuesta, con las preguntas y respuestas guardadas en ella para releer; Intro hace la siguiente, Esc o Cerrar la cierra. Al pulsar Intro no se abre ninguna ventana extra: NVDA solo dice «Preguntando…» y la respuesta entra en el historial de la misma ventana. El historial es una lista: la descripción inicial es su primer elemento, y cada pregunta y cada respuesta es un elemento con el texto completo, para leer con las flechas, y Copiar conversación lo copia todo, descripción incluida. El vocabulario del dictado ya trae una lista inicial breve de nombres propios; edítala en ajustes, grupo Dictado, separada por comas.

### Historial

Cuando el historial está activado, las reescrituras, los dictados (opcional)
y las conversaciones de Preguntar se guardan localmente y se cifran con
Windows DPAPI (vinculado a la cuenta de usuario de Windows). El cuadro de
diálogo Historial puede copiar, insertar, renombrar, fijar, exportar o
eliminar elementos. Puede desactivarse en la configuración.

## Entorno de ejecución local

- **Componentes:** llama.cpp `b13171` (CPU, x64) para texto y visión, y
  whisper.cpp `b5907` (CPU, x64) para voz, ambos fijados y verificados.
- **Modelos:** Qwen2.5-VL 3B Instruct Q4_K_M con un proyector de visión f16,
  Qwen2.5 3B Instruct Q4_K_M (solo texto), Whisper Tiny/Base/Small.
- **Almacenamiento:** los binarios se extraen en `runtime/` y los modelos en
  `models/`, en la carpeta de datos del complemento. Las descargas van a
  `downloads/`.
- **Ciclo de vida:** los servidores se inician de forma diferida en
  `127.0.0.1` con un puerto libre, usan un modelo a la vez por servidor y se
  apagan tras 10 minutos de inactividad (valor predeterminado integrado).
- **Configuración:** una única categoría de AccessCription, en grupos:
  modelos de dictado y descripción, prompt de descripción editable (allí se
  pide el nivel de detalle), idioma, modo y limpieza del dictado, vocabulario,
  lectura de resultados y nivel de registro. El ajuste técnico (hilos de CPU
  automáticos, contexto, tiempo de espera por inactividad, tiempos de espera
  de las solicitudes) está integrado en el código.
- **Sin conexión por defecto:** después de la descarga, nada usa la red, a
  menos que actives los modelos en línea y elijas una función en línea. El
  cliente local solo se comunica con `127.0.0.1`/`localhost`.

## Atajos

El complemento solo asigna un gesto: **NVDA+Alt+Espacio** abre la paleta.
Todos los demás comandos están disponibles en el menú de NVDA → Preferencias
→ Gestos de entrada → **AccessCription**, para que puedas asignar un gesto que
no entre en conflicto con tu configuración. El complemento nunca asigna
gestos adicionales automáticamente.

Los comandos disponibles incluyen Describir
(foco/ventana/pantalla/portapapeles/navegador), Dictar, Reescribir,
Preguntar, Historial, Abrir configuración y Detener los modelos y liberar
memoria (detiene los modelos locales y libera memoria, cancelando cualquier
tarea o grabación en curso; se reinician por sí solos en el siguiente uso).

Mientras una tarea trabaja, un pitido corto cada 2 segundos muestra que no se
ha bloqueado (el primer pitido solo después de 2 segundos, de modo que las
tareas rápidas nunca pitan; la grabación del dictado nunca pita). Puede
desactivarse en Configuración, grupo Resultados, «Pitido mientras trabaja».

## Privacidad

- Con los modelos en línea desactivados, nada sale de este equipo: el texto,
  las imágenes y el audio los procesan los servidores locales. Al activarlos,
  solo el contenido de la función elegida como en línea se envía a su
  proveedor, y solo cuando usas el comando.
- Las claves de Gemini y Groq se guardan en `secrets.dat`, cifradas con DPAPI
  y vinculadas a tu cuenta de Windows; nunca en texto plano ni en el
  registro.
- Las descargas de modelos contactan con GitHub y Hugging Face solo cuando
  pulsas un botón de descarga; el complemento nunca busca actualizaciones en
  silencio.
- Los prompts, las respuestas, las imágenes y el audio nunca se escriben en
  el registro. Los diagnósticos se redactan antes de llegar al portapapeles o
  al archivo.
- El historial local se cifra con DPAPI (vinculado a tu cuenta de Windows) y
  puede desactivarse o borrarse.
- No hay telemetría, analíticas, informes de errores ni registro remoto.

## Carpeta de datos

Todo está en `%APPDATA%\nvda\accesscription` (o la carpeta equivalente para
una copia portable de NVDA):

```
accesscription/
  prompts/           tus anulaciones de prompts
  history/           historial local cifrado
  logs/              registro redactado, rotativo
  models/            modelos locales descargados
  runtime/           servidores llama.cpp y whisper.cpp extraídos
  downloads/         descargas parciales y verificadas
  secrets.dat        claves en línea cifradas (DPAPI)
```

Si vienes de una versión anterior, el archivo `providers.json` ya no se usa y
puede eliminarse. `secrets.dat` guarda las claves en línea cifradas desde la
1.0.0 en adelante.

Al desinstalar se pregunta si se quiere eliminar esta carpeta. Si se rechaza,
se conservan tu configuración y tus modelos para una futura reinstalación.
Actualizar el complemento nunca la elimina.

## Limitaciones actuales

- El procesamiento del modelo se elige en la configuración: Automático (CPU,
  lo más rápido en las pruebas con gráficos integrados), Solo CPU o Tarjeta
  gráfica. Tarjeta gráfica usa el entorno de ejecución Vulkan (una descarga
  opcional en el gestor de modelos, pensada para tarjetas dedicadas) y vuelve
  automáticamente a CPU si la tarjeta no responde. whisper.cpp sigue siendo
  solo CPU. Sin una GPU dedicada, describir una imagen puede tardar decenas
  de segundos; las fotos y las imágenes del portapapeles se reducen a 1024px
  por velocidad, y las capturas de pantalla/ventana mantienen 1568px.
- Las descargas de modelos necesitan internet una vez; no hay comprobación de
  actualizaciones en segundo plano.
- Los modelos en línea son opcionales y están desactivados por defecto. La
  traducción (Microsoft Translator), el dictado, la limpieza y la
  reescritura (Groq) y la descripción y las preguntas (Gemini) en línea
  funcionan, con vuelta automática al modelo local y aviso ante un error,
  la cuota o sin internet. No hay soporte para servidores
  externos como Ollama o LM Studio.
- Solo se empaqueta x64. Las compilaciones ARM64 no se incluyen en esta
  versión.
- La interfaz, la ayuda y los prompts están en portugués, inglés, español,
  francés, alemán e italiano.
- La ruta oficial de compilación con SCons está soportada por la plantilla,
  pero es posible que este equipo no tenga instalados
  SCons/gettext/markdown; `tools/build_addon.py` crea el paquete instalable
  con la biblioteca estándar.

## Desarrollo

El complemento sigue la plantilla oficial de complementos de NV Access y
almacena las cadenas para traducción con gettext.

```text
addon/
  globalPlugins/accesscription/
    core/        configuración, errores, trabajos, enrutador, historial, cifrado, texto
    providers/   cliente HTTP de llama-server y cliente de whisper.cpp (solo localhost)
    runtime/     catálogo, descargas verificadas y gestión de procesos
    tasks/       prompts, describir, dictar, reescribir, preguntar, contexto
    audio/       grabadora MCI y utilidades WAV
    imaging/     captura de pantalla y portapapeles
    ui/          paleta, panel de resultados, cuadros de diálogo, voz, configuración
    prompts/     archivos de prompts integrados (pt, en, es, fr, de, it)
  locale/pt/     manifiesto traducido (también en, es, fr, de, it)
  doc/           documentación del usuario
tests/           pruebas unitarias que se ejecutan fuera de NVDA
tools/           utilidades de empaquetado
```

Ejecuta las pruebas con:

```powershell
py -3.13 -m unittest discover -s tests -t .
```

Compila con SCons (ruta oficial):

```powershell
scons
```

O, sin SCons instalado, crea el paquete instalable con la utilidad:

```powershell
py -3.13 tools/build_addon.py
```

El paquete se escribe en `dist/`.

## Licencia

AccessCription es software libre bajo la Licencia Pública General de GNU,
versión 2. Consulta `COPYING.txt`.
